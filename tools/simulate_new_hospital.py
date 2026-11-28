"""Demo of continuous learning, measured honestly. Run:  python tools/simulate_new_hospital.py [n]

A 'new hospital' sends CT-style reports with local shorthand (a real shift: the WHO sign lexicon was written for
ultrasound words). A simulated doctor signs off each case with the true stage. Every accuracy number below is
PREQUENTIAL: the model's answer is recorded before it is shown the doctor's stage. Saves logs/learning_curve.json.
The reports are synthetic - say so.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from echostage.continual import ReportLearner          # noqa: E402
from echostage.synthetic import generate_new_hospital   # noqa: E402


def run(n=120, root=None, progress=None):
    root = root or tempfile.mkdtemp(prefix="echinoai_sim_")
    L = ReportLearner(root=root)
    L.reset()
    log = []
    for i, r in enumerate(generate_new_hospital(n)):
        m = L.active()
        out = m.analyze(r["report"], {"size_cm": r["size_cm"]})
        decision = "Accept" if out["most_likely"] == r["stage"] else "Override"
        res = L.add(r["report"], r["size_cm"], r["stage"], "SIM-DOCTOR-1", decision, system=out)
        if "QUARANTINED" in res.get("message", ""):
            res = L.add(r["report"], r["size_cm"], r["stage"], "SIM-DOCTOR-2", decision)
        if "retrain" in res:
            log.append(res["retrain"]["message"])
        if progress:
            progress(i + 1, n)
    return L, log


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    L, log = run(n)
    for m in log:
        print("-", m)
    p = L.history()["prequential"]
    first, last = p[:20], p[-20:]
    acc = lambda w: sum(x["correct"] for x in w) / len(w)
    def accc(w):
        c = [x for x in w if x["status"] == "CONFIDENT"]
        return (sum(x["correct"] for x in c) / len(c), len(c) / len(w)) if c else (None, 0)
    print(f"first 20 cases: accuracy {acc(first):.0%}, correct-when-Confident {accc(first)}")
    print(f"last 20 cases:  accuracy {acc(last):.0%}, correct-when-Confident {accc(last)}")
    s = L.summary()
    out = {"n": n, "first20": {"accuracy": acc(first), "acc_conf_and_rate": accc(first)},
           "last20": {"accuracy": acc(last), "acc_conf_and_rate": accc(last)},
           "curve": L.curve(), "versions": s["versions"], "retrain_log": log,
           "note": "Synthetic CT-style reports from a simulated new hospital; prequential (predict-then-learn) scoring."}
    os.makedirs("logs", exist_ok=True)
    json.dump(out, open("logs/learning_curve.json", "w"), indent=1, default=float)
    print("saved logs/learning_curve.json")
