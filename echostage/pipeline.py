"""EchoStage end-to-end pipeline: train() once, then analyze(text, fields) per case.

Fusion = weighted average of three opinions:
  rule engine (transparent WHO checklist) + ML model (calibrated) + Hopfield case memory
then split-conformal set on the fused probabilities.
"""
import csv
import os
import numpy as np
import joblib

from .extract import extract_signs, SIGN_NAMES
from .rules import stage_by_rules, rule_distribution, STAGES, PHASE
from .model import TextStageModel, S2I
from .conformal import softmax, fit_temperature, ConformalClassifier, expected_calibration_error
from .hopfield import HopfieldMemory
from .treatment import management_options

W_RULE, W_ML, W_MEM = 0.40, 0.40, 0.20
MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "models", "echostage.joblib")


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _group_split(rows, frac=0.2, seed=0):
    """Split by patient_id so the same patient never sits in both train and calibration."""
    rng = np.random.RandomState(seed)
    pids = sorted({r.get("patient_id") or r["case_id"] for r in rows})
    rng.shuffle(pids)
    cal_p = set(pids[: int(len(pids) * frac)])
    tr = [r for r in rows if (r.get("patient_id") or r["case_id"]) not in cal_p]
    ca = [r for r in rows if (r.get("patient_id") or r["case_id"]) in cal_p]
    return tr, ca


def _fields(row):
    f = {}
    if row.get("size_cm") not in (None, ""):
        try:
            f["size_cm"] = float(row["size_cm"])
        except ValueError:
            pass
    return f


DEFAULT_WEIGHTS = (W_RULE, W_ML, W_MEM)


def _fuse(rule_p, ml_p, mem_p, w=DEFAULT_WEIGHTS):
    v = w[0] * np.array([rule_p[s] for s in STAGES]) + w[1] * ml_p + w[2] * mem_p
    return v / v.sum()


def fit_fusion_weights(parts, y, step=0.1, floor=0.1):
    """Learn how much to trust each engine: grid search over the weight simplex (each weight >= floor),
    minimising negative log-likelihood of the fused probabilities on held-out calibration cases."""
    best, best_w = np.inf, DEFAULT_WEIGHTS
    grid = np.round(np.arange(floor, 1.0 - 2 * floor + 1e-9, step), 2)
    for a in grid:
        for b in grid:
            c = round(1.0 - a - b, 2)
            if c < floor - 1e-9:
                continue
            nll = 0.0
            for (rp, mp, hp), t in zip(parts, y):
                nll -= np.log(_fuse(rp, mp, hp, (a, b, c))[t] + 1e-12)
            if nll < best:
                best, best_w = nll, (float(a), float(b), float(c))
    return best_w


