"""Reads the report PDF that a patient brings from their VEYRA wearable (a separate product: github.com/Ray-5106/VEYRA).

EchinoAI has no link to the wearable. The patient downloads the PDF from the device's own website and brings it to the
doctor, and the doctor uploads it here together with the scan. The data is embedded in the PDF (a marker block with
base64 JSON, plus an attached veyra_report.json) with a SHA-256 check.

The report NEVER changes the WHO stage (stages are defined on imaging). It changes what is around it: a suspected
complication for the doctor to confirm, the urgency, "check the lungs", exposure risk.
The symptom and risk keys and FEVER_RISE must match the VEYRA firmware (VEYRA repo: mock/veyra_report.py).
"""
import base64
import hashlib
import json
import re
import time

SYMPTOMS = {
    "ruq_pain": "Pain or heaviness in the upper right belly",
    "lump": "A lump or swelling in the belly",
    "jaundice": "Yellow eyes or skin",
    "cough": "Cough for more than 2 weeks",
    "blood_cough": "Coughing up blood or salty clear fluid",
    "breathless": "Chest pain or short of breath",
    "rash": "Itchy rash or hives",
    "fever_felt": "Feeling feverish or chills",
}

RISKS = {
    "cattle": "Handles cattle, sheep or goats",
    "dogs": "Has dogs at home or works with dogs",
    "offal": "Dogs eat raw offal or slaughter waste",
    "slaughter": "Works at a slaughterhouse or with carcasses",
    "endemic": "Lives in an area where hydatid disease is common",
    "family": "Someone in the family had hydatid disease",
}

FEVER_RISE = 1.0        # skin temp rise from own baseline (deg C) that counts as fever


MARK = re.compile(rb"VEYRA-JSON-BEGIN\s*([A-Za-z0-9+/=\s]+?)\s*VEYRA-JSON-END")


def parse_report_pdf(pdf_bytes):
    """-> (payload, checksum_ok). Raises ValueError with a message for the doctor if it is not a VEYRA report."""
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("This is not a PDF file.")
    m = MARK.search(pdf_bytes)
    raw = None
    if m:
        raw = base64.b64decode(re.sub(rb"\s+", b"", m.group(1)))
    else:                                   # re-saved PDF: look for the attached veyra_report.json
        try:
            import io
            from pypdf import PdfReader
            for name, items in PdfReader(io.BytesIO(pdf_bytes)).attachments.items():
                if name.endswith(".json"):
                    raw = items[0]
                    break
        except Exception:
            raw = None
    if raw is None:
        raise ValueError("No VEYRA data found in this PDF. Use the report PDF downloaded from the VEYRA device website.")
    env = json.loads(raw)
    data = env["data"]
    ok = hashlib.sha256(data.encode()).hexdigest() == env.get("sha256")
    payload = json.loads(data)
    if payload.get("kind") != "veyra_report":
        raise ValueError("This PDF is not a VEYRA report.")
    return payload, ok


def _dates(rows):
    return [time.strftime("%d %b %H:%M", time.localtime(r["t"])) if r.get("t") else "time unknown" for r in rows]


