"""Does erasing Hopfield memory hurt?  python tools/test_memory_care.py
Shrinks the report case memory with memory_care.consolidate to smaller caps and re-runs the full evaluation
(synthetic test n=560 + hand-written hard cases) and checks how often the answer changes."""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from echostage.continual import ReportLearner, _clone, score   # noqa: E402
from echostage.pipeline import EchoStage, MODEL_PATH, load_csv  # noqa: E402

base = EchoStage.load(MODEL_PATH)
rows = {"synthetic": load_csv("data/synthetic/test.csv"), "hard": load_csv("tests/hard_cases.csv")}
ref = {k: score(base, v) for k, v in rows.items()}
ref_out = {k: [base.analyze(r["report"], {"size_cm": float(r["size_cm"])} if r.get("size_cm") else {}) for r in v] for k, v in rows.items()}
print(f"full memory: {len(base.memory.y)} patterns")
for k in rows:
    print(f"  {k:9s} top1 {ref[k]['top1']:.3f}  right-when-Confident {ref[k]['acc_conf']:.3f}  Confident {ref[k]['conf_rate']:.3f}  coverage {ref[k]['coverage']:.3f}")
ok_all = True
for cap in (1000, 600):
    m = _clone(base)
    L = ReportLearner(root="/tmp/_mc_test", memory_cap=cap)
    t = time.time(); rep = L.tidy(m); dt = time.time() - t
    print(f"\ncap {cap}: {rep['before']} -> {rep['after']} patterns in {dt:.1f} s  (merged {rep['merged_duplicates']}, "
          f"erased easy {rep['erased_easy']}, erased oldest {rep['erased_oldest']}; weight kept {rep['total_weight_after']:.0f}/{rep['total_weight_before']:.0f})")
    print("  per stage:", rep["by_stage_after"])
    for k, v in rows.items():
        s = score(m, v)
        out = [m.analyze(r["report"], {"size_cm": float(r["size_cm"])} if r.get("size_cm") else {}) for r in v]
        same = np.mean([a["most_likely"] == b["most_likely"] and a["status"] == b["status"] for a, b in zip(out, ref_out[k])])
        print(f"  {k:9s} top1 {s['top1']:.3f}  right-when-Confident {s['acc_conf']:.3f}  Confident {s['conf_rate']:.3f}  "
              f"coverage {s['coverage']:.3f}  | same answer + same status as full memory: {same:.1%}")
        if k == "hard" and s["acc_conf"] < ref["hard"]["acc_conf"] - 1e-9:
            ok_all = False
print("\nhard cases still 100% right when Confident at every cap:", ok_all)
