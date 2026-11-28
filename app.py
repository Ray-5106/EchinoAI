"""EchinoAI - Streamlit app.   Run:  streamlit run app.py
Look: Nila-style glass cards + Studio Cafe colours (cream, deep green, mustard) + a big bold stage headline.
"""
import csv
import html
import os
from datetime import datetime

import streamlit as st

from echostage.pipeline import EchoStage, MODEL_PATH, load_csv
from echostage.rules import STAGES, PHASE

st.set_page_config(page_title="EchinoAI - Hydatid Cyst Staging", page_icon="🩺",
                   layout="wide", initial_sidebar_state="collapsed")
AUDIT = os.path.join("logs", "audit_log.csv")

GREEN, MUSTARD, CREAM, INK, MUTED, LINE = "#1E3A2B", "#E2B23E", "#F6EFE4", "#17211B", "#5E6B62", "#E4D8C3"
PHASE_COLOR = {"active": "#C2410C", "transitional": "#B7791F", "inactive": "#2F7D4F", "undetermined": "#6B6F68"}
STATUS_STYLE = {  # text colour, soft background, friendly label
    "CONFIDENT": ("#2F7D4F", "#E1F0E5", "Confident"),
    "NEEDS EXPERT REVIEW": ("#8A5D00", "#FBEFD2", "Needs expert review"),
    "INSUFFICIENT DATA": ("#B3392F", "#F8E0DC", "Insufficient data"),
}
ENGINE_INFO = {"rules": ("WHO rule engine", "transparent checklist"),
               "ml": ("ML text model", "learned from reports"),
               "memory": ("Hopfield case memory", "similar past cases")}

LOGO = ('<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">'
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
  font-size:clamp(2.2rem, 4.6vw, 3.7rem); line-height:1.0; letter-spacing:-.035em; margin:0 0 1rem 0; }}
