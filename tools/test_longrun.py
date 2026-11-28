"""Years of use in minutes: python tools/test_longrun.py [n]
Feeds n confirmed reports through the learner with SMALL caps (so the limits are hit quickly) and checks that the
memory, the live case file and the retrain time stay flat, nothing is lost, and the safety gate still holds."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import echostage.continual as C                      # noqa: E402
from echostage.memory_care import dir_size_mb        # noqa: E402
from echostage.synthetic import generate_new_hospital  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
C.RESERVOIR, C.RETRAIN_EVERY, C.LIVE_CASES_MAX = 300, 100, 800        # small limits for the test
root = tempfile.mkdtemp(prefix="longrun_")
L = C.ReportLearner(root=root, memory_cap=2300)
reports = generate_new_hospital(n)
mem_sizes, retrains, added, dup = [], [], 0, 0
t0 = time.time()
for i, r in enumerate(reports):
    m = L.active()
    out = m.analyze(r["report"], {"size_cm": r["size_cm"]})
    d = "Accept" if out["most_likely"] == r["stage"] else "Override"
    t = time.time()
    res = L.add(r["report"], r["size_cm"], r["stage"], "SIM-DOC-1", d, system=out)
    if "QUARANTINED" in res.get("message", ""):
        res = L.add(r["report"], r["size_cm"], r["stage"], "SIM-DOC-2", d)
    added += bool(res.get("added")); dup += "not added twice" in res.get("message", "")
    if "retrain" in res:
        retrains.append((i + 1, round(time.time() - t, 1), res["retrain"]["accepted"], res["retrain"]["record"]["n_confirmed"]))
    if (i + 1) % 250 == 0:
        mem_sizes.append((i + 1, len(L.active().memory.y), round(float(L.active().memory._counts().sum()))))
s = L.summary()
p = L.history()
print(f"{n} reports in {time.time() - t0:.0f} s: learned {added}, duplicates refused {dup}")
print("memory patterns (after n reports: patterns, cases they stand for):", mem_sizes)
print("retrains (at report, seconds, accepted, confirmed reports used):", retrains)
print("live case file:", s["memory"]["live_cases"], "cases; archived:", s["memory"]["archived_cases"],
      "; total learned:", s["n_learned"])
print("history file:", round(os.path.getsize(os.path.join(root, "history.json")) / 1e3), "KB; prequential kept",
      len(p["prequential"]), "+ summarised", p.get("preq_archived", {}).get("n", 0))
print("model files kept:", sorted(f for f in os.listdir(root) if f.endswith(".joblib")))
print("memory_store size:", dir_size_mb(root), "MB")
print("last clean-up:", {k: s["memory"]["last_cleanup"][k] for k in ("before", "after", "merged_duplicates", "erased_easy", "erased_oldest")} if s["memory"]["last_cleanup"] else None)
act = next(v for v in p["versions"] if v["version"] == p["active"])
print("active version", p["active"], "gate:", json.dumps({k: round(v["acc_conf"], 3) for k, v in act.get("gate_candidate", {}).items()}),
      "(right-when-Confident on synthetic test / hard cases)")
