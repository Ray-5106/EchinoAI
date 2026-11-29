"""EchinoAI backend API: runs on the Raspberry Pi (or any laptop as a spare).

One process serves:
  /api/...  JSON API used by the website and the phone app
  /         the built website (web/dist), if it exists

Start:  uvicorn server.api:app --host 0.0.0.0 --port 8000

Same logic as the Streamlit app (echostage/*). Nothing here changes how a stage is decided.
"""
import csv
import io
import json
import os
import threading
import time
from datetime import datetime

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
os.chdir(ROOT)                                   # echostage modules use repo-relative paths (logs/, models/, data/)

from echostage.pipeline import EchoStage, MODEL_PATH, load_csv   # noqa: E402
from echostage.rules import STAGES, PHASE                        # noqa: E402
from echostage.continual import ReportLearner                    # noqa: E402
from echostage.learning import ScanMemory                        # noqa: E402
from echostage import imaging                                    # noqa: E402
from echostage import veyra_report as vreport                    # noqa: E402
from echostage import memory_care                                # noqa: E402
from echostage import cloud                                      # noqa: E402  AWS (optional, off by default)

VERSION = "web-0.1"
AUDIT = os.path.join("logs", "audit_log.csv")
WEB_DIST = os.path.join(ROOT, "web", "dist")


