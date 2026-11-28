"""Test the AWS link without an AWS account: moto fakes S3 + DynamoDB in memory.

    pip install boto3 "moto[s3,dynamodb]"
    python tools/test_aws.py

Checks: a doctor's sign-off with a VEYRA report PDF and a scan goes into the local queue, the queue uploads to S3
(report, scan, PDF, case.json) and DynamoDB (one item), /api/cloud/signoffs reads it back, the report text is
de-identified, and an offline Pi keeps the case in the queue instead of losing it.
"""
import io
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
TMP = tempfile.mkdtemp(prefix="echinoai_aws_test_")

os.environ.update(ECHINOAI_AWS="1", AWS_REGION="ap-south-1", ECHINOAI_S3_BUCKET="echinoai-test-cases",
                  ECHINOAI_DDB_TABLE="echinoai-signoffs", ECHINOAI_SITE="test-pi", ECHINOAI_WARMUP="0",
                  AWS_ACCESS_KEY_ID="testing", AWS_SECRET_ACCESS_KEY="testing")
os.environ.pop("AWS_ENDPOINT_URL", None)

import boto3                                        # noqa: E402
from moto import mock_aws                           # noqa: E402

OK = True


def check(name, cond, extra=""):
    global OK
    OK &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  ({extra})" if extra else ""))


with mock_aws():
    s3 = boto3.client("s3", region_name="ap-south-1")
    s3.create_bucket(Bucket="echinoai-test-cases", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
    boto3.client("dynamodb", region_name="ap-south-1").create_table(
        TableName="echinoai-signoffs", BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "site", "AttributeType": "S"},
                              {"AttributeName": "case_id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "site", "KeyType": "HASH"}, {"AttributeName": "case_id", "KeyType": "RANGE"}])

    from fastapi.testclient import TestClient
    from PIL import Image
    from echostage import cloud
    import server.api as api

    cloud.OUTBOX = os.path.join(TMP, "aws_outbox")   # keep the test out of the real queue and audit log
    api.AUDIT = os.path.join(TMP, "audit_log.csv")
    c = TestClient(api.app)

    report = ("Patient: Ravi Kumar, UHID AB1234567, 12/03/2026. Ultrasound liver: 6.2 cm unilocular cyst with "
              "double wall sign, no daughter cysts.")
    with open(os.path.join(ROOT, "tests", "veyra_report_demo.pdf"), "rb") as f:
        dev = c.post("/api/device_report", files={"file": ("veyra.pdf", f, "application/pdf")}).json()
    check("VEYRA report PDF read", "report_id" in dev, dev.get("report_id", dev))

    # scan: stored as the server stores it after /api/image (the image model itself is optional and not tested here)
    api.LAST_IMAGE["img-test"] = (Image.new("RGB", (64, 64), (80, 80, 80)), "Ultrasound")

    res = c.post("/api/analyse", json={"report": report, "size_cm": 6.2, "scan_type": "Ultrasound",
                                        "device_report_id": dev["report_id"]}).json()
    so = c.post("/api/signoff", json={"report": report, "size_cm": 6.2, "scan_type": "Ultrasound",
                                      "clinician": "DR-TEST", "decision": "Accept", "final_stage": res["most_likely"],
                                      "teach_report": False, "case_image_id": "img-test",
                                      "device_report_id": dev["report_id"]}).json()
    check("sign-off queued a case", so.get("case_id") and cloud.pending() == 1, so.get("messages"))

    n = cloud.drain()
    check("queue uploaded", n == 1 and cloud.pending() == 0, f"uploaded {n}")

    keys = sorted(o["Key"] for o in s3.list_objects_v2(Bucket="echinoai-test-cases").get("Contents", []))
    names = {k.rsplit("/", 1)[-1] for k in keys}
    check("S3 has report, scan, VEYRA PDF, case.json",
          {"report.txt", "scan.png", "veyra_report.pdf", "case.json"} <= names, keys)
    check("S3 keys are cases/<site>/<yyyy>/<mm>/<dd>/<case_id>/", all(k.startswith("cases/test-pi/") for k in keys))
    rkey = next(k for k in keys if k.endswith("report.txt"))
    txt = s3.get_object(Bucket="echinoai-test-cases", Key=rkey)["Body"].read().decode()
    check("report de-identified before upload", "Ravi" not in txt and "AB1234567" not in txt and "double wall" in txt, txt)
    head = s3.head_object(Bucket="echinoai-test-cases", Key=rkey)
    check("files encrypted at rest (SSE)", head.get("ServerSideEncryption") == "AES256")
    png = s3.get_object(Bucket="echinoai-test-cases", Key=next(k for k in keys if k.endswith("scan.png")))["Body"].read()
    check("scan is a clean PNG", Image.open(io.BytesIO(png)).format == "PNG")

    items = c.get("/api/cloud/signoffs").json()
    check("DynamoDB item readable via /api/cloud/signoffs", len(items) == 1 and items[0]["clinician"] == "DR-TEST",
          items and {k: items[0][k] for k in ("case_id", "final_stage", "decision")})
    check("DynamoDB item links all files", set(items[0]["files"]) >= {"report.txt", "scan.png", "veyra_report.pdf"})
    check("DynamoDB report preview de-identified", "Ravi" not in items[0]["report"])
    check("size kept as a number", items[0]["size_cm"] == 6.2)
    check("/api/health shows cloud status", c.get("/api/health").json()["cloud"]["enabled"] is True)

    # offline Pi: the upload fails, the case stays in the queue, nothing is lost
    cloud._CLIENTS.clear()
    os.environ["ECHINOAI_S3_BUCKET"] = "bucket-that-does-not-exist"
    so2 = c.post("/api/signoff", json={"report": "CT: calcified cyst, 3 cm.", "clinician": "DR-TEST",
                                       "decision": "Accept", "final_stage": res["most_likely"],
                                       "teach_report": False}).json()
    try:
        cloud.drain()
        failed = False
    except Exception:
        failed = True
    check("offline / failed upload keeps the case queued", failed and cloud.pending() == 1 and so2.get("saved"))
    os.environ["ECHINOAI_S3_BUCKET"] = "echinoai-test-cases"
    cloud._CLIENTS.clear()
    check("queued case goes up once AWS is back", cloud.drain() == 1 and cloud.pending() == 0)

    os.environ["ECHINOAI_AWS"] = "0"
    so3 = c.post("/api/signoff", json={"report": "CT: calcified cyst, 3 cm.", "clinician": "DR-TEST",
                                       "decision": "Accept", "final_stage": res["most_likely"],
                                       "teach_report": False}).json()
    check("AWS off: sign-off works and queues nothing", so3.get("saved") and "case_id" not in so3 and cloud.pending() == 0)

print("\nALL PASS" if OK else "\nSOME CHECKS FAILED")
sys.exit(0 if OK else 1)
