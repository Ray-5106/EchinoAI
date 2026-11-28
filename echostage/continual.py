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
"""
import hashlib
import json
import os
import re
import uuid
from datetime import datetime

import joblib
import numpy as np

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
    def __init__(self, base=None, root=ROOT):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.base = base
        self._active = None
        self._gate_rows = None

    # ---------- storage ----------
    @property
    def _cases_path(self):
        return os.path.join(self.root, "confirmed.jsonl")

    @property
    def _hist_path(self):
        return os.path.join(self.root, "history.json")

    def cases(self):
        if not os.path.exists(self._cases_path):
            return []
        with open(self._cases_path, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def _write_cases(self, cases):
        with open(self._cases_path, "w", encoding="utf-8") as f:
            for c in cases:
                f.write(json.dumps(c) + "\n")

    def history(self):
        if os.path.exists(self._hist_path):
            with open(self._hist_path, encoding="utf-8") as f:
                return json.load(f)
        return {"active": 0, "versions": [{"version": 0, "time": None, "n_confirmed": 0, "accepted": True,
                                            "note": "base model (synthetic WHO-IWGE reports only)"}],
                "since_retrain": 0, "prequential": [], "events": []}

    def _save_history(self, h):
        with open(self._hist_path, "w", encoding="utf-8") as f:
            json.dump(h, f, indent=1, default=float)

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
        if self._active is None:
            h = self.history()
            m = self._load_version(h["active"])
            trained = set(m.__dict__.get("trained_case_ids", []))
            for c in self.cases():
                if c["usable"] and c["case_id"] not in trained:
                    _memorise(m, c)
            self._active = m
        return self._active

    # ---------- learn ----------
    def add(self, report, size_cm, final_stage, clinician, decision="Accept", system=None):
        """Store a clinician-confirmed report. `system` = the analyze() output the doctor saw."""
        clinician = (clinician or "").strip()
        if not clinician:
            return {"added": False, "message": "Not learned: a clinician name or ID is required to teach EchinoAI."}
        if final_stage not in STAGES:
            return {"added": False, "message": f"Unknown stage {final_stage}."}
        clean = deidentify_text(report)
        digest = _norm_hash(clean)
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
        cases.append(case)
        self._write_cases(cases)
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
            h["since_retrain"] += 1
            h["events"].append({"time": _now(), "event": "learned", "case": case["case_id"], "stage": final_stage,
                                "decision": decision})
            out["message"] = (f"Learned case {case['case_id']} ({final_stage}). It is in the case memory now; "
                              f"{max(0, RETRAIN_EVERY - h['since_retrain'])} more until the next retrain.")
        self._save_history(h)
        if h["since_retrain"] >= RETRAIN_EVERY:
            out["retrain"] = self.retrain()
        return out

    def retrain(self):
        h = self.history()
        cases = [c for c in self.cases() if c["usable"]]
        train_cases = [c for c in cases if not c["holdout"]]
        hold = [c for c in cases if c["holdout"]]
        base_rows = load_csv(os.path.join(DATA, "train.csv"))
        extra = []
        for c in train_cases:
            for k in range(CONFIRMED_WEIGHT):
                extra.append({"case_id": f"{c['case_id']}-{k}", "patient_id": f"CONF-{c['case_id']}",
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
        ver = max(v["version"] for v in h["versions"]) + 1
        rec = {"version": ver, "time": _now(), "n_confirmed": len(train_cases), "n_holdout": len(hold),
               "accepted": bool(ok), "checks": checks, "gate_base": b, "gate_active": s_act, "gate_candidate": s_new,
               "holdout_before": hold_old, "holdout_candidate": hold_new,
               "weights": dict(zip(("rules", "ml", "memory"), cand.weights)), "qhat": cand.conformal.qhat}
        h["versions"].append(rec)
        h["since_retrain"] = 0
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
        for f in os.listdir(self.root):
            os.remove(os.path.join(self.root, f))
        self._active = None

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
        return {"active": h["active"], "n_learned": sum(c["usable"] for c in cases),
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


def _memorise(model, case):
    """Instant learning: append one confirmed report to the model's Hopfield memory."""
    from .extract import extract_signs
    from .model import S2I
    mem = model.memory
    sig = extract_signs(case["report"], _fields(case.get("size_cm")))
    e = model.model.embed([case["report"]], [sig])
    e = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)
    mem.X = np.vstack([mem.X, e])
    mem.y = np.append(mem.y, S2I[case["stage"]])
    mem.onehot = np.eye(mem.n_classes)[mem.y]
    mem.meta.append({"case_id": f"confirmed {case['case_id']}", "stage": case["stage"],
                     "snippet": case["report"][:160], "confirmed": True})