# ---------------- JSON safety ----------------
def clean(o):
    """numpy / sets / tuples → plain JSON types, recursively."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, float) and (o != o or o in (float("inf"), float("-inf"))):
        return None
    return o


# ---------------- model + state ----------------
def _base_model():
    if not os.path.exists(MODEL_PATH):
        from echostage.synthetic import generate
        es = EchoStage().train(generate(300, seed=42))
        es.save()
        return es
    return EchoStage.load()


LEARNER = ReportLearner(base=_base_model(), background=True)   # retrains in a thread: doctors never wait
SCANS = ScanMemory()
LOCK = threading.Lock()                          # one analysis / retrain at a time (Pi has 4 cores, keep it simple)
LAST_IMAGE = {}                                  # image_id → (PIL image, modality); small, last few only


def model():
    return LEARNER.active()


# ---------------- app ----------------
app = FastAPI(title="EchinoAI API", version=VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------------- warm-up ----------------
# On a Pi 4 the first CT image takes ~55 s (torch import + model load); after that ~6 s.
# Load the CT model in the background right after start, so the first doctor (or judge) does not wait.
def _warm_up():
    try:
        from PIL import Image
        with LOCK:
            imaging.analyze_image(Image.new("RGB", (256, 256), (90, 90, 90)), "CT scan")
        print("EchinoAI: CT image model warmed up", flush=True)
    except Exception as e:                       # never stops the server: the image model is optional
        print(f"EchinoAI: CT warm-up skipped ({e})", flush=True)


@app.on_event("startup")
def _start_warm_up():
    if os.environ.get("ECHINOAI_WARMUP", "1") != "0":
        threading.Thread(target=_warm_up, daemon=True).start()
    cloud.start()                                # AWS uploader thread, only if ECHINOAI_AWS=1


class AnalyseIn(BaseModel):
    report: str = Field(..., min_length=1, max_length=20000)
    size_cm: float | None = None
    scan_type: str = "Ultrasound"
    complication: str | None = None              # rupture / infection / biliary communication / none
    serology: str | None = None
    device_report_id: str | None = None           # from /api/device_report (wearable report PDF the patient brought)


class SignoffIn(BaseModel):
    report: str
    size_cm: float | None = None
    scan_type: str = "Ultrasound"
    clinician: str
    decision: str = "Accept"                     # Accept | Override
    final_stage: str
    reason: str = ""
    teach_report: bool = True
    image_id: str | None = None                  # teach the scan memory too (from /api/image)
    case_image_id: str | None = None             # scan to keep with the case in AWS S3 (from /api/image)
    device_report_id: str | None = None          # VEYRA report PDF the patient brought (from /api/device_report)
    share_case: bool = True                      # False = keep this case on the Pi only


def _fields(size_cm, complication=None, serology=None):
    f = {}
    if size_cm is not None:
        f["size_cm"] = float(size_cm)
    if complication and complication != "none":
        f["is_complicated"] = True
    if serology and serology != "(not done)":
        f["serology"] = serology
    return f


def _eval():
    try:
        with open(os.path.join("logs", "eval_results.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


@app.get("/api/health")
def health():
    s = LEARNER.summary()
    return {"ok": True, "version": VERSION, "model_version": s["active"], "n_learned": s["n_learned"],
            "image_models": {m: imaging.model_status(m)[1] for m in ("CT scan", "Ultrasound", "MRI")},
            "storage": _storage(s), "cloud": cloud.status(), "time": datetime.now().isoformat(timespec="seconds")}


def _storage(s=None):
    """SD card + memory sizes: learning pauses below 10% free space, the app keeps working."""
    s = s or LEARNER.summary()
    disk = memory_care.disk_status(ROOT)
    scans = {}
    for m in ("Ultrasound", "CT scan", "MRI"):
        h = SCANS.history(m)
        scans[m] = {"confirmed": h.get("n_added", 0), "last_cleanup": h.get("last_cleanup")}
    return {"disk": disk, "learning_paused": not disk["ok"], "report_memory": s.get("memory"),
            "scan_memories": scans, "memory_store_mb": memory_care.dir_size_mb(os.path.join(ROOT, "memory_store")),
            "logs_mb": memory_care.dir_size_mb(os.path.join(ROOT, "logs")),
            "caps": {"report_memory": LEARNER.memory_cap, "scan_memory_per_type": 2000}}


@app.get("/api/meta")
def meta():
    """Everything the UI needs once: stages, phases, sample cases, honest test numbers."""
    samples = []
    for f in ("tests/hard_cases.csv", "tests/hard_cases_ct_mri.csv"):
        if os.path.exists(f):
            for r in load_csv(f):
                samples.append({"case_id": r["case_id"], "note": r.get("note", ""), "report": r["report"],
                                "size_cm": r.get("size_cm") or None})
    return clean({"stages": STAGES, "phases": PHASE, "samples": samples, "eval": _eval(),
                  "scan_types": ["Ultrasound", "CT scan", "MRI"],
                  "modality_notes": getattr(imaging, "MODALITY_NOTES", {})})


@app.post("/api/analyse")
def analyse(inp: AnalyseIn):
    with LOCK:
        res = model().analyze(inp.report, _fields(inp.size_cm, inp.complication, inp.serology))
    res["model_version"] = LEARNER.summary()["active"]
    res["scan_type"] = inp.scan_type
    dev = DEVICE_REPORTS.get(inp.device_report_id or "")
    if dev:                                       # device report: decision factor AROUND the stage, never the stage
        confirmed = bool(inp.complication and inp.complication != "none")
        res = vreport.apply_to_result(res, dev, confirmed)
        res["device"] = dict(res["device"], complication_confirmed=confirmed)
    return clean(res)


DEVICE_REPORTS = {}
DEVICE_PDFS = {}                                  # report_id -> PDF bytes, last 5 only, kept for the AWS case store


@app.post("/api/device_report")
async def device_report(file: UploadFile = File(...)):
    """Report PDF that the patient downloaded from their VEYRA wearable and brought in -> findings for the doctor."""
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "Report too large (5 MB max).")
    try:
        payload, ok = vreport.parse_report_pdf(data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "Could not read this VEYRA report.")
    f = vreport.findings_from_report(payload, ok)
    rid = f"dev{int(time.time() * 1000)}"
    DEVICE_REPORTS[rid] = f
    for k in list(DEVICE_REPORTS)[:-20]:
        DEVICE_REPORTS.pop(k, None)
    if cloud.enabled():
        DEVICE_PDFS[rid] = data
        for k in list(DEVICE_PDFS)[:-5]:
            DEVICE_PDFS.pop(k, None)
    return clean(dict(f, report_id=rid))


@app.post("/api/image")
async def image(file: UploadFile = File(...), scan_type: str = Form("CT scan")):
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "Image too large (25 MB max).")
    dmod = imaging.dicom_modality(data, file.filename or "")
    if dmod and dmod != scan_type:
        raise HTTPException(422, f"This DICOM file says it is {dmod}, but {scan_type} is selected.")
    try:
        img = imaging.load_image(data, file.filename or "")
    except Exception:
        raise HTTPException(422, "Could not open that image. Try PNG, JPG or DICOM.")
    with LOCK:
        out = imaging.analyze_image(img, scan_type)
        out["memory"] = SCANS.query(img, scan_type)
    image_id = f"img{int(time.time() * 1000)}"
    LAST_IMAGE[image_id] = (img, scan_type)
    for k in list(LAST_IMAGE)[:-8]:
        LAST_IMAGE.pop(k, None)
    out["image_id"] = image_id
    out["experimental"] = True
    card = (out.get("model_card") or {})
    ps = card.get("patient_safe") or {}
    if ps.get("acc"):
        iv = card.get("inactive_vs_not")
        if isinstance(iv, dict):                  # the CT card stores {"acc": 0.79}, the MRI script a plain number
            iv = iv.get("acc")
        unit = card.get("unit", "stage")
        base = card.get("baseline", 0.30)
        out["note"] = (f"Experimental. Tested on patients it never saw, it picks the right {unit} {ps['acc']:.0%} of the time "
                       f"(always guessing the commonest {unit}: {base:.0%})"
                       + (f" and tells inactive from active or transitional cysts {iv:.0%} of the time" if iv else "")
                       + ". The stage comes from the written report.")
    elif scan_type == "CT scan":
        out["note"] = ("Experimental. On patients the model has never seen, the CT image model is only slightly better "
                       "than guessing (about 32% vs 30%). The stage comes from the written report.")
    else:
        out["note"] = "Experimental. The stage comes from the written report."
    for t in out["memory"].get("top_k", []):
        t.pop("thumb", None)
    return clean(out)


@app.post("/api/signoff")
def signoff(inp: SignoffIn):
    if inp.decision not in ("Accept", "Override"):
        raise HTTPException(422, "decision must be Accept or Override")
    if inp.final_stage not in STAGES:
        raise HTTPException(422, f"final_stage must be one of {STAGES}")
    if inp.decision == "Override" and not inp.reason.strip():
        raise HTTPException(422, "Please give a reason for the override.")
    if not inp.clinician.strip():
        raise HTTPException(422, "A clinician name or ID is required.")
    with LOCK:
        res = model().analyze(inp.report, _fields(inp.size_cm))
        row = {"time": datetime.now().isoformat(timespec="seconds"), "clinician": inp.clinician[:40],
               "scan_type": inp.scan_type, "report": inp.report[:300], "system_stage": res["stage"] or "",
               "system_status": res["status"], "prediction_set": "|".join(res["prediction_set"]),
               "decision": inp.decision, "final_stage": inp.final_stage, "reason": inp.reason}
        _audit(row)
        out = {"saved": True, "messages": ["Saved to the audit log."]}
        if inp.teach_report:
            lr = LEARNER.add(inp.report, inp.size_cm, inp.final_stage, inp.clinician, inp.decision, system=res)
            out["learn"] = lr
            out["messages"].append(lr["message"])
            if "retrain" in lr:
                out["messages"].append("Retraining: " + lr["retrain"]["message"])
        if inp.image_id and inp.image_id in LAST_IMAGE:
            img, mod = LAST_IMAGE[inp.image_id]
            r = SCANS.add(img, mod, inp.final_stage, inp.clinician, inp.decision)
            out["messages"].append(r["message"])
    if inp.share_case and cloud.enabled():       # AWS: queued locally, uploaded in the background
        try:
            img = LAST_IMAGE.get(inp.case_image_id or inp.image_id or "", (None, None))[0]
            pdf = DEVICE_PDFS.get(inp.device_report_id or "")
            case_id = cloud.queue_case(dict(row, size_cm=inp.size_cm, model_version=LEARNER.summary()["active"],
                                            system_most_likely=res.get("most_likely")),
                                       report=inp.report, image=img, device_pdf=pdf)
            parts = ["report"] + (["scan"] if img is not None else []) + (["VEYRA PDF"] if pdf else [])
            out["case_id"] = case_id
            out["messages"].append(f"Case {case_id} ({', '.join(parts)}) queued for the AWS case store.")
        except Exception as e:                   # never lose a sign-off because of the cloud
            out["messages"].append(f"AWS upload not queued ({type(e).__name__}). Saved on the Pi.")
    return clean(out)


# ---------------- AWS (optional) ----------------
@app.get("/api/cloud")
def cloud_status():
    return cloud.status()


@app.get("/api/cloud/signoffs")
def cloud_signoffs(limit: int = 20):
    """Latest sign-offs from the DynamoDB database (newest first)."""
    if not cloud.enabled():
        raise HTTPException(404, "AWS is not turned on for this server (ECHINOAI_AWS=1).")
    try:
        return clean(cloud.recent(limit))
    except Exception as e:
        raise HTTPException(503, f"AWS not reachable: {type(e).__name__}")


@app.post("/api/cloud/sync")
def cloud_sync():
    """Upload the queue now (instead of waiting for the background thread)."""
    if not cloud.enabled():
        raise HTTPException(404, "AWS is not turned on for this server (ECHINOAI_AWS=1).")
    try:
        n = cloud.drain()
    except Exception as e:
        raise HTTPException(503, f"AWS not reachable: {type(e).__name__}: {e}")
    return {"uploaded": n, "pending": cloud.pending()}


def _audit(row):
    os.makedirs("logs", exist_ok=True)
    new = not os.path.exists(AUDIT)
    fields = list(row.keys())
    if not new:
        with open(AUDIT, encoding="utf-8") as f:
            fields = next(csv.reader(f), fields) or fields
    with open(AUDIT, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


@app.get("/api/audit")
def audit(limit: int = 50):
    if not os.path.exists(AUDIT):
        return []
    return load_csv(AUDIT)[-limit:][::-1]


# ---------------- continuous learning ----------------
@app.get("/api/learning")
def learning():
    return clean({"summary": LEARNER.summary(), "curve": LEARNER.curve(), "events": LEARNER.history()["events"][-40:]})


@app.post("/api/learning/rollback")
def rollback():
    with LOCK:
        return {"message": LEARNER.rollback()}


DEMO = {"running": False, "done": 0, "total": 0, "message": ""}


@app.post("/api/learning/demo")
def learning_demo(n: int = 60):
    """'A new hospital sends n CT reports': feeds synthetic new-hospital reports through sign-off, in the background."""
    if DEMO["running"]:
        return DEMO
    from echostage.synthetic import generate_new_hospital

    rows = list(generate_new_hospital(max(1, min(n, 200)), seed=int(time.time()) % 10000))
    DEMO.update(running=True, done=0, total=len(rows), message="Running")

    def work():
        try:
            for r in rows:                       # same as the Streamlit demo: simulated doctor confirms each case
                with LOCK:
                    o = LEARNER.active().analyze(r["report"], {"size_cm": r["size_cm"]})
                    dec = "Accept" if o["most_likely"] == r["stage"] else "Override"
                    out = LEARNER.add(r["report"], r["size_cm"], r["stage"], "SIM-DOCTOR-1", dec, system=o)
                    if "QUARANTINED" in out.get("message", ""):
                        LEARNER.add(r["report"], r["size_cm"], r["stage"], "SIM-DOCTOR-2", dec)
                DEMO["done"] += 1
            DEMO["message"] = "Done"
        except Exception as e:
            DEMO["message"] = f"Stopped: {type(e).__name__}: {e}"
        finally:
            DEMO["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return DEMO


@app.get("/api/learning/demo")
def learning_demo_status():
    return DEMO


# ---------------- website ----------------
if os.path.isdir(WEB_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(WEB_DIST, "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def site(path: str):
        f = os.path.join(WEB_DIST, path)
        if path and os.path.isfile(f) and os.path.abspath(f).startswith(WEB_DIST):
            return FileResponse(f)
        # The app uses #page links, so any other path is a wrong link: show the 404 page with a real 404 status
        nf = os.path.join(WEB_DIST, "404.html")
        if path and not path.startswith("api/") and os.path.isfile(nf):
            return FileResponse(nf, status_code=404)
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(os.path.join(WEB_DIST, "index.html"))
else:
    @app.get("/", include_in_schema=False)
    def root():
        return JSONResponse({"ok": True, "message": "EchinoAI API is running. Website not built yet (web/dist). "
                                                    "API docs: /docs"})
