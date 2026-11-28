"""EchinoAI on AWS (optional). Off unless ECHINOAI_AWS=1, and the app works exactly the same without it.

  DynamoDB table  = the sign-off database: one item per doctor sign-off (stage, decision, reason, file links)
  S3 bucket       = the patient-data store: for each signed-off case, the de-identified report text, the scan
                    image (CT / ultrasound / MRI) and the VEYRA report PDF the patient brought

The Raspberry Pi stays the server. A sign-off is saved to the local audit log first and then put in a local
queue (logs/aws_outbox/). A background thread uploads the queue, so the doctor never waits on the internet, and
if the Pi is offline the cases wait on the SD card and go up when the connection is back.

EchinoAI and VEYRA are separate products: nothing here talks to VEYRA. The VEYRA PDF only arrives because the
doctor uploaded it in EchinoAI.

Settings (environment; deploy/aws/pi_enable_aws.sh writes them to /etc/echinoai/aws.env):
  ECHINOAI_AWS=1                       turn it on
  AWS_REGION=ap-southeast-2            Sydney (the hackathon account allows only this; ap-south-1 = Mumbai for India)
  ECHINOAI_S3_BUCKET=<bucket>          private, encrypted patient-data bucket
  ECHINOAI_DDB_TABLE=echinoai-signoffs
  ECHINOAI_SITE=pi-1                   which hospital / Pi this is (the table's partition key)
  ECHINOAI_S3_SEND_PDF=1               0 = do not upload VEYRA PDFs (they carry the wearer's name)
  AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY   keys of the echinoai-pi IAM user (can only use this bucket + table)

Command line (on the Pi, from the repo folder, with the same environment):
  python -m echostage.cloud check            test the bucket and table, print the status
  python -m echostage.cloud drain            upload the queue now
  python -m echostage.cloud recent [N]       last N sign-offs from DynamoDB
  python -m echostage.cloud backup FILE      copy a backup archive to s3://<bucket>/backups/<site>/
"""
import json
import os
import shutil
import sys
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTBOX = os.path.join(ROOT, "logs", "aws_outbox")
CONTENT_TYPES = {"report.txt": "text/plain; charset=utf-8", "scan.png": "image/png",
                 "veyra_report.pdf": "application/pdf", "case.json": "application/json"}

STATE = {"running": False, "uploaded": 0, "last_upload": None, "last_error": None}
_WAKE = threading.Event()
_LOCK = threading.Lock()
_CLIENTS = {}


def _env(k, d=""):
    return (os.environ.get(k) or d).strip()


def enabled():
    return _env("ECHINOAI_AWS") == "1"


def config():
    return {"enabled": enabled(), "region": _env("AWS_REGION", "ap-southeast-2"), "bucket": _env("ECHINOAI_S3_BUCKET"),
            "table": _env("ECHINOAI_DDB_TABLE", "echinoai-signoffs"), "site": _env("ECHINOAI_SITE", "pi-1"),
            "send_pdf": _env("ECHINOAI_S3_SEND_PDF", "1") != "0"}


def _boto3_ok():
    try:
        import boto3  # noqa: F401
        return True
    except ImportError:
        return False


def _clients():
    """(s3 client, DynamoDB table). Created once; boto3 reads the keys from the environment or ~/.aws."""
    c = config()
    key = (c["region"], c["bucket"], c["table"])
    if _CLIENTS.get("key") != key:
        import boto3
        from botocore.config import Config
        if not c["bucket"]:
            raise RuntimeError("ECHINOAI_S3_BUCKET is not set")
        cfg = Config(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=10, read_timeout=60)
        sess = boto3.session.Session(region_name=c["region"])
        _CLIENTS.update(key=key, s3=sess.client("s3", config=cfg),
                        table=sess.resource("dynamodb", config=cfg).Table(c["table"]))
    return _CLIENTS["s3"], _CLIENTS["table"]


def pending():
    if not os.path.isdir(OUTBOX):
        return 0
    return sum(1 for d in os.listdir(OUTBOX) if not d.endswith(".tmp"))


def status():
    """For /api/health and /api/cloud. Never shows keys."""
    c = config()
    return dict(c, boto3=_boto3_ok(), pending=pending(), **STATE)