def findings_from_report(payload, checksum_ok=True):
    """Device report -> decision factors AROUND the stage (never the stage itself)."""
    last, ab = payload.get("last20", []), payload.get("abnormal20", [])
    allr = {(r.get("t"), r.get("hr"), r.get("spo2")): r for r in last + ab}.values()
    allr = sorted(allr, key=lambda r: r.get("t", 0))
    ck = sorted(payload.get("checkins", []), key=lambda c: -c.get("t", 0))
    sym = set(ck[0]["symptoms"]) if ck else set()
    items, comp, lungs, urgent = [], [], False, False

    def rows(flag):
        return [r for r in allr if flag in r.get("flags", [])]
    fev = rows("fever")
    if fev:
        items.append({"kind": "fever", "text": f"Fever (skin temp up >= {FEVER_RISE:.0f} C from own normal) in {len(fev)} reading(s)",
                      "dates": _dates(fev), "effect": "Possible infected cyst or blocked bile duct: check blood count, CRP, liver tests"})
        if len(fev) >= 2:
            comp.append("repeated fever (infection?)")
    al = rows("allergy")
    if al:
        items.append({"kind": "allergy", "text": f"Pulse up + oxygen down together in {len(al)} reading(s)",
                      "dates": _dates(al), "effect": "Possible leak or rupture with allergic reaction: urgent review"})
        comp.append("allergic-reaction pattern (leak or rupture?)")
        urgent = True
    o2 = rows("spo2_low") + rows("spo2_drop")
    if o2:
        items.append({"kind": "oxygen", "text": f"Low oxygen in {len(o2)} reading(s)", "dates": _dates(o2),
                      "effect": "Check the lungs (chest imaging): lung cyst?"})
        lungs = True
    if "jaundice" in sym:
        items.append({"kind": "symptom", "text": SYMPTOMS["jaundice"], "dates": _dates(ck[:1]),
                      "effect": "Possible bile duct involvement (cyst-biliary communication): check bilirubin, liver tests; PAIR is contraindicated if confirmed"})
        comp.append("yellow eyes or skin (bile duct?)")
    if "blood_cough" in sym:
        items.append({"kind": "symptom", "text": SYMPTOMS["blood_cough"], "dates": _dates(ck[:1]),
                      "effect": "Possible lung cyst rupture into the airway: urgent chest imaging"})
        comp.append("coughing up blood or fluid (lung rupture?)")
        lungs = urgent = True
    if "rash" in sym:
        items.append({"kind": "symptom", "text": SYMPTOMS["rash"], "dates": _dates(ck[:1]),
                      "effect": "Allergic sign: possible cyst leak"})
    if {"cough", "breathless"} & sym:
        lungs = True
        items.append({"kind": "symptom", "text": " / ".join(SYMPTOMS[k] for k in ("cough", "breathless") if k in sym),
                      "dates": _dates(ck[:1]), "effect": "Check the lungs too"})
    for k in ("ruq_pain", "lump"):
        if k in sym:
            items.append({"kind": "symptom", "text": SYMPTOMS[k], "dates": _dates(ck[:1]),
                          "effect": "Fits a liver cyst; does not change the stage"})
    alert = payload.get("alert", {})
    if alert.get("level") == "URGENT":
        urgent = True
    exposure = [RISKS[k] for k in payload.get("risks", []) if k in RISKS]
    # which value of EchinoAI's "Complication" field the doctor would confirm (rupture > biliary > infection)
    suggest = None
    if al or "blood_cough" in sym:
        suggest = "rupture"
    elif "jaundice" in sym:
        suggest = "biliary"
    elif len(fev) >= 2:
        suggest = "infection"
    ts = [r["t"] for r in allr if r.get("t")]
    return {
        "device": payload.get("device"), "wearer": payload.get("wearer"), "area": payload.get("area"),
        "generated": payload.get("generated"), "checksum_ok": checksum_ok,
        "period": {"from": min(ts) if ts else None, "to": max(ts) if ts else None, "n_last": len(last), "n_abnormal": len(ab)},
        "device_alert": alert, "baseline": payload.get("baseline"), "exposure": exposure, "items": items,
        "complication_suspected": bool(comp), "complication_reasons": comp, "suggested_complication": suggest,
        "check_lungs": lungs,
        "urgency": "URGENT" if urgent else ("SOON" if alert.get("level") == "SEE_DOCTOR" or comp else "ROUTINE"),
        "note": ("Device findings do not change the WHO stage (stages are defined on imaging). They flag possible "
                 "complications for the doctor to confirm, the urgency, and whether to image the lungs. "
                 "Skin temperature and finger SpO2 from a prototype wearable, not a medical device."),
    }


def apply_to_result(res, findings, confirmed=False):
    """Add the device factor to an EchinoAI analyse() result. Stage, set and probabilities are left untouched."""
    res = dict(res)
    res["device"] = findings
    tr = dict(res.get("management") or {})
    warnings = list(tr.get("warnings", []))
    notes = list(tr.get("notes", []))
    if findings["complication_suspected"] and confirmed:
        notes.insert(0, "Complication confirmed by the doctor after the VEYRA report (" + ", ".join(findings["complication_reasons"]) + ").")
    elif findings["complication_suspected"]:
        warnings.insert(0, "VEYRA report suggests a possible complication (" + ", ".join(findings["complication_reasons"])
                        + "). If you confirm it, the complicated-cyst pathway applies: surgery is usually preferred, "
                          "PAIR is contraindicated with biliary communication or rupture.")
    if findings["check_lungs"]:
        notes.append("VEYRA report: low oxygen or chest symptoms, image the lungs too.")
    if findings["urgency"] == "URGENT":
        warnings.insert(0, "URGENT per VEYRA report: review today.")
    tr["warnings"], tr["notes"] = warnings, notes
    res["management"] = tr
    return res
