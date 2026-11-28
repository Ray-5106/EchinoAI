"""EchinoAI - Streamlit app.   Run:  streamlit run app.py
Look: Nila-style glass cards + Studio Cafe colours (cream, deep green, mustard) + a big bold stage headline.
"""
import csv
import html
import json
import os
from datetime import datetime

import streamlit as st

from echostage.pipeline import EchoStage, MODEL_PATH, load_csv
from echostage.rules import STAGES, PHASE
from echostage import imaging
from echostage.learning import ScanMemory, RETRAIN_EVERY
from echostage.continual import ReportLearner, RETRAIN_EVERY as REPORT_RETRAIN_EVERY
from echostage import monitor as vmon
from echostage.synthetic import generate_new_hospital

st.set_page_config(page_title="EchinoAI - Hydatid Cyst Staging", page_icon="assets/favicon.png",
                   layout="wide", initial_sidebar_state="collapsed")
AUDIT = os.path.join("logs", "audit_log.csv")

GREEN, MUSTARD, CREAM, INK, MUTED, LINE = "#1E3A2B", "#E2B23E", "#F6EFE4", "#17211B", "#5E6B62", "#E4D8C3"
PHASE_COLOR = {"active": "#C2410C", "transitional": "#965B0D", "inactive": "#2F7D4F", "undetermined": "#6B6F68"}
STATUS_STYLE = {  # text colour, soft background, friendly label, icon (never colour alone)
    "CONFIDENT": ("#276A42", "#E1F0E5", "Confident", "✓"),
    "NEEDS EXPERT REVIEW": ("#8A5D00", "#FBEFD2", "Needs expert review", "⚠\ufe0e"),
    "INSUFFICIENT DATA": ("#B3392F", "#F8E0DC", "Insufficient data", "○"),
}
ENGINE_INFO = {"rules": ("WHO rule engine", "transparent checklist"),
               "ml": ("ML text model", "learned from reports"),
               "memory": ("Hopfield case memory", "similar past cases")}

LOGO = ('<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true" focusable="false">'
        f'<circle cx="17" cy="17" r="17" fill="{MUSTARD}"/>'
        f'<circle cx="17" cy="17" r="10.5" fill="none" stroke="{GREEN}" stroke-width="2.2"/>'
        f'<circle cx="14" cy="16" r="3.2" fill="{GREEN}"/><circle cx="20.5" cy="14.5" r="2.6" fill="{GREEN}" opacity=".8"/>'
        f'<circle cx="19" cy="21" r="2.3" fill="{GREEN}" opacity=".65"/></svg>')