# ---------------- queue a signed-off case ----------------
def queue_case(signoff, report=None, image=None, device_pdf=None):
    """Called right after the local audit log is written. Puts the case in the outbox and returns its case_id
    (or None when AWS is off). Only writes local files, so it is fast and works offline."""
    if not enabled():
        return None
    from echostage.continual import deidentify_text
    c = config()
    now = datetime.now(timezone.utc)
    case_id = now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]   # sorts by time
    prefix = f"cases/{c['site']}/{now:%Y/%m/%d}/{case_id}/"
    tmp = os.path.join(OUTBOX, case_id + ".tmp")
    os.makedirs(tmp, exist_ok=True)
    files = {}

    if report:
        with open(os.path.join(tmp, "report.txt"), "w", encoding="utf-8") as f:
            f.write(deidentify_text(report))
        files["report.txt"] = prefix + "report.txt"
    if image is not None:
        from echostage.learning import deidentify             # pixels only: no DICOM tags, EXIF or file name
        clean = deidentify(image)[0]
        clean.save(os.path.join(tmp, "scan.png"), format="PNG", optimize=True)
        files["scan.png"] = prefix + "scan.png"
    if device_pdf and c["send_pdf"]:
        with open(os.path.join(tmp, "veyra_report.pdf"), "wb") as f:
            f.write(device_pdf)
        files["veyra_report.pdf"] = prefix + "veyra_report.pdf"

    row = dict(signoff)
    if "report" in row:
        row["report"] = deidentify_text(row["report"])[:300]
    item = dict(row, site=c["site"], case_id=case_id, created_at=now.isoformat(timespec="seconds"),
                s3_bucket=c["bucket"], s3_prefix=prefix, files=files)
    with open(os.path.join(tmp, "case.json"), "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False, indent=1)
    files_with_json = dict(files, **{"case.json": prefix + "case.json"})
    with open(os.path.join(tmp, "item.json"), "w", encoding="utf-8") as f:
        json.dump(dict(item, files=files_with_json), f, ensure_ascii=False)
    os.replace(tmp, os.path.join(OUTBOX, case_id))            # complete case appears at once, never half-written
    _WAKE.set()
    return case_id


# ---------------- upload ----------------
def drain():
    """Upload every queued case: files to S3 first, then the DynamoDB item (so the database never points at a
    missing file), then remove it from the outbox. Returns how many went up. Raises on the first failure."""
    if not os.path.isdir(OUTBOX):
        return 0
    with _LOCK:
        s3, table = _clients()
        bucket = config()["bucket"]
        n = 0
        for case_id in sorted(os.listdir(OUTBOX)):
            d = os.path.join(OUTBOX, case_id)
            if case_id.endswith(".tmp") or not os.path.isfile(os.path.join(d, "item.json")):
                continue
            with open(os.path.join(d, "item.json"), encoding="utf-8") as f:
                item = json.load(f)
            for name, key in item.get("files", {}).items():
                s3.upload_file(os.path.join(d, name), bucket, key,
                               ExtraArgs={"ContentType": CONTENT_TYPES.get(name, "application/octet-stream"),
                                          "ServerSideEncryption": "AES256"})
            item["s3_bucket"] = bucket
            item["uploaded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            table.put_item(Item=_to_dynamo(item))
            shutil.rmtree(d, ignore_errors=True)
            n += 1
            STATE["uploaded"] += 1
            STATE["last_upload"] = item["uploaded_at"]
        return n


def _to_dynamo(o):
    """JSON → DynamoDB types (floats must be Decimal)."""
    return json.loads(json.dumps(o, default=str), parse_float=Decimal)


def _from_dynamo(o):
    if isinstance(o, dict):
        return {k: _from_dynamo(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_from_dynamo(v) for v in o]
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    return o


def _loop():
    while True:
        wait = 300                                            # also retries every 5 min in case a wake was missed
        try:
            if pending():
                drain()
            STATE["last_error"] = None
        except Exception as e:                                # offline, wrong keys...: keep the queue, try again
            STATE["last_error"] = f"{type(e).__name__}: {e}"[:300]
            wait = 60
        _WAKE.wait(wait)
        _WAKE.clear()


def start():
    """Start the background uploader once (server start-up). Does nothing when AWS is off."""
    if not enabled() or STATE["running"]:
        return
    if not _boto3_ok():
        STATE["last_error"] = "boto3 is not installed: pip install boto3"
        return
    STATE["running"] = True
    threading.Thread(target=_loop, daemon=True, name="echinoai-aws").start()


# ---------------- read back ----------------
def recent(limit=20):
    """Latest sign-offs for this site, newest first, straight from DynamoDB."""
    from boto3.dynamodb.conditions import Key
    _, table = _clients()
    r = table.query(KeyConditionExpression=Key("site").eq(config()["site"]), ScanIndexForward=False,
                    Limit=max(1, min(int(limit), 200)))
    return _from_dynamo(r.get("Items", []))


def file_link(key, minutes=10):
    """Short-lived download link for one case file (S3 presigned URL)."""
    s3, _ = _clients()
    return s3.generate_presigned_url("get_object", Params={"Bucket": config()["bucket"], "Key": key},
                                     ExpiresIn=int(minutes * 60))


def backup(path):
    s3, _ = _clients()
    c = config()
    key = f"backups/{c['site']}/{os.path.basename(path)}"
    s3.upload_file(path, c["bucket"], key, ExtraArgs={"ServerSideEncryption": "AES256"})
    return f"s3://{c['bucket']}/{key}"


def check():
    """Write a small heartbeat to S3 and read the table description: proves keys, bucket and table all work."""
    s3, table = _clients()
    c = config()
    s3.put_object(Bucket=c["bucket"], Key=f"heartbeat/{c['site']}.json", ServerSideEncryption="AES256",
                  Body=json.dumps({"site": c["site"], "time": datetime.now(timezone.utc).isoformat()}).encode(),
                  ContentType="application/json")
    t = table.meta.client.describe_table(TableName=c["table"])["Table"]
    return {"bucket": c["bucket"], "table": c["table"], "table_status": t["TableStatus"], "region": c["region"]}


def _main(argv):
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "backup" and len(argv) < 3:
        print("usage: python -m echostage.cloud backup FILE")
        return 1
    if cmd != "backup" and not enabled():
        print("AWS is off (set ECHINOAI_AWS=1 and the other settings, see deploy/aws/README.md)")
        return 1
    if cmd == "check":
        print(json.dumps(dict(check(), pending=pending()), indent=1))
    elif cmd == "drain":
        print(f"uploaded {drain()} case(s), {pending()} left")
    elif cmd == "recent":
        for it in recent(int(argv[2]) if len(argv) > 2 else 10):
            print(it["case_id"], it.get("clinician", ""), it.get("decision", ""), it.get("final_stage", ""),
                  ", ".join(it.get("files", {})))
    elif cmd == "backup":
        if not (enabled() and config()["bucket"] and _boto3_ok()):
            print("S3 backup skipped (AWS off, no bucket set or boto3 missing)")
            return 0
        print("backup ->", backup(argv[2]))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
