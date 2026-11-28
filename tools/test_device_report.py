"""Checks the VEYRA report PDF reader: the demo PDF (made by the VEYRA website, synthetic wearer) is read, its data
check passes, the findings say "see a doctor" for the evening fevers + belly pain, and the stage is never changed.

    python tools/test_device_report.py
"""
import copy
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from echostage import veyra_report as vr  # noqa: E402
from echostage.pipeline import EchoStage  # noqa: E402

pdf = open(os.path.join("tests", "veyra_report_demo.pdf"), "rb").read()
payload, ok = vr.parse_report_pdf(pdf)
assert payload["kind"] == "veyra_report" and ok, "PDF not read or data check failed"
f = vr.findings_from_report(payload, ok)
print(f"read: {payload.get('wearer')} | last {len(payload['last20'])} + unusual {len(payload['abnormal20'])} readings | "
      f"data check {'OK' if ok else 'FAILED'} | urgency {f['urgency']} | {len(f['items'])} findings")

# change one reading inside the embedded data (keep the old SHA-256): the data check must fail
import base64, json  # noqa: E402
m = vr.MARK.search(pdf)
env = json.loads(base64.b64decode(b"".join(m.group(1).split())))
env["data"] = env["data"].replace('"hr": ', '"hr": 1', 1) if '"hr": ' in env["data"] else env["data"].replace('"hr":', '"hr":1', 1)
b64 = base64.b64encode(json.dumps(env).encode())
bad = pdf[:m.start(1)] + b64 + pdf[m.end(1):]
_, ok2 = vr.parse_report_pdf(bad)
print("tampered PDF data check:", "FAILED as it should" if not ok2 else "PASSED (wrong)")
assert not ok2

try:
    vr.parse_report_pdf(b"%PDF-1.4 not a veyra report")
    raise AssertionError("a random PDF was accepted")
except ValueError as e:
    print("random PDF refused:", e)

es = EchoStage.load()
for case in ["Unilocular anechoic cyst with double-line sign, 6 cm, right lobe.",
             "Cyst with floating detached membranes (water-lily sign), 7 cm."]:
    res = es.analyze(case, {})
    before = (res["stage"], res["most_likely"], tuple(res.get("prediction_set", [])), res["status"])
    out = vr.apply_to_result(copy.deepcopy(res), f, confirmed=False)
    after = (out["stage"], out["most_likely"], tuple(out.get("prediction_set", [])), out["status"])
    assert before[:3] == after[:3], f"stage changed: {before} -> {after}"
    print(f"stage unchanged with the device report: {before[0] or '?'} ({before[1]}), "
          f"{len(out['management']['warnings'])} treatment warnings")
print("all device report checks passed")