CSS = f"""
<style>
.stApp {{
  background:
    radial-gradient(900px 520px at 4% -8%, #FFF3CF 0%, rgba(255,243,207,0) 60%),
    radial-gradient(800px 480px at 100% 0%, #E6EEE4 0%, rgba(230,238,228,0) 55%),
    {CREAM};
}}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stDecoration"] {{ display: none; }}
[data-testid="stMainBlockContainer"] {{ max-width: 1180px; padding-top: 1.4rem; padding-bottom: 4rem; }}

/* glass header */
.ea-nav {{ display:flex; align-items:center; justify-content:space-between; gap:1rem;
  background: rgba(255,252,245,.72); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  border:1px solid rgba(30,58,43,.10); border-radius:36px; padding:.5rem .55rem .5rem .8rem;
  box-shadow: 0 8px 30px rgba(30,58,43,.06); margin-bottom:1.6rem; }}
.ea-brand {{ display:flex; align-items:center; gap:.6rem; font-weight:700; font-size:1.12rem; color:{GREEN}; letter-spacing:-.01em; }}
.ea-steps {{ display:flex; gap:1.4rem; color:{MUTED}; font-size:.92rem; }}
.ea-steps b {{ color:{GREEN}; font-weight:600; margin-right:.3rem; }}
.ea-pill {{ background:{GREEN}; color:{CREAM}; border-radius:999px; padding:.5rem 1rem; font-size:.85rem; font-weight:500; white-space:nowrap; }}

/* hero */
.ea-eyebrow {{ display:inline-block; border:1px solid rgba(30,58,43,.18); border-radius:999px; padding:.3rem .85rem;
  font-size:.82rem; color:{GREEN}; background:rgba(255,255,255,.55); margin-bottom:1rem; }}
.ea-h1 {{ font-family:'Bricolage Grotesque', 'Onest', sans-serif; font-weight:800; color:{GREEN};
  font-size:clamp(2.1rem, 3.8vw, 3.3rem); line-height:1.0; letter-spacing:-.035em; margin:0 0 1rem 0; }}
.ea-h1 em {{ color:#8F6408; font-style:normal; }}
.ea-lead {{ color:{MUTED}; font-size:1.05rem; line-height:1.6; max-width:34rem; margin:0; }}

/* cards */
.st-key-ea_input, .st-key-ea_signoff, .ea-card {{
  background: rgba(255,255,255,.72); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  border:1px solid {LINE}; border-radius:28px; padding:1.4rem 1.5rem 1.3rem;
  box-shadow: 0 10px 40px rgba(30,58,43,.07); }}
.ea-card {{ height:100%; }}
.ea-card h4, .ea-k {{ font-family:'Onest', sans-serif; font-size:.78rem; text-transform:uppercase; letter-spacing:.08em;
  color:{MUTED}; font-weight:600; margin:0 0 .9rem 0; padding:0; }}
.ea-card ul {{ margin:0; padding-left:1.1rem; }} .ea-card li {{ margin:.25rem 0; line-height:1.5; }}
.ea-section {{ font-family:'Bricolage Grotesque', sans-serif; font-weight:800; color:{GREEN}; font-size:1.7rem;
  letter-spacing:-.02em; margin:2.2rem 0 .9rem 0; }}

/* buttons: mustard pills */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{
  background:{MUSTARD} !important; color:{INK} !important; border:none !important; font-weight:600;
  box-shadow: 0 6px 18px rgba(226,178,62,.35); min-height:3rem; }}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {{ background:#D6A42E !important; }}
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p {{ color:{INK} !important; font-weight:600; font-size:1rem; }}
[data-testid="stTextArea"] textarea {{ background:#FFFDF8; line-height:1.55; font-size:.98rem; }}

/* result hero */
.ea-result {{ position:relative; overflow:hidden; background:{GREEN}; color:{CREAM}; border-radius:32px;
  padding:1.9rem 2.1rem; display:grid; grid-template-columns:minmax(300px,1fr) 1.35fr; gap:2rem; margin-top:1.8rem;
  box-shadow: 0 18px 50px rgba(30,58,43,.25); }}
.ea-result .ea-k {{ color:rgba(246,239,228,.65); }}
.ea-stage {{ font-family:'Bricolage Grotesque', sans-serif; font-weight:800; font-size:clamp(4.2rem, 8.4vw, 7.4rem);
  line-height:.88; white-space:nowrap; letter-spacing:-.045em; color:{CREAM}; margin:.2rem 0 .9rem 0; }}
.ea-stage small {{ display:block; white-space:normal; font-family:'Onest', sans-serif; font-size:1rem; letter-spacing:0; font-weight:500;
  color:rgba(246,239,228,.75); margin-top:.6rem; }}
.ea-phase {{ display:inline-block; padding:.32rem .85rem; border-radius:999px; color:white; font-size:.78rem; font-weight:600; letter-spacing:.06em; }}
.ea-status {{ display:inline-flex; align-items:center; gap:.5rem; padding:.45rem 1rem; border-radius:999px; font-weight:600; font-size:.95rem; }}
.ea-status i {{ font-style:normal; font-weight:700; }}
.ea-reasons {{ margin:1rem 0 1.2rem 0; padding:0; list-style:none; }}
.ea-reasons li {{ padding:.35rem 0 .35rem 1.2rem; position:relative; line-height:1.5; color:rgba(246,239,228,.92); }}
.ea-reasons li:before {{ content:""; position:absolute; left:0; top:.85rem; width:.45rem; height:.45rem; border-radius:50%; background:{MUSTARD}; }}
.ea-chip {{ display:inline-block; padding:.28rem .75rem; margin:.15rem .3rem .15rem 0; border-radius:999px; font-size:.85rem; font-weight:600;
  background:rgba(246,239,228,.10); border:1px solid rgba(246,239,228,.22); color:{CREAM}; }}
.ea-chip.top {{ background:{MUSTARD}; border-color:{MUSTARD}; color:{INK}; }}
.ea-meta {{ display:flex; flex-wrap:wrap; gap:1.6rem; margin-top:1.2rem; color:rgba(246,239,228,.75); font-size:.9rem; }}
.ea-meta b {{ display:block; color:{CREAM}; font-size:1.05rem; font-weight:600; }}
.ea-rings {{ position:absolute; right:-70px; top:-70px; opacity:.10; pointer-events:none; }}

/* bars + rows */
.ea-bar {{ display:grid; grid-template-columns:3.2rem 1fr 2.6rem; align-items:center; gap:.6rem; margin:.42rem 0; font-size:.92rem; }}
.ea-bar .t {{ height:.6rem; background:#EFE5D3; border-radius:999px; overflow:hidden; }}
.ea-bar .f {{ height:100%; border-radius:999px; }}
.ea-bar .p {{ text-align:right; color:{MUTED}; font-variant-numeric:tabular-nums; }}
.ea-row {{ display:flex; justify-content:space-between; align-items:center; gap:.8rem; padding:.62rem 0; border-bottom:1px solid #EFE5D3; }}
.ea-row:last-child {{ border-bottom:none; }}
.ea-row small {{ display:block; color:{MUTED}; font-size:.8rem; }}
.ea-tag {{ padding:.25rem .7rem; border-radius:999px; font-weight:600; font-size:.85rem; white-space:nowrap; }}

/* evidence */
.ea-report {{ line-height:2; font-size:1.02rem; color:{INK}; }}
.ea-yes {{ background:#DCEFE2; border-bottom:2px solid #2F7D4F; padding:.05rem .2rem; border-radius:4px; }}
.ea-no {{ background:#EFE9DF; color:#6E685D; text-decoration:line-through; padding:.05rem .2rem; border-radius:4px; }}
.ea-legend {{ display:flex; gap:1.2rem; flex-wrap:wrap; margin-top:.9rem; color:{MUTED}; font-size:.85rem; }}
.ea-warn {{ background:#FBEFD2; border:1px solid #F0D99A; color:#6B4A00; border-radius:18px; padding:.75rem 1rem; margin:.6rem 0; }}
.ea-note {{ background:#E7EEE8; border:1px solid #CFDDD2; color:{GREEN}; border-radius:18px; padding:.75rem 1rem; margin:.6rem 0; }}
.ea-fine {{ color:{MUTED}; font-size:.82rem; margin-top:.8rem; }}

/* empty state */
.ea-feat {{ font-family:'Bricolage Grotesque', sans-serif; font-weight:800; color:{GREEN}; font-size:1.25rem; margin:.2rem 0 .4rem 0; letter-spacing:-.01em; }}
.ea-num {{ display:inline-flex; width:2rem; height:2rem; border-radius:50%; background:{MUSTARD}; color:{INK}; align-items:center; justify-content:center; font-weight:700; }}
.ea-stagechip {{ display:inline-flex; flex-direction:column; align-items:center; padding:.6rem .9rem; margin:.25rem; border-radius:18px;
  background:rgba(255,255,255,.7); border:1px solid {LINE}; min-width:5.2rem; }}
.ea-stagechip b {{ font-family:'Bricolage Grotesque', sans-serif; font-size:1.35rem; color:{GREEN}; }}
.ea-stagechip span {{ font-size:.72rem; font-weight:600; letter-spacing:.05em; text-transform:uppercase; }}
.ea-foot {{ text-align:center; color:{MUTED}; font-size:.85rem; margin-top:3rem; }}

/* scope banner */
.ea-banner {{ display:flex; gap:.7rem; align-items:flex-start; background:#E7EEE8; border:1px solid #C9D8CD; color:{GREEN};
  border-radius:20px; padding:.75rem 1.1rem; margin:-.6rem 0 1.6rem 0; font-size:.93rem; line-height:1.5; }}
.ea-banner span {{ font-weight:700; }}
.ea-hint {{ font-size:.85rem; color:rgba(246,239,228,.78); margin-top:.55rem; }}

/* not confident: outline card, so the stage reads as a suggestion */
.ea-result.soft {{ background:rgba(255,253,248,.85); color:{INK}; border:2px solid {GREEN}; box-shadow:0 10px 40px rgba(30,58,43,.08); }}
.ea-result.soft .ea-k {{ color:{MUTED}; }}
.ea-result.soft .ea-stage {{ color:{GREEN}; opacity:.75; }}
.ea-result.soft .ea-stage small, .ea-result.soft .ea-hint {{ color:{MUTED}; }}
.ea-result.soft .ea-reasons li {{ color:{INK}; }}
.ea-result.soft .ea-chip {{ background:#F3ECDF; border-color:#C9BBA2; color:{GREEN}; }}
.ea-result.soft .ea-chip.top {{ background:{MUSTARD}; border-color:{MUSTARD}; color:{INK}; }}
.ea-result.soft .ea-meta {{ color:{MUTED}; }} .ea-result.soft .ea-meta b {{ color:{INK}; }}
.ea-result.soft .ea-rings g {{ stroke:{GREEN}; }} .ea-result.soft .ea-rings circle[fill] {{ fill:{GREEN}; }}
.ea-caution {{ display:inline-block; margin-left:.4rem; font-size:.82rem; color:{MUTED}; }}

/* honest numbers */
.ea-stats {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:.9rem; }}
.ea-stat {{ background:rgba(255,255,255,.72); border:1px solid {LINE}; border-radius:22px; padding:1rem 1.1rem; }}
.ea-stat b {{ display:block; font-family:'Bricolage Grotesque', sans-serif; font-weight:800; font-size:2rem; color:{GREEN}; letter-spacing:-.02em; }}
.ea-stat span {{ color:{MUTED}; font-size:.88rem; line-height:1.4; }}

/* accessibility */
:focus-visible {{ outline:3px solid #8F6408 !important; outline-offset:2px !important; }}
textarea, input {{ font-size:1rem !important; }}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{ min-height:44px; }}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation-duration:.01ms !important; animation-iteration-count:1 !important;
    transition-duration:.01ms !important; scroll-behavior:auto !important; }}
  .ea-nav, .ea-card, .st-key-ea_input, .st-key-ea_signoff {{ backdrop-filter:none !important; -webkit-backdrop-filter:none !important; }}
}}

@media (max-width: 720px) {{
  .ea-steps {{ display:none; }}
  .ea-pill {{ font-size:.75rem; padding:.45rem .8rem; }}
  .ea-result {{ grid-template-columns:1fr; gap:1rem; padding:1.5rem 1.4rem; border-radius:26px; }}
  .st-key-ea_input, .st-key-ea_signoff, .ea-card {{ border-radius:22px; padding:1.1rem 1.1rem; }}
  .ea-stats {{ grid-template-columns:1fr 1fr; }}
  .ea-h1 {{ font-size:2rem; }}
  .ea-lead, .ea-eyebrow {{ display:none; }}
  .st-key-ea_quick [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:.45rem !important; }}
  .st-key-ea_quick [data-testid="stColumn"] {{ min-width:0 !important; width:auto !important; flex:1 1 0 !important; }}
  .st-key-ea_quick button {{ padding:.3rem .4rem !important; }}
  .st-key-ea_quick button p {{ font-size:.82rem !important; }}
}}
</style>
"""