class EchoStage:
    def train(self, rows, alpha=0.1, fit_weights=False):
        tr, ca = _group_split(rows)
        t_txt = [r["report"] for r in tr]
        c_txt = [r["report"] for r in ca]
        t_sig = [extract_signs(r["report"], _fields(r)) for r in tr]
        c_sig = [extract_signs(r["report"], _fields(r)) for r in ca]
        t_y = np.array([S2I[r["stage"]] for r in tr])
        c_y = np.array([S2I[r["stage"]] for r in ca])

        self.model = TextStageModel().fit(t_txt, t_y, t_sig)
        c_logits = self.model.predict_logits(c_txt, c_sig)
        self.T = fit_temperature(c_logits, c_y)

        self.memory = HopfieldMemory(beta=12.0, n_classes=len(STAGES)).store(
            self.model.embed(t_txt, t_sig), t_y,
            meta=[{"case_id": r["case_id"], "stage": r["stage"], "snippet": r["report"][:160]} for r in tr])
        c_emb = self.model.embed(c_txt, c_sig)
        self.memory.calibrate_novelty(c_emb, pct=2)

        parts = []
        for txt, sig, emb, lg in zip(c_txt, c_sig, c_emb, c_logits):
            rp = rule_distribution(stage_by_rules(sig))
            mp = softmax(lg, self.T)
            hp = self.memory.retrieve(emb)["vote"]
            parts.append((rp, mp, hp))
        self.weights = fit_fusion_weights(parts, c_y) if fit_weights else DEFAULT_WEIGHTS
        fused = np.array([_fuse(rp, mp, hp, self.weights) for rp, mp, hp in parts])
        self.conformal = ConformalClassifier(alpha=alpha).fit(fused, c_y)
        self.cal_stats = {
            "n_train": len(tr), "n_cal": len(ca), "temperature": self.T, "qhat": self.conformal.qhat,
            "ece_ml_raw": expected_calibration_error(softmax(c_logits, 1.0), c_y),
            "ece_ml_scaled": expected_calibration_error(softmax(c_logits, self.T), c_y),
            "novelty_threshold": self.memory.novelty_threshold,
            "fusion_weights": {"rules": self.weights[0], "ml": self.weights[1], "memory": self.weights[2]},
        }
        return self

    def save(self, path=MODEL_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path=MODEL_PATH):
        return joblib.load(path)

    def analyze(self, text, fields=None):
        fields = fields or {}
        signs = extract_signs(text, fields)
        rule = stage_by_rules(signs)
        rule_p = rule_distribution(rule)
        logits = self.model.predict_logits([text], [signs])[0]
        ml_p = softmax(logits, self.T)
        emb = self.model.embed([text], [signs])[0]
        mem = self.memory.retrieve(emb, k=3)
        fused = _fuse(rule_p, ml_p, mem["vote"], getattr(self, "weights", DEFAULT_WEIGHTS))
        raw = self.conformal.raw_set(fused)[0]
        no_stage_clears = not raw.any()
        if no_stage_clears:
            # flat probabilities: be honest that every stage is still possible
            pset = list(STAGES)
        else:
            pset = [STAGES[i] for i, on in enumerate(raw) if on]
        pset = sorted(pset, key=lambda s: -fused[S2I[s]])
        top = STAGES[int(fused.argmax())]
        ml_top = STAGES[int(ml_p.argmax())]
        mem_top = STAGES[int(np.argmax(mem["vote"]))]

        reasons = []
        if no_stage_clears:
            reasons.append("No stage is likely enough to make the 90% set - any stage is still possible")
        elif len(pset) > 1:
            reasons.append(f"{len(pset)} stages remain plausible at 90% coverage: {', '.join(pset)}")
        if rule["stage"] and rule["stage"] != ml_top:
            reasons.append(f"Rule engine says {rule['stage']} but ML model says {ml_top}")
        if rule["conflicts"]:
            reasons.extend("Conflicting findings: " + c for c in rule["conflicts"])
        if mem["novel"]:
            reasons.append("Case is unlike any reference case in memory (novelty flag)")
        if rule["hedged"]:
            reasons.append("Report uses hedged wording (possible / suggestive of)")
        if signs["is_complicated"]:
            reasons.append("Complication reported - specialist review required")

        if rule["confidence"] == "insufficient" and fused.max() < 0.5:
            status = "INSUFFICIENT DATA"
        elif reasons:
            status = "NEEDS EXPERT REVIEW"
        else:
            status = "CONFIDENT"

        decided = top if status != "INSUFFICIENT DATA" else None
        mgmt = management_options(decided, signs.get("size_cm"), signs["is_complicated"], signs.get("location"), pset)
        return {
            "stage": decided, "most_likely": top, "phase": PHASE.get(decided, "undetermined"), "status": status, "reasons": reasons,
            "prediction_set": pset, "probabilities": {s: float(fused[S2I[s]]) for s in STAGES},
            "engines": {"rules": rule["stage"], "ml": ml_top, "memory": mem_top},
            "rule": rule, "signs": signs, "memory": mem,
            "missing": [{"sign": m, "label": signs[m]["label"]} for m in rule["missing"]],
            "management": mgmt, "size_cm": signs.get("size_cm"), "location": signs.get("location"),
        }
