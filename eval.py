"""Train EchinoAI and evaluate. Run:  python eval.py
Reports: accuracy, macro-F1, per-class recall, confusion matrix, rule-vs-ML agreement,
conformal coverage & set size, abstain/review rate, accuracy on CONFIDENT cases, calibration (ECE).
"""
import json
import os
import sys
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, recall_score, confusion_matrix

from echostage.synthetic import generate, save_csv
from echostage.pipeline import EchoStage, load_csv
from echostage.rules import STAGES

os.makedirs("data/synthetic", exist_ok=True)
if not os.path.exists("data/synthetic/train.csv"):
    save_csv(generate(300, seed=42), "data/synthetic/train.csv")
    save_csv(generate(80, seed=7), "data/synthetic/test.csv")

train = load_csv("data/synthetic/train.csv")
es = EchoStage().train(train)
es.save()
print("calibration:", json.dumps(es.cal_stats, indent=1))


def evaluate(rows, name):
    top1 = []
    y, pred, rule_pred, ml_pred, in_set, set_sz, status = [], [], [], [], [], [], []
    for r in rows:
        f = {"size_cm": float(r["size_cm"])} if r.get("size_cm") else {}
        out = es.analyze(r["report"], f)
        y.append(r["stage"])
        pred.append(out["stage"] or "NONE")
        top1.append(out["most_likely"])
        rule_pred.append(out["engines"]["rules"] or "NONE")
        ml_pred.append(out["engines"]["ml"])
        in_set.append(r["stage"] in out["prediction_set"])
        set_sz.append(len(out["prediction_set"]))
        status.append(out["status"])
    y, pred = np.array(y), np.array(pred)
    conf = np.array([s == "CONFIDENT" for s in status])
    res = {
        "n": len(y),
        "accuracy_top1_fused": accuracy_score(y, top1),
        "accuracy_fused_with_abstain": accuracy_score(y, pred),
        "macro_f1_fused": f1_score(y, pred, labels=STAGES, average="macro", zero_division=0),
        "accuracy_rules_only": accuracy_score(y, rule_pred),
        "accuracy_ml_only": accuracy_score(y, ml_pred),
        "rule_ml_agreement": float(np.mean(np.array(rule_pred) == np.array(ml_pred))),
        "conformal_coverage": float(np.mean(in_set)),
        "avg_set_size": float(np.mean(set_sz)),
        "confident_rate": float(conf.mean()),
        "accuracy_on_confident": float((y[conf] == pred[conf]).mean()) if conf.any() else None,
        "review_or_insufficient_rate": float(1 - conf.mean()),
        "per_class_recall": dict(zip(STAGES, recall_score(y, pred, labels=STAGES, average=None, zero_division=0).round(3).tolist())),
    }
    print(f"\n=== {name} ===")
    for k, v in res.items():
        print(f"{k:28s} {v}")
    print("confusion (rows=true, cols=pred, NONE = abstained):", STAGES + ["NONE"])
    print(confusion_matrix(y, pred, labels=STAGES + ["NONE"])[:len(STAGES)])
    return res


results = {"calibration": es.cal_stats,
           "synthetic_test": evaluate(load_csv("data/synthetic/test.csv"), "Synthetic held-out test, ultrasound (different seed)"),
           "hard_cases": evaluate(load_csv("tests/hard_cases.csv"), "hand-written hard cases (H01-H44)")}
if os.path.exists("data/synthetic/test_ct_mri.csv"):
    results["synthetic_test_ct_mri"] = evaluate(load_csv("data/synthetic/test_ct_mri.csv"), "Synthetic held-out test, CT + MRI reports")
if os.path.exists("tests/hard_cases_ct_mri.csv"):
    results["hard_cases_ct_mri"] = evaluate(load_csv("tests/hard_cases_ct_mri.csv"), "hand-written CT + MRI cases (M01-M14)")
os.makedirs("logs", exist_ok=True)
json.dump(results, open("logs/eval_results.json", "w"), indent=1, default=float)
print("\nsaved logs/eval_results.json")