@st.cache_resource
def get_model():
    if not os.path.exists(MODEL_PATH):
        from echostage.synthetic import generate
        es = EchoStage().train(generate(300, seed=42))
        es.save()
        return es
    return EchoStage.load()


@st.cache_resource
def get_memory():
    return ScanMemory()


@st.cache_resource
def get_learner():
    return ReportLearner(base=get_model())


@st.cache_resource
def get_bridge():
    b = vmon.MqttBridge()
    b.connect()
    return b


@st.cache_data
def eval_numbers():
    try:
        with open(os.path.join("logs", "eval_results.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def esc(x):
    return html.escape(str(x)).replace("\n", "<br>")


def md(s):
    st.markdown(s, unsafe_allow_html=True)


def highlight(text, signs):
    spans = []
    for name, s in signs.items():
        if isinstance(s, dict) and s.get("span") and s.get("source") == "text":
            spans.append((s["span"][0], s["span"][1], s["value"], s["label"]))
    spans.sort()
    out, last = [], 0
    for a, b, val, label in spans:
        if a < last:
            continue
        out.append(esc(text[last:a]))
        cls = "ea-yes" if val == "present" else "ea-no"
        out.append(f'<span class="{cls}" title="{html.escape(label)} ({val})">{esc(text[a:b])}</span>')
        last = b
    out.append(esc(text[last:]))
    return "".join(out)


def log_decision(row):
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


def card(title, body):
    md(f'<div class="ea-card"><h4>{esc(title)}</h4>{body}</div>')


LEARNER = get_learner()
es = LEARNER.active()          # active version + every confirmed report learned instantly into its memory
MEM = get_memory()
md(CSS)

# ---------------- glass header ----------------
md(f'<div class="ea-nav"><div class="ea-brand">{LOGO}<span>EchinoAI</span></div>'
   '<div class="ea-steps"><span><b>1</b>Report</span><span><b>2</b>Stage</span><span><b>3</b>Evidence</span><span><b>4</b>Doctor sign-off</span></div>'
   '<div class="ea-pill">DATANYX\'26 &middot; PS 1502</div></div>')
md('<div class="ea-banner" role="note"><span aria-hidden="true">&#9432;</span><div><span>Research prototype for clinical decision support.</span> '
   'Not a medical device and not a diagnosis. The treating clinician makes the final staging and treatment decision.</div></div>')
EV = eval_numbers()

# ---------------- hero + input ----------------
samples = {}
for _f in ("tests/hard_cases.csv", "tests/hard_cases_ct_mri.csv"):
    if os.path.exists(_f):
        for r in load_csv(_f):
            samples[f"{r['case_id']} · {r['note']}"] = r["report"]
QUICK = [("Clear case", "H04"), ("Vague report", "H09"), ("Ruptured cyst", "H13")]


def load_sample(case_id):
    for label in samples:
        if label.startswith(case_id + " "):
            st.session_state["sample_choice"] = label
            st.session_state["autorun"] = True

left, right = st.columns([1, 1.15], gap="large")
with left:
    md('<div class="ea-eyebrow">Hydatid cyst staging &middot; WHO-IWGE</div>'
       '<div class="ea-h1">Stage the cyst.<br>Show the evidence.<br><em>Let the doctor decide.</em></div>'
       '<p class="ea-lead">Choose ultrasound, CT or MRI, paste the report and add the scan image if you have it. EchinoAI finds the WHO signs, gives the stage, '
       'says how sure it is, and lists the guideline options for the doctor to accept or override.</p>')

with right:
    with st.container(key="ea_input"):
        quick = [(t, c) for t, c in QUICK if any(k.startswith(c + " ") for k in samples)]
        if quick:
            st.caption("One tap: try an example")
            qcols = st.container(key="ea_quick").columns(len(quick))
            for col, (t, c) in zip(qcols, quick):
                col.button(t, key=f"q_{c}", on_click=load_sample, args=(c,), width="stretch")
        scan = st.radio("Scan type", imaging.MODALITIES, horizontal=True, key="scan_type",
                        help="Each scan type uses its own image model. A CT model is never run on an ultrasound image.")
        choice = st.selectbox("Or pick any sample report", ["Type or paste your own"] + list(samples), key="sample_choice")
        default = samples.get(choice, "")
        upload = st.file_uploader(f"Upload the {scan} image", type=imaging.image_types(scan), key=f"img_{scan}",
                                  help="PNG, JPG, TIF or DICOM (.dcm). The image alone is enough to search the case "
                                       "memory; add the written report for the WHO stage and evidence.")
        ready, img_msg = imaging.model_status(scan)
        st.caption(("✓ " if ready else "ⓘ ") + img_msg)
        text = st.text_area(f"{scan} report", value=default, height=150, key=f"txt_{choice}",
                            placeholder=imaging.PLACEHOLDERS[scan])
        with st.expander("Add structured fields (optional)"):
            f1, f2 = st.columns(2)
            size = f1.number_input("Largest diameter (cm)", min_value=0.0, max_value=40.0, value=0.0, step=0.1,
                                   help="0 = read it from the report")
            location = f2.selectbox("Location", ["(from report)", "liver", "lung", "spleen", "kidney", "peritoneum"])
            comp = f1.selectbox("Complication", ["(from report)", "none", "rupture / infection / biliary communication"])
            sero = f2.selectbox("Echinococcus serology", ["(not done)", "positive", "negative"])
        go = st.button(f"Analyse {scan.lower()}", type="primary", width="stretch")

fields = {}
if size > 0:
    fields["size_cm"] = size
if location != "(from report)":
    fields["location"] = location
if comp != "(from report)":
    fields["is_complicated"] = comp != "none"
if sero != "(not done)":
    fields["serology"] = sero

run = go or st.session_state.pop("autorun", False)
if run and (text.strip() or upload is not None):
    st.session_state["scan"] = scan
    st.session_state["image"] = None
    dmod = imaging.dicom_modality(upload.getvalue(), upload.name) if upload is not None else None
    if dmod and dmod != scan:
        st.error(f"This DICOM file says it is **{dmod}**, but **{scan}** is selected. Choose {dmod} as the scan type "
                 "and upload it again: each scan type has its own model, so a mismatch would give a meaningless answer.")
        upload = None
    if upload is not None:
        try:
            img = imaging.load_image(upload.getvalue(), upload.name)
            with st.spinner(f"Checking the {scan} image..."):
                st.session_state["image"] = {"img": img, "name": upload.name, **imaging.analyze_image(img, scan),
                                             "memory": MEM.query(img, scan)}
        except Exception:
            st.error("Could not open that image. Try a PNG or JPG.")
    if text.strip():
        with st.spinner("Reading the report and matching WHO-IWGE signs..."):
            st.session_state["result"] = es.analyze(text, fields)
        st.session_state["text"] = text
    else:
        st.session_state["result"] = None
        if st.session_state["image"]:
            st.info("Image received. Paste the written report too: the WHO stage, evidence and options come from the report.")
elif go:
    st.warning("Paste a report, pick a sample or upload an image first.")

res = st.session_state.get("result")
scan_used = st.session_state.get("scan", scan)
img_res = st.session_state.get("image")


def image_section(res):
    if not img_res:
        return
    md(f'<div class="ea-section">{esc(img_res["modality"])} image</div>')
    i1, i2 = st.columns([1, 1.2], gap="medium")
    with i1:
        st.image(img_res["img"], caption=img_res["name"], width="stretch")
    with i2:
        if img_res["ok"]:
            bars = ""
            for s, p in img_res["probs"].items():
                fill = MUSTARD if s == img_res["stage"] else "#C9BFAE"
                bars += (f'<div class="ea-bar"><span>{esc(s)}</span><div class="t"><div class="f" '
                         f'style="width:{max(2, p * 100):.0f}%;background:{fill}"></div></div><span class="p">{p:.0%}</span></div>')
            if res:
                agree = img_res["stage"] == res["most_likely"] or img_res["stage"] in res["prediction_set"]
                bars += (f'<div class="ea-note">Image agrees with the report ({esc(img_res["stage"])}).</div>' if agree else
                         f'<div class="ea-warn"><b>Image and report disagree.</b> Image suggests {esc(img_res["stage"])}, '
                         f'report suggests {esc(res["most_likely"])}. Expert review.</div>')
            bars += ('<div class="ea-fine">Image model trained on a public CT set with an assumed Gharbi → WHO mapping. '
                     'The report-based stage above is the main result.</div>')
            card(f"{img_res['modality']} image model", bars)
        else:
            card(f"{img_res['modality']} image model", f'<div class="ea-note">{esc(img_res["message"])}</div>')


def teach_memory(stage, clinician, decision):
    """Store a clinician-confirmed scan in the ever-learning memory and refresh the panel."""
    r = MEM.add(img_res["img"], img_res["modality"], stage, clinician, decision)
    (st.success if r["added"] else st.warning)(r["message"])
    if "retrain" in r:
        (st.success if r["retrain"]["accepted"] else st.info)("Retraining: " + r["retrain"]["message"])
    img_res["memory"] = MEM.query(img_res["img"], img_res["modality"])


def memory_section():
    q = img_res.get("memory") if img_res else None
    if not q:
        return
    mod = img_res["modality"]
    md(f'<div class="ea-section">Case memory · confirmed {esc(mod)} scans</div>')
    if q["n"] == 0:
        md(f'<div class="ea-note">No confirmed {esc(mod)} scans in memory yet. When a doctor confirms this case, the scan is '
           'stored with every patient detail removed, and the next similar scan will find it as a reference.</div>')
        return
    head = f"{q['n']} confirmed scans in memory"
    if q["novel"]:
        head += " · this scan is unlike anything in memory: refer to an expert"
    elif q["novel"] is None:
        head += f" · novelty check starts at 8 scans"
    if q["already_stored"]:
        head += " · this exact scan is already in memory"
    st.caption(head + f" · {q['embedder']} image features")
    cols = st.columns(max(3, len(q["top_k"])) + 1, gap="small")
    for col, t in zip(cols, q["top_k"]):
        with col:
            if os.path.exists(t["thumb"]):
                st.image(t["thumb"], width="stretch")
            col.markdown(f"**{t['stage']}** · similarity {t['similarity']:.2f}  \ncase `{t['case_id']}`")
    with cols[-1]:
        vote = "".join(f'<div class="ea-bar"><span>{esc(s)}</span><div class="t"><div class="f" style="width:{max(2, p * 100):.0f}%;'
                       f'background:{MUSTARD if i == 0 else "#C9BFAE"}"></div></div><span class="p">{p:.0%}</span></div>'
                       for i, (s, p) in enumerate(q["vote"].items()))
        body = '<div class="ea-k" style="margin-bottom:.3rem">Memory vote</div>' + vote
        pr = q["prediction"]
        if pr:
            top = max(pr["probs"], key=pr["probs"].get)
            body += (f'<div class="ea-note">Self-trained model v{pr["version"]} says <b>{esc(top)}</b> '
                     f'({pr["probs"][top]:.0%}). Learned from {pr["n_cases"]} confirmed scans, {pr["cv_acc"]:.0%} cross-validated.</div>')
        else:
            body += f'<div class="ea-fine">The self-training model starts after enough confirmed scans (retrains every {RETRAIN_EVERY}).</div>'
        md(f'<div class="ea-card">{body}</div>')


if img_res and not res:
    image_section(None)
    memory_section()
    with st.form("teach_image_only", border=False):
        st.markdown("**Doctor: confirm the stage for this scan** to teach the case memory")
        b1, b2 = st.columns(2)
        stage_io = b1.selectbox("Confirmed stage", STAGES)
        who_io = b2.text_input("Clinician name / ID")
        if st.form_submit_button("Confirm and add to memory", type="primary"):
            teach_memory(stage_io, who_io, "Confirmed (image only)")

# ---------------- empty state ----------------
if not res:
    if EV:
        syn, hard = EV["synthetic_test"], EV["hard_cases"]
        md('<div class="ea-section">Tested honestly</div>'
           '<div class="ea-stats">'
           f'<div class="ea-stat"><b>{syn["accuracy_on_confident"]:.1%}</b><span>accurate when it says Confident ({syn["n"]} test reports)</span></div>'
           f'<div class="ea-stat"><b>{syn["conformal_coverage"]:.1%}</b><span>of the time the true stage was inside the 90% set</span></div>'
           f'<div class="ea-stat"><b>{syn["confident_rate"]:.0%}</b><span>of reports called Confident, the rest go to expert review</span></div>'
           f'<div class="ea-stat"><b>{hard["n"]}</b><span>hand-written hard cases, {hard["accuracy_on_confident"]:.0%} right when Confident</span></div>'
           '</div><div class="ea-fine">Test reports are synthetic, generated from the WHO-IWGE criteria. Not yet validated on real patients.</div>')
    md('<div class="ea-section">How it works</div>')
    feats = [("Evidence, not a black box", "Every WHO sign it finds is highlighted in the report, including negations like \"no daughter cysts\"."),
             ("Says when it isn't sure", "Three engines vote. If they disagree or the report is vague, it asks for expert review instead of guessing."),
             ("The doctor stays in charge", "Guideline options come with warnings. The doctor accepts or overrides, and every decision is logged.")]
    cols = st.columns(3)
    for i, (col, (t, d)) in enumerate(zip(cols, feats), 1):
        with col:
            md(f'<div class="ea-card"><span class="ea-num">{i}</span><div class="ea-feat">{t}</div>'
               f'<div style="color:{MUTED};line-height:1.55">{d}</div></div>')
    md('<div class="ea-section">The seven WHO-IWGE stages</div>')
    chips = "".join(f'<div class="ea-stagechip"><b>{s}</b><span style="color:{PHASE_COLOR.get(PHASE.get(s, "undetermined"), MUTED)}">'
                    f'{PHASE.get(s, "undetermined")}</span></div>' for s in STAGES)
    md(f'<div>{chips}</div>')

# ---------------- Stage 2: VEYRA monitoring ----------------
LEVEL_STYLE = {"GREEN": ("#276A42", "#E1F0E5", "✓ Normal"), "AMBER": ("#8A5D00", "#FBEFD2", "⚠\ufe0e Watch closely"),
               "RED": ("#B3392F", "#F8E0DC", "! Alert: call the doctor")}


def stage2_section(res):
    prof = vmon.monitoring_profile(res)
    md('<div class="ea-section">Stage 2 &middot; VEYRA continuous monitoring</div>')
    risk_col = {"HIGH": "#B3392F", "MEDIUM": "#8A5D00", "LOW": "#276A42"}[prof["risk"]]
    watch = "".join(f'<span style="display:inline-block;margin:0 .35rem .35rem 0;padding:.28rem .7rem;border-radius:999px;'
                    f'border:1px solid {LINE};background:#fff;color:{INK};font-size:.88rem">{esc(vmon.SENSORS[k])}</span>'
                    for k in prof["priority"]) or \
        f'<span style="color:{MUTED}">No wearable needed</span>'
    body = (f'<div class="ea-row"><div>Monitoring need<small>{esc(prof["profile"].replace("_", " "))}'
            + (f' &middot; {prof["hours"]} h' if prof["hours"] else "") + '</small></div>'
            f'<span class="ea-tag" style="background:#fff;color:{risk_col};border:1px solid {risk_col}">{prof["risk"]}</span></div>'
            + "".join(f'<div class="ea-note">{esc(w)}</div>' for w in prof["why"])
            + f'<div class="ea-k" style="margin:.6rem 0 .3rem">VEYRA watches</div>{watch}'
            f'<div class="ea-fine">Next scan: {esc(prof["next_scan"])}. {esc(prof["disclaimer"])}</div>')
    c1, c2 = st.columns([1.4, 1], gap="medium")
    with c1:
        card("EchinoAI decides who to watch and what for", body)
    with c2:
        md('<div class="ea-card"><div class="ea-k" style="margin-bottom:.4rem">How it links</div>'
           '<div style="line-height:1.6">EchinoAI sends this profile to our Round 1 <b>VEYRA</b> wearable (ESP32-S3, '
           'pulse-oximeter, skin temperature, fall sensor, 4G). VEYRA learns this patient\'s own normal, watches the vitals '
           'above, and sends readings and alerts back here. On a red alert it also texts the doctor over 4G.</div></div>')
        if prof["risk"] != "LOW":
            label = "Restart with a new patient code" if st.session_state.get("mon") else "Start VEYRA monitoring for this patient"
            if st.button(label, type="primary", width="stretch", key="mon_start"):
                st.session_state["mon"] = {"patient": vmon.new_patient_code(), "profile": prof, "sent": False}
    monitoring_panel()


def _render_monitor(m, rows):
    import pandas as pd
    if not rows:
        st.info("Waiting for readings from the wearable...")
        return
    last = rows[-1]
    col, bg, label = LEVEL_STYLE[m.level]
    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(f'<span class="ea-status" role="status" style="background:{bg};color:{col}">{label}</span>', unsafe_allow_html=True)
    k2.metric("Pulse", f'{last.get("hr", 0):.0f} bpm',
              None if last.get("hr_base") is None else f'{last["hr"] - last["hr_base"]:+.0f} vs normal', delta_color="inverse")
    k3.metric("SpO2", f'{last.get("spo2", 0):.0f} %',
              None if last.get("spo2_base") is None else f'{last["spo2"] - last["spo2_base"]:+.1f} vs normal')
    k4.metric("Partial NEWS2", last.get("news2_partial", 0), help="NEWS2 sub-scores for SpO2, pulse and temperature only "
              "(3 of its 6 parameters). Not a full NEWS2.")
    import altair as alt
    df = pd.DataFrame(rows)
    df["min"] = range(len(df))
    df["min"] = df["min"] * float(st.session_state.get("mon", {}).get("profile", {}).get("sample_s", 5)) / 60.0
    cols = st.columns(3)
    for col, (k, title, color, base) in zip(cols, [("hr", "Pulse (bpm)", "#C2410C", "hr_base"),
                                                     ("spo2", "SpO2 (%)", "#1E3A2B", "spo2_base"),
                                                     ("skin_temp", "Skin temperature (°C)", "#965B0D", None)]):
        if k not in df or df[k].isna().all():
            continue
        line = alt.Chart(df).mark_line(color=color, strokeWidth=2).encode(
            x=alt.X("min:Q", title="minutes"), y=alt.Y(f"{k}:Q", title=None, scale=alt.Scale(zero=False)),
            tooltip=["t", k])
        layers = [line]
        if base and base in df and df[base].notna().any():
            layers.append(alt.Chart(df).mark_line(color="#9AA39C", strokeDash=[4, 4]).encode(x="min:Q", y=f"{base}:Q"))
        col.caption(title + (" · dashed = this patient's learned normal" if base else ""))
        col.altair_chart(alt.layer(*layers).properties(height=170), width="stretch")
    if m.alerts:
        st.markdown("**Alerts**")
        for a in m.alerts[::-1][:6]:
            c, b, _ = LEVEL_STYLE[a["level"]]
            md(f'<div class="ea-warn" style="border-color:{c};background:{b}"><b>{esc(a["t"])} &middot; {a["level"]}</b> '
               f'{esc("; ".join(a["why"]))}</div>')
    st.caption("Baseline = this patient's own normal, learned from their first readings and only from normal readings. "
               "Hobby sensors, prototype thresholds, not a medical device.")


def monitoring_panel():
    mon = st.session_state.get("mon")
    if not mon:
        return
    prof, pid = mon["profile"], mon["patient"]
    md(f'<div class="ea-note" style="margin-top:.8rem">Monitoring patient <b style="font-size:1.15rem;letter-spacing:.06em">{pid}</b> '
       f'&middot; profile <b>{esc(prof["profile"].replace("_", " "))}</b> &middot; the wearable shows this code, never a name.</div>')
    src = st.radio("Data source", ["Demo playback", "Live from the VEYRA wearable"], horizontal=True, key="mon_src")
    if src == "Demo playback":
        sc = st.selectbox("Scenario", list(vmon.SCENARIOS), key="mon_sc")
        m = vmon.Monitor(prof)
        rows = [m.ingest(x) for x in vmon.simulate(vmon.SCENARIOS[sc])]
        _render_monitor(m, rows)
        st.caption("Demo playback: simulated readings, labelled as such. Switch to Live when the wearable is on.")
        return
    bridge = get_bridge()
    if bridge.client is None:
        st.warning(f"Can't reach the MQTT broker ({vmon.BROKER}): {bridge.error}. Use Demo playback, or run the "
                   "Raspberry Pi clinic box broker and set ECHINOAI_MQTT_HOST.")
        return
    if not mon["sent"]:
        bridge.watch(pid)
        mon["sent"] = bridge.send_profile(pid, prof)
        mon["monitor"], mon["rows"] = vmon.Monitor(prof), []
    st.caption(f"Profile sent to `echinoai/v1/{pid}/profile` on {vmon.BROKER}. Set PATIENT = \"{pid}\" on the wearable.")
    live_monitor()


@st.fragment(run_every=3)
def live_monitor():
    mon = st.session_state.get("mon")
    if not mon or "monitor" not in mon:
        return
    for msg in get_bridge().drain(mon["patient"]):
        if msg.get("_topic", "").endswith("/vitals"):
            msg.setdefault("t", datetime.now().strftime("%H:%M:%S"))
            mon["rows"].append(mon["monitor"].ingest(msg))
    _render_monitor(mon["monitor"], mon["rows"][-360:])


# ---------------- result ----------------
if res:
    text = st.session_state["text"]
    s_col, s_bg, s_label, s_icon = STATUS_STYLE[res["status"]]
    soft = res["status"] != "CONFIDENT"
    top = res["most_likely"]
    top_p = res["probabilities"][top]
    if res["stage"]:
        big, sub = res["stage"], ""
    elif top_p >= 0.4:
        big, sub = "?", f"Leaning {top} ({top_p:.0%}), not enough to stage"
    else:
        big, sub = "?", "Cannot stage from this report"
    ph = res["phase"] if res["stage"] else "undetermined"
    reasons = res["reasons"] or ["All 3 engines agree, only one stage is left in the prediction set, "
                                 "and the case looks like the reference cases in memory."]
    if len(res["prediction_set"]) == len(STAGES):
        pset = '<span class="ea-chip">All 7 stages still possible</span>'
    else:
        pset = "".join(f'<span class="ea-chip{" top" if s == top else ""}">{esc(s)}</span>' for s in res["prediction_set"])
    size_txt = f'{res["size_cm"]} cm' if res["size_cm"] else "not found"
    rings = ('<svg class="ea-rings" width="320" height="320" viewBox="0 0 320 320" aria-hidden="true" focusable="false"><g fill="none" stroke="#F6EFE4" stroke-width="2">'
             '<circle cx="160" cy="160" r="150"/><circle cx="160" cy="160" r="110"/><circle cx="160" cy="160" r="70"/></g>'
             '<circle cx="130" cy="150" r="26" fill="#F6EFE4"/><circle cx="190" cy="135" r="18" fill="#F6EFE4"/></svg>')
    cov = f'In testing, the true stage was inside this set {EV["synthetic_test"]["conformal_coverage"]:.0%} of the time.' if EV else ""
    md(f'<div class="ea-result{" soft" if soft else ""}">{rings}'
       f'<div><div class="ea-k">WHO-IWGE stage</div><div class="ea-stage">{esc(big)}'
       + (f'<small>{esc(sub)}</small>' if sub else "") +
       f'</div><span class="ea-phase" style="background:{PHASE_COLOR[ph]}">{ph.upper()}</span></div>'
       f'<div><span class="ea-status" role="status" style="background:{s_bg};color:{s_col}"><i aria-hidden="true">{s_icon}</i>{s_label}</span>'
       + ('<span class="ea-caution">Treat this stage as a suggestion only</span>' if soft else "") +
       f'<ul class="ea-reasons">{"".join(f"<li>{esc(r)}</li>" for r in reasons)}</ul>'
       f'<div class="ea-k" style="margin-bottom:.4rem">Prediction set &middot; 90% coverage</div>{pset}<div class="ea-hint">{cov}</div>'
       f'<div class="ea-meta"><div>Scan<b>{esc(scan_used)}</b></div><div>Size<b>{esc(size_txt)}</b></div><div>Location<b>{esc(res["location"] or "not found")}</b></div>'
       f'<div>Most likely<b>{esc(top)} &middot; {top_p:.0%}</b></div></div></div></div>')

    _ls = LEARNER.summary()
    st.caption(f"Report model v{_ls['active']} · learned from {_ls['n_learned']} doctor-confirmed reports "
               f"(see Continuous learning below)")
    md(f'<div class="ea-note" style="margin-top:1rem"><b>{esc(scan_used)}.</b> {esc(imaging.MODALITY_NOTES[scan_used])}</div>')
    image_section(res)
    memory_section()

    md('<div class="ea-section">Why this stage</div>')
    c1, c2, c3 = st.columns([1.05, 1.1, 1.2], gap="medium")
    with c1:
        bars = ""
        for s in STAGES:
            p = res["probabilities"][s]
            fill = MUSTARD if s == top else (GREEN if s in res["prediction_set"] else "#C9BFAE")
            weight = "700" if s in res["prediction_set"] else "500"
            bars += (f'<div class="ea-bar"><span style="font-weight:{weight}">{s}</span>'
                     f'<div class="t"><div class="f" style="width:{max(2, p * 100):.0f}%;background:{fill}"></div></div>'
                     f'<span class="p">{p:.0%}</span></div>')
        card("Stage probabilities", bars)
    with c2:
        rows = ""
        e = res["engines"]
        for k in ("rules", "ml", "memory"):
            name, what = ENGINE_INFO[k]
            v = e[k]
            agree = v == top
            tag_bg, tag_col = ("#E1F0E5", "#2F7D4F") if agree else (("#FBEFD2", "#8A5D00") if v else ("#EFE9DF", MUTED))
            extra = f' &middot; {res["rule"]["confidence"]} confidence' if k == "rules" else ""
            rows += (f'<div class="ea-row"><div>{name}<small>{what}{extra}</small></div>'
                     f'<span class="ea-tag" style="background:{tag_bg};color:{tag_col}">{esc(v or "cannot stage")}</span></div>')
        card("Three independent opinions", rows)
    with c3:
        fired = res["rule"]["fired_rules"]
        body = "<ul>" + "".join(f"<li>{esc(r)}</li>" for r in fired) + "</ul>" if fired else \
            f'<div style="color:{MUTED}">No WHO rule could fire on this report.</div>'
        card("WHO rules that fired", body)

    md('<div class="ea-section">Evidence in the report</div>')
    sign_rows = ""
    n_unknown = 0
    for name, s in res["signs"].items():
        if not isinstance(s, dict):
            continue
        if s["value"] not in ("present", "absent"):
            n_unknown += 1
            continue
        yes = s["value"] == "present"
        tag = ("Found", "#E1F0E5", "#2F7D4F") if yes else ("Absent", "#EFE9DF", "#6B6F68")
        hedge = " &middot; hedged" if s.get("hedged") else ""
        sign_rows += (f'<div class="ea-row"><div>{esc(s["label"])}<small>&ldquo;{esc(s["evidence"] or "")}&rdquo;{hedge}</small></div>'
                      f'<span class="ea-tag" style="background:{tag[1]};color:{tag[2]}">{tag[0]}</span></div>')
    ev1, ev2 = st.columns([1.25, 1], gap="medium")
    with ev1:
        card("Report with highlights",
             f'<div class="ea-report">{highlight(text, res["signs"])}</div>'
             '<div class="ea-legend"><span><span class="ea-yes">green</span> WHO sign found</span>'
             '<span><span class="ea-no">struck out</span> sign said to be absent</span><span>Hover a highlight for the sign name</span></div>')
    with ev2:
        card("WHO signs", (sign_rows or f'<div style="color:{MUTED}">No WHO signs mentioned.</div>')
             + f'<div class="ea-fine">{n_unknown} other WHO signs are not mentioned in this report.</div>')

    m1, m2 = st.columns(2, gap="medium")
    with m1:
        if res["missing"]:
            body = "<ul>" + "".join(f'<li>Not documented: <b>{esc(m["label"])}</b>. Check on repeat {esc(scan_used.lower())}.</li>'
                                    for m in res["missing"]) + "</ul>"
        else:
            body = f'<div style="color:{MUTED}">No key sign is missing.</div>'
        card("What would resolve the uncertainty", body)
    with m2:
        mem = res["memory"]
        head = (f'<div class="ea-fine" style="margin:0 0 .4rem 0">Best similarity {mem["best_similarity"]:.2f} &middot; '
                f'energy {mem["energy"]:.3f}' + (' &middot; <b style="color:#B3392F">novel case</b>' if mem["novel"] else "") + "</div>")
        rows = "".join(f'<div class="ea-row"><div><small>&ldquo;{esc(c["snippet"])}&hellip;&rdquo;</small></div>'
                       f'<span class="ea-tag" style="background:#E7EEE8;color:{GREEN}">{esc(c["stage"])} &middot; {c["similarity"]:.2f}</span></div>'
                       for c in mem["top_k"])
        card("Similar reference cases (Hopfield memory)", head + rows)

    md('<div class="ea-section">Guideline management options</div>')
    mg = res["management"]
    body = "<ul>" + "".join(f"<li>{esc(o)}</li>" for o in mg["options"]) + "</ul>"
    body += "".join(f'<div class="ea-warn"><b>Warning.</b> {esc(w)}</div>' for w in mg["warnings"])
    body += "".join(f'<div class="ea-note">{esc(n)}</div>' for n in mg["notes"])
    body += f'<div class="ea-fine">{esc(mg["disclaimer"])}</div>'
    card("For the clinician to review", body)
    stage2_section(res)

    md('<div class="ea-section">Clinician sign-off</div>')
    with st.container(key="ea_signoff"):
        with st.form("signoff", border=False):
            a1, a2, a3 = st.columns(3)
            decision = a1.radio("Decision", ["Accept", "Override"], horizontal=True)
            final = a2.selectbox("Final stage", STAGES, index=STAGES.index(top))
            who = a3.text_input("Clinician name / ID")
            reason = st.text_input("Reason (required for override)")
            teach = st.checkbox(f"Teach the case memory with this {scan_used} scan (only the de-identified image and the "
                                "confirmed stage are kept; crop out any name printed on the image first)",
                                value=True, disabled=not img_res)
            learn = st.checkbox("Teach EchinoAI with this report: the confirmed stage and the de-identified report text "
                                "update the report model (instantly in its case memory; retrained behind a safety gate "
                                f"every {REPORT_RETRAIN_EVERY} reports)", value=True)
            if st.form_submit_button("Save to audit log", type="primary"):
                if decision == "Override" and not reason.strip():
                    st.error("Please give a reason for the override.")
                else:
                    log_decision({"time": datetime.now().isoformat(timespec="seconds"), "clinician": who,
                                  "scan_type": scan_used, "report": text[:300], "system_stage": res["stage"] or "", "system_status": res["status"],
                                  "prediction_set": "|".join(res["prediction_set"]), "decision": decision,
                                  "final_stage": final, "reason": reason})
                    st.success("Saved to the audit log.")
                    if learn:
                        lr = LEARNER.add(text, res.get("size_cm"), final, who, decision, system=res)
                        (st.success if lr["added"] and "QUARANTINED" not in lr["message"] else st.warning)(lr["message"])
                        if "retrain" in lr:
                            (st.success if lr["retrain"]["accepted"] else st.info)("Retraining: " + lr["retrain"]["message"])
                    if teach and img_res:
                        teach_memory(final, who, decision)
        if os.path.exists(AUDIT):
            with st.expander("Audit log"):
                st.dataframe(load_csv(AUDIT), width="stretch", hide_index=True)

md('<div class="ea-section">About EchinoAI</div>')
t1, tl, t2, tv, t3, t4, t5, t6 = st.tabs(["How it works", "Continuous learning", "Ever-learning scans", "Stage 2 · VEYRA",
                                          "Data and testing", "Limitations", "Privacy", "Team and sources"])
with tl:
    S = LEARNER.summary()
    st.markdown(
        "**EchinoAI gets better with every case a doctor signs off, without ever trusting itself.**\n"
        "- **Instant:** a confirmed report joins the Hopfield case memory at once; the next similar report finds it.\n"
        f"- **Every {REPORT_RETRAIN_EVERY} confirmed reports:** a new candidate model is trained, with fresh calibration, a fresh 90% "
        "conformal threshold and **learned trust weights** for the three engines.\n"
        "- **Safety gate:** it goes live only if it is not worse than the base model on a fixed test set it never trains on "
        "(hard cases still right when Confident, 90% coverage kept) and beats the old model on kept-aside confirmed cases. "
        "Every version is kept for rollback.\n"
        "- **Poisoning guard:** an override that contradicts strong WHO evidence waits for a second clinician.\n"
        "- **Honest curve:** every point is the model's answer *before* it saw the doctor's stage.")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Live report model", f"v{S['active']}")
    m2.metric("Confirmed reports learned", S["n_learned"])
    m3.metric("Waiting for 2nd clinician", S["n_quarantined"])
    m4.metric("Next retrain in", f"{S['next_retrain_in']} reports")
    w = S["weights"]
    st.caption(f"Trust weights now: rules {w['rules']:.1f} · ML {w['ml']:.1f} · memory {w['memory']:.1f}")
    if S["drift"]["alert"]:
        st.warning(f"Drift: doctors overrode {S['drift']['override_rate']:.0%} of the last {S['drift']['n']} cases. "
                   "Reports here may differ from what EchinoAI learned; review before trusting it.")
    curve = LEARNER.curve()
    note = "Live: from the cases confirmed on this server."
    if len(curve) < 5:
        try:
            with open(os.path.join("logs", "learning_curve.json"), encoding="utf-8") as f:
                saved = json.load(f)
            curve = saved["curve"]
            note = (f"Saved run: a simulated new hospital sent {saved['n']} CT-style reports. First 20: "
                    f"{saved['first20']['accuracy']:.0%} right; last 20: {saved['last20']['accuracy']:.0%} right. Synthetic reports.")
        except (OSError, ValueError, KeyError):
            curve = []
    if curve:
        import pandas as pd
        cdf = pd.DataFrame(curve).set_index("case")
        cdf["accuracy"] *= 100
        cdf["confident_rate"] *= 100
        st.caption("Rolling accuracy over the last 20 cases (%), each scored before the case was learned")
        st.line_chart(cdf[["accuracy", "confident_rate"]], height=230, color=["#1E3A2B", "#E2B23E"])
        st.caption(note)
    vt = [{"version": f"v{v['version']}", "time": v.get("time") or "-", "confirmed": v.get("n_confirmed", 0),
           "live?": "yes" if v["version"] == S["active"] else ("accepted" if v["accepted"] else "rejected"),
           "failed checks": "; ".join(k for k, ok in v.get("checks", {}).items() if not ok) or "-",
           "hard cases correct when Confident": f"{v['gate_candidate']['hard']['acc_conf']:.0%}" if "gate_candidate" in v else "-",
           "synthetic correct when Confident": f"{v['gate_candidate']['synthetic']['acc_conf']:.1%}" if "gate_candidate" in v else "-"}
          for v in S["versions"]][::-1]
    st.dataframe(vt, width="stretch", hide_index=True)
    b1, b2, b3 = st.columns(3)
    if b1.button("Demo: a new hospital sends 60 CT reports", help="A simulated doctor confirms each one. Takes about 30 s."):
        bar = st.progress(0.0, "Teaching EchinoAI with confirmed CT reports...")
        for i, r in enumerate(generate_new_hospital(60, seed=int(datetime.now().timestamp()) % 10000)):
            mdl = LEARNER.active()
            o = mdl.analyze(r["report"], {"size_cm": r["size_cm"]})
            dec = "Accept" if o["most_likely"] == r["stage"] else "Override"
            out = LEARNER.add(r["report"], r["size_cm"], r["stage"], "SIM-DOCTOR-1", dec, system=o)
            if "QUARANTINED" in out.get("message", ""):
                LEARNER.add(r["report"], r["size_cm"], r["stage"], "SIM-DOCTOR-2", dec)
            bar.progress((i + 1) / 60, f"Case {i + 1}/60 · model v{LEARNER.history()['active']}")
        st.rerun()
    if b2.button("Roll back report model"):
        st.info(LEARNER.rollback())
    if b3.checkbox("Allow reset") and b3.button("Reset report learning"):
        LEARNER.reset()
        st.rerun()
with tv:
    st.markdown(
        "**Two stages. EchinoAI decides who to watch and what to watch for; VEYRA watches.**\n\n"
        "VEYRA is our Round 1 wearable: ESP32-S3, MAX30102 pulse-oximeter, MLX90614 skin temperature, MPU6050 fall "
        "sensor, GSR, A7670C 4G modem, OLED and an SOS button.\n"
        "- **Who:** after staging, EchinoAI flags patients at risk: ruptured or infected cysts, active lung cysts, patients "
        "about to have PAIR / catheterisation / surgery (cyst fluid can cause an allergic reaction), and patients on "
        "albendazole at home.\n"
        "- **What:** it sends VEYRA a profile: which vitals come first, for how long, and the alarm limits.\n"
        "- **How:** VEYRA learns this patient's own normal from their first readings, raises an alarm only when sensors "
        "agree (pulse up *and* oxygen down for an allergic reaction), shows a partial NEWS2 score, and texts the doctor "
        "over 4G on a red alert.\n"
        "- **Link:** MQTT, to a public broker for the online demo or to a Mosquitto broker on the Raspberry Pi clinic box "
        "for fully offline use. The patient is a random code, never a name.\n\n"
        "Hobby sensors, prototype thresholds: not a medical device.")
    st.dataframe([{"EchinoAI finds": a, "Profile": b, "VEYRA watches first": c, "For": d} for a, b, c, d in [
        ("Rupture / infection / biliary link", "rupture watch (HIGH)", "SpO2, pulse, temperature", "72 h"),
        ("Active lung cyst", "lung cyst (HIGH)", "SpO2", "72 h"),
        ("Active cyst, procedure likely", "post-procedure (HIGH)", "SpO2 + pulse, sweating", "48 h"),
        ("Small active cyst, albendazole", "home (MEDIUM)", "daily temperature", "4 weeks"),
        ("CE4 / CE5 / CL", "follow-up only (LOW)", "no wearable, scan reminder", "-")]], width="stretch", hide_index=True)
with t1:
    st.markdown(
        "1. **Find the signs.** A sign extractor reads the report and marks each WHO-IWGE sign with the exact words, "
        "including negations (\"no daughter cysts\") and hedges (\"possibly\").\n"
        "2. **Three independent opinions.** A WHO rule engine (a transparent checklist), an ML text model "
        "(TF-IDF words and WHO signs, logistic regression, temperature-scaled) and a Hopfield case memory "
        "(finds similar reference cases and flags unusual ones).\n"
        "3. **Say how sure it is.** The opinions are combined into a 90% conformal prediction set. The status is "
        "**Confident** only when the engines agree, one stage is left in the set and the case looks familiar. "
        "Otherwise it asks for expert review, or says the report doesn't have enough information.\n"
        "4. **Doctor decides.** Guideline management options come with warnings. The clinician accepts or overrides "
        "with a reason, and the decision goes to an audit log.")
with t2:
    st.markdown(
        "EchinoAI keeps learning from the doctors who use it, safely:\n"
        "- **Learns only from confirmed cases.** A scan is added only when a named clinician confirms or overrides the stage. "
        "It never learns from its own guesses, because that would reinforce its own mistakes.\n"
        "- **Keeps only the scan.** The image is rebuilt from its raw pixels: file name, EXIF/DICOM tags, report text, "
        "patient name, ID and age are all dropped, and a random case ID is used.\n"
        "- **Hopfield memory learns instantly.** A confirmed scan becomes a reference case straight away, so the next "
        "similar scan finds it.\n"
        f"- **The model retrains itself every {RETRAIN_EVERY} confirmed scans,** per scan type. A new version goes live only if it "
        "is not worse than the current one, and every version is kept for rollback.")
    st.dataframe(MEM.stats(), width="stretch", hide_index=True)
    rb = st.columns(3)
    for col, mod in zip(rb, imaging.MODALITIES):
        if col.button(f"Roll back {mod} model", key=f"rb_{mod}"):
            col.info(MEM.rollback(mod))
    with st.expander("Learning log"):
        ev = [dict(scan=m, **{k: v for k, v in e.items() if k in ("date", "event", "case", "stage", "decision", "version", "cv_acc", "accepted", "why")})
              for m in imaging.MODALITIES for e in MEM.history(m)["events"]]
        st.dataframe(ev[-50:][::-1] or [{"info": "nothing learned yet"}], width="stretch", hide_index=True)
with t3:
    if EV:
        syn, hard = EV["synthetic_test"], EV["hard_cases"]
        st.markdown(
            f"- **Synthetic test set ({syn['n']} reports):** {syn['accuracy_top1_fused']:.1%} top-1 accuracy, macro-F1 {syn['macro_f1_fused']:.2f}, "
            f"{syn['accuracy_on_confident']:.1%} accurate when Confident, coverage of the 90% set {syn['conformal_coverage']:.1%}, "
            f"average set size {syn['avg_set_size']:.2f}.\n"
            f"- **Hand-written hard cases ({hard['n']}):** {hard['accuracy_top1_fused']:.0%} top-1 accuracy, "
            f"{hard['accuracy_on_confident']:.0%} accurate when Confident, coverage {hard['conformal_coverage']:.0%}.\n"
            f"- **Each engine alone (synthetic test):** rules {syn['accuracy_rules_only']:.1%}, ML {syn['accuracy_ml_only']:.1%}.")
    st.markdown("**Where the data comes from.** There was no organiser dataset of written reports, so the training and test "
                "reports are synthetic, generated from the WHO-IWGE criteria with noise and messy wording. The hard cases were "
                "written by hand to be difficult. Numbers on real hospital reports will be different.")
    with st.expander("Calibration details"):
        st.json(es.cal_stats)
with t4:
    st.markdown(
        "- Trained and tested on synthetic reports only; **not validated on real patients**.\n"
        "- Reads written ultrasound, CT and MRI reports in English. Images: CT has its own model (trained on a public CT set "
        "with an assumed Gharbi to WHO mapping); there are no ultrasound or MRI image models yet, so those are staged from the report.\n"
        "- CL (cystic lesion) is the hardest stage: vague CL reports usually come back as Insufficient data.\n"
        "- Management options are short summaries of the guidelines, not prescriptions.\n"
        "- Not a medical device. Every result needs a qualified clinician's review.")
with t5:
    st.markdown(
        "- The report you paste is analysed in memory on the server running this app. It is **not saved** unless a "
        "clinician presses **Save to audit log**.\n"
        "- The audit log stores the time, the clinician name you type, the first 300 characters of the report, the "
        "system stage and status, the decision and the reason. On the online demo it is wiped when the app restarts.\n"
        "- Scans added to the case memory keep only the re-encoded pixels and the confirmed stage. Text printed on the "
        "image by the scanner cannot be removed automatically, so crop it out first. On the online demo the memory is wiped "
        "when the app restarts.\n"
        "- Please **do not paste real patient names or IDs** into the online demo.")
with t6:
    st.markdown(
        "**Team Tech_Forge** at DATANYX'26, MJCET Hyderabad, problem statement 1502: Decoding Hydatid Cyst Stages for the Right Treatment.\n\n"
        "- **Monish S** (team lead): WHO rules, clinical logic and test cases\n"
        "- **Lokesh R**: CT image AI\n"
        "- **Rayhan Hameed**: app, ML and integration\n"
        "- **Darius A**: slides and pitch deck\n\n"
        "**Sources**\n\n"
        "- WHO Informal Working Group on Echinococcosis (Brunetti E, Kern P, Vuitton DA). Expert consensus for the diagnosis "
        "and treatment of cystic and alveolar echinococcosis in humans. *Acta Tropica* 2010; 114: 1–16.\n"
        "- WHO guidelines for the treatment of patients with cystic echinococcosis. World Health Organization, 2025. "
        "[who.int](https://www.who.int/publications/i/item/9789240110472)")
md('<div class="ea-foot"><b>Decision support only, not a diagnostic device.</b> '
   'Every stage and treatment option is for review by a qualified clinician.<br>Team Tech_Forge &middot; DATANYX\'26, MJCET</div>')
