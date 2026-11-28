"""Continuous learning for the REPORT pipeline: EchinoAI gets better with every case a doctor signs off.

Three speeds of learning:
  1. Instant (seconds): a confirmed report is added to the Hopfield case memory at once, so the very next
     similar report retrieves it as a reference case. No training step.
  2. Batch (every RETRAIN_EVERY confirmed reports): a CANDIDATE model is retrained on the synthetic base data
     plus every confirmed report, with fresh temperature scaling, a fresh 90% conformal threshold and
     LEARNED fusion weights (how much to trust rules vs ML vs memory on this hospital's reports).
  3. Gate: the candidate replaces the active model only if it passes a safety gate (below). Every version is
     kept, so one click rolls back.

Safety rules, which are the whole point:
  - Learns ONLY from clinician-confirmed cases (a name/ID is required). Never from its own predictions.
  - Poisoning guard: an override that contradicts strong WHO evidence (rule engine "high" confidence for another
    stage AND the confirmed stage is outside the 90% set) is QUARANTINED until a second, different clinician
    confirms the same stage. One person can't quietly teach it something wrong.
  - Honest scoring: before a case is learned, the active model's prediction on it is logged (prequential
    evaluation). The learning curve uses only these "before it saw the answer" predictions.
  - Every 5th confirmed case is kept aside (never trained on) to compare a candidate against the active model.
  - The safety gate on a FIXED test set (synthetic test + hand-written hard cases, never trained on):
      accuracy-when-Confident on hard cases must not drop, on synthetic test may drop at most 0.5 points,
      and 90% set coverage must stay >= 90%. Plus: candidate >= active on the kept-aside confirmed cases.
  - Drift monitor: override rate over the last 20 sign-offs; if doctors disagree often, the app says so.
  - Basic de-identification of report text before it is stored (names after Name:/Patient:, honorifics,
    MRN/ID numbers, dates, phone numbers). Still: never paste real identifiers into the online demo.

Runs forever on a Raspberry Pi SD card (see memory_care.py):
  - The Hopfield case memory is capped (MEMORY_CAP). Over the cap it is consolidated: near-duplicates merged
    (with counts, same vote), easy cases erased oldest first, anchors / hard cases / rare stages kept.
  - Each retrain uses the synthetic base + a capped, stage-balanced RESERVOIR of confirmed cases (newest, cases
    the model got wrong first), so retraining takes the same time in year 5 as in week 1. The other confirmed
    cases still live on in the case memory.
  - The server retrains in a background thread (background=True); doctors are never blocked.
  - Files are appended, not rewritten. Beyond LIVE_CASES_MAX the oldest confirmed cases move to a compressed
    archive (kept, never deleted). History keeps recent detail + running totals. Old model files: last 6.
  - Disk guard: below 10% free space learning pauses (the app keeps working) and the health page says so.
"""
import gzip
import hashlib
import json
import os
import re
import threading
import uuid
from datetime import datetime

import joblib
import numpy as np

from . import memory_care as mc
from .pipeline import EchoStage, load_csv, MODEL_PATH
from .rules import STAGES

ROOT = os.path.join(os.path.dirname(__file__), "..", "memory_store", "reports")
DATA = os.path.join(os.path.dirname(__file__), "..", "data", "synthetic")
HARD = os.path.join(os.path.dirname(__file__), "..", "tests", "hard_cases.csv")
RETRAIN_EVERY = 10
CONFIRMED_WEIGHT = 3        # a confirmed real report counts as this many synthetic ones in training
HOLDOUT_EVERY = 5           # every 5th confirmed case is kept aside to judge candidates
TOL_SYN = 0.005             # candidate may lose at most 0.5 points accuracy-when-Confident on synthetic test
MIN_COVERAGE = 0.90
KEEP_VERSIONS = 6
DRIFT_WINDOW, DRIFT_ALERT = 20, 0.30
MEMORY_CAP = 5000           # Hopfield report memory: consolidated down to 90% of this when it goes over
ANCHORS_PER_STAGE = 40      # protected base reference cases per stage (keep the WHO picture)
RESERVOIR = 3000            # max confirmed reports used in one retrain (stage-balanced, newest + mistakes first)
LIVE_CASES_MAX = 20000      # beyond this the oldest confirmed cases move to archive/ (gzip, never deleted)
KEEP_PREQ, KEEP_EVENTS, KEEP_VERSION_RECORDS = 2000, 500, 200


