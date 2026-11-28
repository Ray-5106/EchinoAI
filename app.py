"""EchinoAI - Streamlit app.   Run:  streamlit run app.py
"""
import csv
import html
import os
from datetime import datetime

import streamlit as st

from echostage.pipeline import EchoStage, MODEL_PATH, load_csv
from echostage.rules import STAGES, PHASE

st.set_page_config(page_title="EchinoAI - Hydatid Cyst Staging", page_icon="🩺", layout="wide")
AUDIT = os.path.join("logs", "audit_log.csv")

PHASE_COLOR = {"active": "#d9480f", "transitional": "#b08900", "inactive": "#2b8a3e", "undetermined": "#5c677d"}
STATUS_STYLE = {"CONFIDENT": ("#2b8a3e", "●"), "NEEDS EXPERT REVIEW": ("#b08900", "●"), "INSUFFICIENT DATA": ("#c92a2a", "●")}


@st.cache_resource
def get_model():
    if not os.path.exists(MODEL_PATH):
        from echostage.synthetic import generate
        es = EchoStage().train(generate(300, seed=42))
        es.save()
        return es
    return EchoStage.load()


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
        out.append(html.escape(text[last:a]))
        if val == "present":
            style = "background:#d3f9d8;border-bottom:2px solid #2b8a3e;padding:0 2px;border-radius:3px"
        else:
            style = "background:#f1f3f5;color:#868e96;text-decoration:line-through;padding:0 2px;border-radius:3px"
        out.append(f'<span title="{html.escape(label)} ({val})" style="{style}">{html.escape(text[a:b])}</span>')
        last = b
    out.append(html.escape(text[last:]))
    return "".join(out)