.ea-h1 em {{ color:#B8860B; font-style:normal; }}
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
.ea-status i {{ width:.6rem; height:.6rem; border-radius:50%; display:inline-block; }}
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
.ea-no {{ background:#EFE9DF; color:#8B8478; text-decoration:line-through; padding:.05rem .2rem; border-radius:4px; }}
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

@media (max-width: 720px) {{
  .ea-steps {{ display:none; }}
  .ea-pill {{ font-size:.75rem; padding:.45rem .8rem; }}
  .ea-result {{ grid-template-columns:1fr; gap:1rem; padding:1.5rem 1.4rem; border-radius:26px; }}
  .st-key-ea_input, .st-key-ea_signoff, .ea-card {{ border-radius:22px; padding:1.1rem 1.1rem; }}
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
    with open(AUDIT, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow(row)


def card(title, body):
    md(f'<div class="ea-card"><h4>{esc(title)}</h4>{body}</div>')


es = get_model()
md(CSS)

# ---------------- glass header ----------------
md(f'<div class="ea-nav"><div class="ea-brand">{LOGO}<span>EchinoAI</span></div>'
   '<div class="ea-steps"><span><b>1</b>Report</span><span><b>2</b>Stage</span><span><b>3</b>Evidence</span><span><b>4</b>Doctor sign-off</span></div>'
   '<div class="ea-pill">DATANYX\'26 &middot; PS 1502</div></div>')

# ---------------- hero + input ----------------
samples = {}
if os.path.exists("tests/hard_cases.csv"):
    for r in load_csv("tests/hard_cases.csv"):
        samples[f"{r['case_id']} · {r['note']}"] = r["report"]

left, right = st.columns([1, 1.15], gap="large")
with left:
    md('<div class="ea-eyebrow">Hydatid cyst staging &middot; WHO-IWGE</div>'
       '<div class="ea-h1">Stage the cyst.<br>Show the evidence.<br><em>Let the doctor decide.</em></div>'
       '<p class="ea-lead">Paste an ultrasound or CT report. EchinoAI finds the WHO signs, gives the stage, '
       'says how sure it is, and lists the guideline options for the doctor to accept or override.</p>')

with right:
    with st.container(key="ea_input"):
        choice = st.selectbox("Try a sample report", ["Type or paste your own"] + list(samples))
        default = samples.get(choice, "")
        text = st.text_area("Ultrasound / CT report", value=default, height=150, key=f"txt_{choice}",
                            placeholder="e.g. Liver segment VI: 6 cm cyst with a floating detached membrane, no daughter cysts...")
        with st.expander("Add structured fields (optional)"):
            f1, f2 = st.columns(2)
            size = f1.number_input("Largest diameter (cm)", min_value=0.0, max_value=40.0, value=0.0, step=0.1,
                                   help="0 = read it from the report")
            location = f2.selectbox("Location", ["(from report)", "liver", "lung", "spleen", "kidney", "peritoneum"])
            comp = f1.selectbox("Complication", ["(from report)", "none", "rupture / infection / biliary communication"])
            sero = f2.selectbox("Echinococcus serology", ["(not done)", "positive", "negative"])
        go = st.button("Analyse report", type="primary", width="stretch")

fields = {}
if size > 0:
    fields["size_cm"] = size
if location != "(from report)":
    fields["location"] = location
if comp != "(from report)":
    fields["is_complicated"] = comp != "none"
if sero != "(not done)":
    fields["serology"] = sero

if go and text.strip():
    st.session_state["result"] = es.analyze(text, fields)
    st.session_state["text"] = text
elif go:
    st.warning("Paste a report or pick a sample first.")

res = st.session_state.get("result")

# ---------------- empty state ----------------
if not res:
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

# ---------------- result ----------------
if res:
    text = st.session_state["text"]
    s_col, s_bg, s_label = STATUS_STYLE[res["status"]]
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
    rings = ('<svg class="ea-rings" width="320" height="320" viewBox="0 0 320 320"><g fill="none" stroke="#F6EFE4" stroke-width="2">'
             '<circle cx="160" cy="160" r="150"/><circle cx="160" cy="160" r="110"/><circle cx="160" cy="160" r="70"/></g>'
             '<circle cx="130" cy="150" r="26" fill="#F6EFE4"/><circle cx="190" cy="135" r="18" fill="#F6EFE4"/></svg>')
    md(f'<div class="ea-result">{rings}'
       f'<div><div class="ea-k">WHO-IWGE stage</div><div class="ea-stage">{esc(big)}'
       + (f'<small>{esc(sub)}</small>' if sub else "") +
       f'</div><span class="ea-phase" style="background:{PHASE_COLOR[ph]}">{ph.upper()}</span></div>'
       f'<div><span class="ea-status" style="background:{s_bg};color:{s_col}"><i style="background:{s_col}"></i>{s_label}</span>'
       f'<ul class="ea-reasons">{"".join(f"<li>{esc(r)}</li>" for r in reasons)}</ul>'
       f'<div class="ea-k" style="margin-bottom:.4rem">Prediction set &middot; 90% coverage</div>{pset}'
       f'<div class="ea-meta"><div>Size<b>{esc(size_txt)}</b></div><div>Location<b>{esc(res["location"] or "not found")}</b></div>'
       f'<div>Most likely<b>{esc(top)} &middot; {top_p:.0%}</b></div></div></div></div>')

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
            body = "<ul>" + "".join(f'<li>Not documented: <b>{esc(m["label"])}</b>. Check on repeat ultrasound.</li>'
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

    md('<div class="ea-section">Clinician sign-off</div>')
    with st.container(key="ea_signoff"):
        with st.form("signoff", border=False):
            a1, a2, a3 = st.columns(3)
            decision = a1.radio("Decision", ["Accept", "Override"], horizontal=True)
            final = a2.selectbox("Final stage", STAGES, index=STAGES.index(top))
            who = a3.text_input("Clinician name / ID")
            reason = st.text_input("Reason (required for override)")
            if st.form_submit_button("Save to audit log", type="primary"):
                if decision == "Override" and not reason.strip():
                    st.error("Please give a reason for the override.")
                else:
                    log_decision({"time": datetime.now().isoformat(timespec="seconds"), "clinician": who,
                                  "report": text[:300], "system_stage": res["stage"] or "", "system_status": res["status"],
                                  "prediction_set": "|".join(res["prediction_set"]), "decision": decision,
                                  "final_stage": final, "reason": reason})
                    st.success("Saved to the audit log.")
        if os.path.exists(AUDIT):
            with st.expander("Audit log"):
                st.dataframe(load_csv(AUDIT), width="stretch", hide_index=True)

with st.expander("How the model is calibrated"):
    st.json(es.cal_stats)
md('<div class="ea-foot"><b>Decision support only, not a diagnostic device.</b> '
   'Every stage and treatment option is for review by a qualified clinician.<br>Team XLGAH &middot; DATANYX\'26, MJCET</div>')