# ---------------- de-identification ----------------
_PATTERNS = [
    (re.compile(r"\b(name|patient|pt|mrn|uhid|ip\s*no|op\s*no|reg(istration)?\s*no|id|age|dob|sex|ref(erred)?\s*by)"
                r"\s*[:#\-]\s*[^.,;\n]*", re.I), "[removed]"),
    (re.compile(r"\b(Mr|Mrs|Ms|Miss|Master|Shri|Smt|Dr|Kum)\.?\s+[A-Z][a-z]+(\s+[A-Z][a-z]+)?"), "[name]"),
    (re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b"), "[date]"),
    (re.compile(r"\+?\d[\d\s\-]{8,}\d"), "[number]"),
    (re.compile(r"\b[A-Z]{1,4}\d{5,}\b"), "[id]"),
]


def deidentify_text(text):
    out = str(text)
    for pat, rep in _PATTERNS:
        out = pat.sub(rep, out)
    return out.strip()


def _norm_hash(text):
    return hashlib.sha256(re.sub(r"\s+", " ", text.lower()).strip().encode()).hexdigest()[:16]


def _fields(size):
    try:
        return {"size_cm": float(size)} if size not in (None, "") else {}
    except (TypeError, ValueError):
        return {}


# ---------------- scoring on a fixed set ----------------
def score(model, rows):
    y, top, dec, conf, ins = [], [], [], [], []
    for r in rows:
        o = model.analyze(r["report"], _fields(r.get("size_cm")))
        y.append(r["stage"])
        top.append(o["most_likely"])
        dec.append(o["stage"] or "NONE")
        conf.append(o["status"] == "CONFIDENT")
        ins.append(r["stage"] in o["prediction_set"])
    y, top, dec, conf = map(np.array, (y, top, dec, conf))
    return {"n": int(len(y)), "top1": float((y == top).mean()),
            "acc_conf": float((y[conf] == dec[conf]).mean()) if conf.any() else 1.0,
            "conf_rate": float(conf.mean()), "coverage": float(np.mean(ins))}


class ReportLearner:
    def __init__(self, base=None, root=ROOT, background=False, memory_cap=MEMORY_CAP):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.base = base
        self._active = None
        self._gate_rows = None
        self.background = background            # server: retrain in a thread so doctors never wait
        self.memory_cap = memory_cap
        self._lock = threading.RLock()
        self._cases = None
        self._archived_hashes = None
        self._retraining = None
        self.last_cleanup = None

    # ---------- storage ----------
    @property
    def _cases_path(self):
        return os.path.join(self.root, "confirmed.jsonl")

    @property
    def _hist_path(self):
        return os.path.join(self.root, "history.json")

    def cases(self):
        """Live confirmed cases (cached; the file is only appended to)."""
        if self._cases is None:
            self._cases = []
            if os.path.exists(self._cases_path):
                with open(self._cases_path, encoding="utf-8") as f:
                    self._cases = [json.loads(l) for l in f if l.strip()]
        return self._cases

    def _append_case(self, case):
        self.cases().append(case)
        with open(self._cases_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(case) + "\n")

    def _write_cases(self, cases):
        """Full rewrite: only on rare events (quarantine release, archiving)."""
        tmp = self._cases_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for c in cases:
                f.write(json.dumps(c) + "\n")
        os.replace(tmp, self._cases_path)
        self._cases = list(cases)

    @property
    def _archive_dir(self):
        return os.path.join(self.root, "archive")

    def archived_hashes(self):
        if self._archived_hashes is None:
            p = os.path.join(self._archive_dir, "hashes.txt")
            self._archived_hashes = set(open(p).read().split()) if os.path.exists(p) else set()
        return self._archived_hashes

    def _archive_old(self):
        """Keep the live file small: the oldest confirmed cases go to archive/ (compressed, kept forever)."""
        cases = self.cases()
        if len(cases) <= LIVE_CASES_MAX:
            return 0
        n_out = len(cases) - int(LIVE_CASES_MAX * 0.9)
        old = [c for c in cases[:n_out] if not c["quarantined"]]
        if not old:
            return 0
        os.makedirs(self._archive_dir, exist_ok=True)
        with gzip.open(os.path.join(self._archive_dir, "confirmed_archive.jsonl.gz"), "at", encoding="utf-8") as f:
            for c in old:
                f.write(json.dumps(c) + "\n")
        with open(os.path.join(self._archive_dir, "hashes.txt"), "a") as f:
            f.write("\n".join(c["hash"] for c in old) + "\n")
        self.archived_hashes().update(c["hash"] for c in old)
        ids = {c["case_id"] for c in old}
        self._write_cases([c for c in cases if c["case_id"] not in ids])
        return len(old)

    def history(self):
        if os.path.exists(self._hist_path):
            with open(self._hist_path, encoding="utf-8") as f:
                return json.load(f)
        return {"active": 0, "versions": [{"version": 0, "time": None, "n_confirmed": 0, "accepted": True,
                                            "note": "base model (synthetic WHO-IWGE reports only)"}],
                "since_retrain": 0, "prequential": [], "events": []}

    def _save_history(self, h):
        # keep recent detail + running totals, so the file stays small forever
        if len(h["prequential"]) > KEEP_PREQ:
            old, h["prequential"] = h["prequential"][:-KEEP_PREQ], h["prequential"][-KEEP_PREQ:]
            t = h.setdefault("preq_archived", {"n": 0, "correct": 0, "confident": 0, "correct_when_confident": 0})
            t["n"] += len(old)
            t["correct"] += sum(bool(x["correct"]) for x in old)
            t["confident"] += sum(x["status"] == "CONFIDENT" for x in old)
            t["correct_when_confident"] += sum(bool(x["correct"]) and x["status"] == "CONFIDENT" for x in old)
        h["events"] = h["events"][-KEEP_EVENTS:]
        if len(h["versions"]) > KEEP_VERSION_RECORDS:
            keep = {0, h["active"]}
            h["versions"] = [v for v in h["versions"] if v["version"] in keep or v in h["versions"][-KEEP_VERSION_RECORDS:]]
        tmp = self._hist_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(h, f, default=float)
        os.replace(tmp, self._hist_path)

    def _vpath(self, v):
        return os.path.join(self.root, f"report_model_v{v}.joblib")

    def gate_rows(self):
        if self._gate_rows is None:
            self._gate_rows = {"synthetic": load_csv(os.path.join(DATA, "test.csv")), "hard": load_csv(HARD)}
        return self._gate_rows

    # ---------- the active model (with instant memory) ----------
    def _load_version(self, v):
        if v == 0:
            if self.base is not None:
                return _clone(self.base)
            return EchoStage.load(MODEL_PATH)
        return joblib.load(self._vpath(v))

    def active(self):
        """The model the app should use: active version + every confirmed case it was not trained on,
        added to its Hopfield memory (instant learning)."""
        with self._lock:
            if self._active is None:
                h = self.history()
                m = self._load_version(h["active"])
                seen = set(m.__dict__.get("seen_case_ids", m.__dict__.get("trained_case_ids", [])))
                for c in self.cases():
                    if c["usable"] and c["case_id"] not in seen:
                        _memorise(m, c)
                self.tidy(m)
                self._active = m
            return self._active

    def tidy(self, model, force=False):
        """Consolidate the model's Hopfield memory if it is over the cap (see memory_care.py)."""
        mem = model.memory
        if len(mem.y) <= self.memory_cap and not force:
            return None
        if not any(m.get("anchor") for m in mem.meta):
            base = np.array([str(m.get("case_id", "")).startswith("SYN-") for m in mem.meta])
            if base.any():
                a = mc.anchors(mem.X[base], mem.y[base], ANCHORS_PER_STAGE)
                for i, flag in zip(np.where(base)[0], a):
                    if flag:
                        mem.meta[i] = dict(mem.meta[i], anchor=True)
        prot = np.array([bool(m.get("anchor")) for m in mem.meta])
        keep, cnt, rep = mc.consolidate(mem.X, mem.y, mem._counts(), prot, None, cap=self.memory_cap,
                                        beta=mem.beta, min_per_class=mc.MIN_PER_STAGE)
        if rep.get("changed"):
            mem.keep(keep, cnt)
            rep["time"] = _now()
            self.last_cleanup = rep
        return rep

    # ---------- learn ----------
    def add(self, report, size_cm, final_stage, clinician, decision="Accept", system=None):
        """Store a clinician-confirmed report. `system` = the analyze() output the doctor saw."""
        clinician = (clinician or "").strip()
        if not clinician:
            return {"added": False, "message": "Not learned: a clinician name or ID is required to teach EchinoAI."}
        if final_stage not in STAGES:
            return {"added": False, "message": f"Unknown stage {final_stage}."}
        disk = mc.disk_status(self.root)
        if not disk["ok"]:
            return {"added": False, "message": disk["message"]}
        with self._lock:
            return self._add(report, size_cm, final_stage, clinician, decision, system)

    def _add(self, report, size_cm, final_stage, clinician, decision, system):
        clean = deidentify_text(report)
        digest = _norm_hash(clean)
        if digest in self.archived_hashes():
            return {"added": False, "message": "This report is already in the learning set, so it was not added twice."}
        cases = self.cases()
        h = self.history()
        model = self.active()
        system = system or model.analyze(clean, _fields(size_cm))

        # second opinion on a quarantined case?
        for c in cases:
            if c["hash"] == digest:
                if c["quarantined"] and clinician.lower() != c["clinician"].lower() and final_stage == c["stage"]:
                    c["quarantined"], c["usable"], c["second_clinician"] = False, True, clinician[:40]
                    self._write_cases(cases)
                    _memorise(model, c)
                    h["since_retrain"] += 1
                    h["events"].append({"time": _now(), "event": "quarantine_released", "case": c["case_id"]})
                    self._save_history(h)
                    return {"added": True, "case_id": c["case_id"], "message":
                            f"Second clinician confirmed {final_stage}: case {c['case_id']} released from quarantine and learned."}
                return {"added": False, "message": "This report is already in the learning set, so it was not added twice."}

        # prequential: how did the model do BEFORE seeing the answer?
        pre = {"time": _now(), "true": final_stage, "pred": system["most_likely"], "status": system["status"],
               "correct": system["most_likely"] == final_stage, "in_set": final_stage in system["prediction_set"],
               "decision": decision, "version": h["active"]}

        rule = system.get("rule", {})
        suspicious = (decision == "Override" and rule.get("confidence") == "high" and rule.get("stage") != final_stage
                      and final_stage not in system["prediction_set"])
        idx = len(cases)
        case = {"case_id": uuid.uuid4().hex[:8], "time": _now(), "report": clean, "size_cm": size_cm,
                "stage": final_stage, "decision": decision, "clinician": clinician[:40], "hash": digest,
                "holdout": (idx % HOLDOUT_EVERY) == HOLDOUT_EVERY - 1, "quarantined": bool(suspicious),
                "usable": not suspicious, "system_stage": system["most_likely"], "system_status": system["status"]}
        self._append_case(case)
        pre["case_id"] = case["case_id"]
        h["prequential"].append(pre)
        out = {"added": True, "case_id": case["case_id"], "n": sum(c["usable"] for c in cases)}
        if suspicious:
            h["events"].append({"time": _now(), "event": "quarantined", "case": case["case_id"], "stage": final_stage,
                                "why": f"override contradicts strong WHO evidence for {rule.get('stage')}"})
            out["message"] = (f"Saved but QUARANTINED: the report has strong WHO evidence for {rule.get('stage')}, "
                              f"so {final_stage} will be learned only after a second clinician confirms it.")
        else:
            _memorise(model, case)                       # instant learning
            self.tidy(model)                             # stays under the cap forever
            h["since_retrain"] += 1
            h["events"].append({"time": _now(), "event": "learned", "case": case["case_id"], "stage": final_stage,
                                "decision": decision})
            out["message"] = (f"Learned case {case['case_id']} ({final_stage}). It is in the case memory now; "
                              f"{max(0, RETRAIN_EVERY - h['since_retrain'])} more until the next retrain.")
        self._save_history(h)
        self._archive_old()
        if h["since_retrain"] >= RETRAIN_EVERY:
            if self.background:
                if self._retraining is None or not self._retraining.is_alive():
                    self._retraining = threading.Thread(target=self._retrain_until_caught_up, daemon=True)
                    self._retraining.start()
                out["retrain"] = {"accepted": None, "message": "Retraining in the background; EchinoAI keeps working."}
            else:
                out["retrain"] = self.retrain()
        return out

    def _retrain_until_caught_up(self):
        """Background: retrain, and again if RETRAIN_EVERY more cases arrived while it was training."""
        for _ in range(20):
            try:
                self.retrain()
            except Exception as e:                        # never take the server down over a retrain
                with self._lock:
                    h = self.history()
                    h["events"].append({"time": _now(), "event": "retrain_failed", "error": f"{type(e).__name__}: {e}"})
                    self._save_history(h)
                return
            with self._lock:
                if self.history()["since_retrain"] < RETRAIN_EVERY:
                    return

    def retrain(self):
        with self._lock:                                  # snapshot, then train without blocking anyone
            h = self.history()
            cases = [dict(c) for c in self.cases() if c["usable"]]
            n_since = h["since_retrain"]
        all_train = [c for c in cases if not c["holdout"]]
        train_cases = reservoir(all_train, RESERVOIR)
        hold = [c for c in cases if c["holdout"]]
        base_rows = load_csv(os.path.join(DATA, "train.csv"))
        extra = []
        for c in train_cases:
            for k in range(CONFIRMED_WEIGHT):
                # split by the report's fingerprint (not the random case ID) so retraining is repeatable
                extra.append({"case_id": f"{c['case_id']}-{k}", "patient_id": f"CONF-{c['hash']}",
                              "report": c["report"], "size_cm": c["size_cm"] or "", "stage": c["stage"]})
        cand = EchoStage().train(base_rows + extra, fit_weights=True)
        cand.trained_case_ids = [c["case_id"] for c in train_cases]

        g = self.gate_rows()
        act = self.active()
        s_act = {k: score(act, v) for k, v in g.items()}
        s_new = {k: score(cand, v) for k, v in g.items()}
        if "base_gate" not in h:            # anchor: the gate never drifts, every version is held to the base model's bar
            h["base_gate"] = {k: score(self._load_version(0), v) for k, v in g.items()}
        b = h["base_gate"]
        checks = {
            "hard cases: correct-when-Confident not lower than base":
                s_new["hard"]["acc_conf"] >= b["hard"]["acc_conf"] - 1e-9,
            "hard cases: top-1 at most 1 case below base":
                s_new["hard"]["top1"] >= b["hard"]["top1"] - 1.0 / max(1, b["hard"]["n"]) - 1e-9,
            f"synthetic test: correct-when-Confident within {TOL_SYN:.1%} of base":
                s_new["synthetic"]["acc_conf"] >= b["synthetic"]["acc_conf"] - TOL_SYN,
            "synthetic test: 90% set coverage >= 90%": s_new["synthetic"]["coverage"] >= MIN_COVERAGE,
        }
        hold_new = hold_old = None
        if len(hold) >= 2:
            pre_by = {p.get("case_id"): p for p in h["prequential"]}
            seen = [pre_by[c["case_id"]]["correct"] for c in hold if c["case_id"] in pre_by]
            hold_old = float(np.mean(seen)) if seen else None
            hold_new = score(cand, [{"report": c["report"], "size_cm": c["size_cm"], "stage": c["stage"]} for c in hold])["top1"]
            if hold_old is not None:
                checks["kept-aside confirmed cases: not worse than before"] = hold_new >= hold_old - 1e-9
        ok = all(checks.values())
        if ok:                                            # after the gate: the rest still live on in the case memory
            chosen = set(cand.trained_case_ids)
            for c in cases:
                if c["case_id"] not in chosen:
                    _memorise(cand, c)
            self.tidy(cand)
            cand.seen_case_ids = [c["case_id"] for c in cases]
        with self._lock:
            return self._commit(cand, ok, checks, b, s_act, s_new, hold_old, hold_new, train_cases, hold, n_since)

    def _commit(self, cand, ok, checks, b, s_act, s_new, hold_old, hold_new, train_cases, hold, n_since):
        h = self.history()
        h.setdefault("base_gate", b)
        ver = max(v["version"] for v in h["versions"]) + 1
        rec = {"version": ver, "time": _now(), "n_confirmed": len(train_cases), "n_holdout": len(hold),
               "memory_size": int(len(cand.memory.y)),
               "accepted": bool(ok), "checks": checks, "gate_base": b, "gate_active": s_act, "gate_candidate": s_new,
               "holdout_before": hold_old, "holdout_candidate": hold_new,
               "weights": dict(zip(("rules", "ml", "memory"), cand.weights)), "qhat": cand.conformal.qhat}
        h["versions"].append(rec)
        h["since_retrain"] = max(0, h["since_retrain"] - n_since)
        if ok:
            joblib.dump(cand, self._vpath(ver))
            h["active"] = ver
            self._active = None
            self._prune(h)
        h["events"].append({"time": rec["time"], "event": "retrain", "version": ver, "accepted": ok})
        self._save_history(h)
        failed = [k for k, v in checks.items() if not v]
        msg = (f"v{ver} accepted and now live: trained with {len(train_cases)} confirmed reports, fusion weights "
               f"rules {cand.weights[0]:.1f} / ML {cand.weights[1]:.1f} / memory {cand.weights[2]:.1f}."
               if ok else f"v{ver} rejected, kept v{h['active']}: failed {'; '.join(failed)}.")
        if hold_new is not None and hold_old is not None:
            msg += f" Kept-aside cases: {hold_old:.0%} before, {hold_new:.0%} with v{ver}."
        return {"accepted": ok, "version": ver, "message": msg, "record": rec}

    def _prune(self, h):
        keep = sorted([v["version"] for v in h["versions"] if v["accepted"] and v["version"] > 0])[-KEEP_VERSIONS:]
        for v in h["versions"]:
            if v["version"] > 0 and v["version"] not in keep and os.path.exists(self._vpath(v["version"])):
                os.remove(self._vpath(v["version"]))

    def rollback(self):
        h = self.history()
        prev = [v["version"] for v in h["versions"] if v["accepted"] and v["version"] < h["active"]
                and (v["version"] == 0 or os.path.exists(self._vpath(v["version"])))]
        if not prev:
            return "Nothing to roll back to."
        old, h["active"] = h["active"], max(prev)
        h["events"].append({"time": _now(), "event": "rollback", "from": old, "to": h["active"]})
        self._save_history(h)
        self._active = None
        return f"Rolled back from v{old} to v{h['active']}."

    def reset(self):
        import shutil
        for f in os.listdir(self.root):
            fp = os.path.join(self.root, f)
            shutil.rmtree(fp) if os.path.isdir(fp) else os.remove(fp)
        self._active = None
        self._cases = None
        self._archived_hashes = None
        self.last_cleanup = None

    # ---------- monitoring ----------
    def curve(self, window=20):
        """Rolling prequential metrics: each point uses only predictions made BEFORE the case was learned."""
        p = self.history()["prequential"]
        rows = []
        for i in range(len(p)):
            w = p[max(0, i - window + 1): i + 1]
            conf = [x for x in w if x["status"] == "CONFIDENT"]
            rows.append({"case": i + 1, "accuracy": float(np.mean([x["correct"] for x in w])),
                         "correct_when_confident": float(np.mean([x["correct"] for x in conf])) if conf else None,
                         "confident_rate": len(conf) / len(w), "version": p[i]["version"]})
        return rows

    def drift(self):
        p = self.history()["prequential"][-DRIFT_WINDOW:]
        if len(p) < 10:
            return {"n": len(p), "override_rate": None, "alert": False}
        rate = float(np.mean([x["decision"] == "Override" for x in p]))
        return {"n": len(p), "override_rate": rate, "alert": rate > DRIFT_ALERT}

    def summary(self):
        h = self.history()
        cases = self.cases()
        act = next(v for v in h["versions"] if v["version"] == h["active"])
        mem = self.active().memory
        arch = h.get("preq_archived", {}).get("n", 0)
        return {"memory": {"patterns": int(len(mem.y)) if mem is not None else None, "cap": self.memory_cap,
                           "cases_represented": float(mem._counts().sum()) if mem is not None else None,
                           "last_cleanup": self.last_cleanup, "live_cases": len(cases),
                           "archived_cases": len(self.archived_hashes()), "older_scores_summarised": arch,
                           "retraining_now": bool(self._retraining and self._retraining.is_alive())},
                "active": h["active"], "n_learned": sum(c["usable"] for c in cases) + len(self.archived_hashes()),
                "n_quarantined": sum(c["quarantined"] for c in cases), "n_holdout": sum(c["holdout"] and c["usable"] for c in cases),
                "next_retrain_in": max(0, RETRAIN_EVERY - h["since_retrain"]), "versions": h["versions"],
                "weights": act.get("weights", {"rules": 0.4, "ml": 0.4, "memory": 0.2}), "drift": self.drift()}


# ---------------- helpers ----------------
def _now():
    return datetime.now().isoformat(timespec="seconds")


def _clone(model):
    import io
    buf = io.BytesIO()
    joblib.dump(model, buf)
    buf.seek(0)
    return joblib.load(buf)


def reservoir(cases, cap):
    """Confirmed cases for one retrain, never more than cap: equal share per stage; inside a stage the cases the
    model got wrong first, then the newest. Keeps retraining time flat however many cases there are."""
    if len(cases) <= cap:
        return list(cases)
    by = {}
    for c in cases:
        by.setdefault(c["stage"], []).append(c)
    for s in by:
        by[s].sort(key=lambda c: (c.get("system_stage") == c["stage"], c["time"]), reverse=False)
        wrong = [c for c in by[s] if c.get("system_stage") != c["stage"]][::-1]
        right = [c for c in by[s] if c.get("system_stage") == c["stage"]][::-1]
        by[s] = wrong + right                              # mistakes (newest first), then the rest (newest first)
    out, quota = [], cap // len(by)
    for s in by:
        out += by[s][:quota]
    left = [c for s in by for c in by[s][quota:]]
    left.sort(key=lambda c: c["time"], reverse=True)
    out += left[:cap - len(out)]
    return out


def _memorise(model, case):
    """Instant learning: append one confirmed report to the model's Hopfield memory."""
    from .extract import extract_signs
    from .model import S2I
    mem = model.memory
    sig = extract_signs(case["report"], _fields(case.get("size_cm")))
    e = model.model.embed([case["report"]], [sig])
    mem.append(e[0], S2I[case["stage"]], {"case_id": f"confirmed {case['case_id']}", "stage": case["stage"],
                                          "snippet": case["report"][:160], "confirmed": True})