def log_decision(row):
    os.makedirs("logs", exist_ok=True)
    new = not os.path.exists(AUDIT)
    with open(AUDIT, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow(row)


es = get_model()

# ---------------- sidebar ----------------
with st.sidebar:
    st.title("EchinoAI")
    st.caption("Staging of hydatid cysts from written reports, using the WHO-IWGE classification. This is only meant to support the doctor's decision.")
    samples = {}
    if os.path.exists("tests/hard_cases.csv"):
        for r in load_csv("tests/hard_cases.csv"):
            samples[f"{r['case_id']} - {r['note']}"] = r["report"]
    choice = st.selectbox("Load a sample report", ["(type your own)"] + list(samples))
    st.markdown("---")
    st.subheader("Structured fields (optional)")
    size = st.number_input("Largest diameter (cm)", min_value=0.0, max_value=40.0, value=0.0, step=0.1,
                           help="0 = read from report")
    location = st.selectbox("Location", ["(from report)", "liver", "lung", "spleen", "kidney", "peritoneum"])
    comp = st.selectbox("Complication", ["(from report)", "none", "rupture / infection / biliary communication"])
    sero = st.selectbox("Echinococcus serology", ["(not done)", "positive", "negative"])
    st.markdown("---")
    with st.expander("Model calibration stats"):
        st.json(es.cal_stats)

# ---------------- main ----------------
st.header("Ultrasound / imaging report")
default = samples.get(choice, "")
text = st.text_area("Paste the report text", value=default, height=130, key=f"txt_{choice}")
fields = {}
if size > 0:
    fields["size_cm"] = size
if location != "(from report)":
    fields["location"] = location
if comp != "(from report)":
    fields["is_complicated"] = comp != "none"
if sero != "(not done)":
    fields["serology"] = sero

if st.button("Analyse", type="primary") and text.strip():
    st.session_state["result"] = es.analyze(text, fields)
    st.session_state["text"] = text

res = st.session_state.get("result")
if res:
    text = st.session_state["text"]
    color, icon = STATUS_STYLE[res["status"]]
    st.markdown(f'<div style="padding:10px 14px;border-radius:8px;background:{color}1a;border-left:6px solid {color}">'
                f'<b style="color:{color};font-size:1.1rem">{icon} {res["status"]}</b><br>'
                + ("<br>".join("• " + html.escape(r) for r in res["reasons"]) if res["reasons"] else
                   "All 3 engines agree on this stage, only one stage is left in the prediction set, and the case looks similar to the reference cases in memory.")
                + "</div>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns([1.1, 1.2, 1.4])
    with c1:
        top_p = res["probabilities"][res["most_likely"]]
        if res["stage"]:
            stage = res["stage"]
        elif top_p >= 0.4:
            stage = f"? (leaning {res['most_likely']})"
        else:
            stage = "? (cannot stage)"
        ph = res["phase"] if res["stage"] else "undetermined"
        st.markdown(f'<div style="text-align:center;padding:14px;border-radius:10px;border:1px solid #dee2e6">'
                    f'<div style="font-size:0.85rem;color:#868e96">WHO-IWGE stage</div>'
                    f'<div style="font-size:2.4rem;font-weight:700">{html.escape(stage)}</div>'
                    f'<div style="display:inline-block;padding:2px 10px;border-radius:12px;color:white;background:{PHASE_COLOR[ph]}">{ph.upper()}</div>'
                    f'</div>', unsafe_allow_html=True)
        if len(res["prediction_set"]) == len(STAGES):
            st.markdown("**Prediction set (90% coverage):** all 7 stages still possible")
        else:
            st.markdown(f"**Prediction set (90% coverage):** {', '.join(res['prediction_set'])}")
        st.caption(f"Size: {res['size_cm'] if res['size_cm'] else 'not found'} cm · Location: {res['location'] or 'not found'}")
    with c2:
        st.markdown("**Stage probabilities (fused)**")
        for s in STAGES:
            p = res["probabilities"][s]
            st.progress(min(1.0, p), text=f"{s}  {p:.0%}")
    with c3:
        st.markdown("**Three independent opinions**")
        e = res["engines"]
        st.markdown(f"- WHO rule engine: **{e['rules'] or 'cannot stage'}** ({res['rule']['confidence']})\n"
                    f"- ML model: **{e['ml']}**\n- Hopfield case memory: **{e['memory']}**")
        st.markdown("**Rules that fired**")
        for r in res["rule"]["fired_rules"]:
            st.markdown(f"- {r}")

    st.subheader("Evidence in the report")
    st.markdown(f'<div style="line-height:1.9;padding:10px;border:1px solid #dee2e6;border-radius:8px">{highlight(text, res["signs"])}</div>',
                unsafe_allow_html=True)
    st.caption("Green = WHO sign found · grey strikethrough = sign explicitly absent. Hover for the sign name.")

    rows = []
    for name, s in res["signs"].items():
        if isinstance(s, dict):
            rows.append({"WHO sign": s["label"], "status": s["value"] + (" (hedged)" if s.get("hedged") else ""),
                         "evidence": s["evidence"] or "not found"})
    st.dataframe(rows, width="stretch", hide_index=True)

    m1, m2 = st.columns(2)
    with m1:
        st.subheader("What would resolve the uncertainty")
        if res["missing"]:
            for m in res["missing"]:
                st.markdown(f"- Not documented: **{m['label']}** - please check on repeat ultrasound")
        else:
            st.markdown("No key sign missing.")
    with m2:
        st.subheader("Similar reference cases (Hopfield memory)")
        mem = res["memory"]
        st.caption(f"Best similarity {mem['best_similarity']:.2f} · energy {mem['energy']:.3f}"
                   + (" · NOVEL CASE" if mem["novel"] else ""))
        for c in mem["top_k"]:
            st.markdown(f"- **{c['stage']}** · weight {c['weight']:.2f} · sim {c['similarity']:.2f}  \n  _{html.escape(c['snippet'])}…_")

    st.subheader("Guideline management options (for clinician review)")
    mg = res["management"]
    for o in mg["options"]:
        st.markdown(f"- {o}")
    for w in mg["warnings"]:
        st.warning(w)
    for n in mg["notes"]:
        st.info(n)
    st.caption(mg["disclaimer"])

    st.subheader("Clinician Sign-Off")
    with st.form("signoff"):
        a1, a2, a3 = st.columns(3)
        decision = a1.radio("Decision", ["Accept", "Override"], horizontal=True)
        final = a2.selectbox("Final stage", STAGES, index=STAGES.index(res["most_likely"]))
        who = a3.text_input("Clinician name / ID")
        reason = st.text_input("Reason (required for override)")
        if st.form_submit_button("Save to audit log"):
            if decision == "Override" and not reason.strip():
                st.error("Please give a reason for the override.")
            else:
                log_decision({"time": datetime.now().isoformat(timespec="seconds"), "clinician": who,
                              "report": text[:300], "system_stage": res["stage"] or "", "system_status": res["status"],
                              "prediction_set": "|".join(res["prediction_set"]), "decision": decision,
                              "final_stage": final, "reason": reason})
                st.success("Saved to logs/audit_log.csv")
    if os.path.exists(AUDIT):
        with st.expander("Audit log"):
            st.dataframe(load_csv(AUDIT), width="stretch", hide_index=True)
else:
    st.info("Pick a sample from the sidebar or paste a report, then press **Analyse**.")
