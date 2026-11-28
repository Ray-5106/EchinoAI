import React, { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Bars, Card, PHASE_COLOR, Pill, Rings, STATUS, Spinner, pct } from './ui.jsx'

const QUICK = [['H04', 'Clear case'], ['H09', 'Vague report'], ['H13', 'Ruptured cyst']]
const SCANS = ['Ultrasound', 'CT scan', 'MRI']
const ENGINE = { rules: ['WHO rule engine', 'transparent checklist'], ml: ['ML text model', 'learned from reports'], memory: ['Hopfield case memory', 'similar past cases'] }
const PHASE_OF = { CL: 'undetermined', CE1: 'active', CE2: 'active', CE3a: 'transitional', CE3b: 'transitional', CE4: 'inactive', CE5: 'inactive' }

function Highlight({ text, signs }) {
  const spans = Object.values(signs || {}).filter(s => s && typeof s === 'object' && s.span && s.source === 'text')
    .map(s => ({ a: s.span[0], b: s.span[1], v: s.value, label: s.label })).sort((p, q) => p.a - q.a)
  const out = []; let last = 0
  spans.forEach((s, i) => {
    if (s.a < last) return
    out.push(text.slice(last, s.a))
    out.push(<span key={i} className={s.v === 'present' ? 'yes' : 'no'} title={`${s.label} (${s.v})`}>{text.slice(s.a, s.b)}</span>)
    last = s.b
  })
  out.push(text.slice(last))
  return <div className="report">{out}</div>
}

export default function StagePage({ meta, onMonitor }) {
  const [scan, setScan] = useState('Ultrasound')
  const [report, setReport] = useState('')
  const [size, setSize] = useState('')
  const [comp, setComp] = useState('none')
  const [file, setFile] = useState(null)
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [res, setRes] = useState(null)
  const [img, setImg] = useState(null)
  const [imgErr, setImgErr] = useState('')
  const [shown, setShown] = useState({ report: '', scan: 'Ultrasound' })
  const [dev, setDev] = useState(null)
  const [devErr, setDevErr] = useState('')
  const [devBusy, setDevBusy] = useState(false)
  const devRef = useRef(null)
  const resultRef = useRef(null)
  const fileRef = useRef(null)
  const samples = meta?.samples || []

  async function onDevice(f) {
    if (!f) return
    setDevBusy(true); setDevErr(''); setDev(null)
    try { setDev(await api.deviceReport(f)) } catch (e) { setDevErr(e.message) } finally { setDevBusy(false) }
  }

  async function run(text = report, sz = size, sc = scan, f = file, cp = comp) {
    if (!text.trim() && !f) { setErr('Paste a report, pick an example or upload a scan first.'); return }
    setBusy(true); setErr(''); setImgErr(''); setImg(null)
    try {
      const jobs = []
      if (text.trim()) jobs.push(api.analyse({ report: text, size_cm: sz ? Number(sz) : null, scan_type: sc, complication: cp, device_report_id: dev?.report_id || null }).then(setRes))
      else setRes(null)
      if (f) jobs.push(api.image(f, sc).then(setImg).catch(e => setImgErr(e.message)))
      await Promise.all(jobs)
      setShown({ report: text, scan: sc, size: sz })
      setTimeout(() => resultRef.current?.focus({ preventScroll: true }) || resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  function pick(id) {
    const s = samples.find(x => x.case_id === id); if (!s) return
    setReport(s.report); setSize(s.size_cm || ''); setFile(null); setComp('none')
    run(s.report, s.size_cm || '', scan, null)
  }

  function onFile(f) {
    if (!f) return
    setFile(f)
    if (/\.dcm$/i.test(f.name)) setImgErr('')
  }

  useEffect(() => { if (res) resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [res])

  return (
    <>
      <div className="hero">
        <div>
          <span className="eyebrow">WHO-IWGE · cystic echinococcosis</span>
          <h1 className="h1">Stage the cyst.<br />Show the <em>evidence.</em><br />Let the doctor decide.</h1>
          <p className="lead">EchinoAI reads an imaging report, finds the WHO signs, and gives a stage with an honest measure of
            how sure it is. When it isn't sure, it says so and tells you what would settle it.</p>
          {meta?.eval && (
            <div className="grid2" style={{ maxWidth: '30rem' }}>
              <div className="stat"><b>{pct(meta.eval.synthetic_test.accuracy_on_confident, 1)}</b><span>right when it says Confident (synthetic test, n={meta.eval.synthetic_test.n})</span></div>
              <div className="stat"><b>{pct(meta.eval.synthetic_test.conformal_coverage, 1)}</b><span>of true stages inside the prediction set</span></div>
            </div>
          )}
        </div>

        <Card className="no-print" aria-labelledby="in-title">
          <h3 id="in-title">New case</h3>
          <div className="field">
            <span className="lbl" id="scan-l">Scan type</span>
            <div className="seg" role="group" aria-labelledby="scan-l">
              {SCANS.map(s => <button key={s} type="button" aria-pressed={scan === s} onClick={() => setScan(s)}>{s}</button>)}
            </div>
          </div>
          <div className="field">
            <span className="lbl">Upload the {scan === 'CT scan' ? 'CT scan' : scan.toLowerCase()} image <span style={{ fontWeight: 400, color: 'var(--muted)' }}>(PNG, JPG or DICOM)</span></span>
            <div className={`drop${drag ? ' on' : ''}`} role="button" tabIndex={0}
              onClick={() => fileRef.current?.click()} onKeyDown={e => (e.key === 'Enter' || e.key === ' ') && fileRef.current?.click()}
              onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
              onDrop={e => { e.preventDefault(); setDrag(false); onFile(e.dataTransfer.files[0]) }}>
              {file ? <><b>{file.name}</b> · {(file.size / 1024).toFixed(0)} KB <button type="button" className="btn small ghost" style={{ marginLeft: '.5rem' }}
                onClick={e => { e.stopPropagation(); setFile(null) }}>Remove</button></>
                : <><b>Tap to choose</b> or drop a file here</>}
            </div>
            <input ref={fileRef} type="file" accept="image/*,.dcm,application/dicom" hidden onChange={e => onFile(e.target.files[0])} />
          </div>
          <div className="field">
            <span className="lbl">VEYRA device report <span style={{ fontWeight: 400, color: 'var(--muted)' }}>(PDF from the wearer's VEYRA, optional)</span></span>
            <div className="drop" role="button" tabIndex={0} onClick={() => devRef.current?.click()}
              onKeyDown={e => (e.key === 'Enter' || e.key === ' ') && devRef.current?.click()}
              onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); onDevice(e.dataTransfer.files[0]) }}>
              {devBusy ? <><Spinner label="Reading the report" /> Reading the VEYRA report…</>
                : dev ? <><b>{dev.wearer || dev.device}</b> · {LEVEL_WORD[dev.device_alert?.level] || 'report'} · {dev.checksum_ok ? 'data check OK' : 'data check FAILED'}
                  <button type="button" className="btn small ghost" style={{ marginLeft: '.5rem' }} onClick={e => { e.stopPropagation(); setDev(null) }}>Remove</button></>
                : <><b>Tap to choose</b> the VEYRA report PDF</>}
            </div>
            <input ref={devRef} type="file" accept="application/pdf,.pdf" hidden onChange={e => { onDevice(e.target.files[0]); e.target.value = '' }} />
            {devErr && <div className="err" role="alert">{devErr}</div>}
          </div>
          <div className="field">
            <label className="lbl" htmlFor="rep">Imaging report</label>
            <textarea id="rep" value={report} onChange={e => setReport(e.target.value)}
              placeholder="e.g. Liver: 6 cm cyst with a detached floating membrane (water-lily sign)..." />
          </div>
          <div className="row field">
            <div><label className="lbl" htmlFor="sz">Size (cm, optional)</label>
              <input id="sz" type="number" inputMode="decimal" min="0" step="0.1" value={size} onChange={e => setSize(e.target.value)} /></div>
            <div><label className="lbl" htmlFor="cp">Complication</label>
              <select id="cp" value={comp} onChange={e => setComp(e.target.value)}>
                <option value="none">None reported</option><option value="rupture">Rupture</option>
                <option value="infection">Infection</option><option value="biliary">Biliary communication</option>
              </select></div>
          </div>
          <span className="lbl">Or try an example</span>
          <div className="quick">
            {QUICK.filter(([id]) => samples.some(s => s.case_id === id)).map(([id, l]) =>
              <button key={id} type="button" className="btn ghost small" onClick={() => pick(id)}>{l}</button>)}
          </div>
          {samples.length > 0 && (
            <div className="field">
              <label className="lbl" htmlFor="smp">All {samples.length} test cases</label>
              <select id="smp" defaultValue="" onChange={e => e.target.value && pick(e.target.value)}>
                <option value="">Choose a test case…</option>
                {samples.map(s => <option key={s.case_id} value={s.case_id}>{s.case_id} · {s.note}</option>)}
              </select>
            </div>
          )}
          {err && <div className="err" role="alert">{err}</div>}
          <button type="button" className="btn primary" style={{ width: '100%' }} disabled={busy} onClick={() => run()}>
            {busy ? <><Spinner label="Analysing" /> Reading the report…</> : 'Analyse'}
          </button>
        </Card>
      </div>

      {!res && !img && !busy && <EmptyState stages={meta?.stages || []} />}

      <div id="results" ref={resultRef} tabIndex={-1} style={{ outline: 'none' }}>
        {(res || img || imgErr) && (
          <div className="print-only" style={{ marginBottom: '1rem' }}>
            <h1 className="h1" style={{ fontSize: '1.8rem' }}>EchinoAI case report</h1>
            <div>{new Date().toLocaleString()} · {shown.scan} · decision support only, not a diagnosis</div>
          </div>
        )}
        {res && <Result res={res} scan={shown.scan} meta={meta} />}
        {res?.device && <DeviceCard d={res.device} onConfirm={v => { setComp(v); run(shown.report, shown.size, shown.scan, file, v) }} />}
        {(img || imgErr) && <ImageCard img={img} err={imgErr} res={res} />}
        {res && <Details res={res} text={shown.report} scan={shown.scan} />}
        {res && <Stage2 res={res} report={shown.report} size={shown.size} onMonitor={onMonitor} />}
        {res && <Signoff res={res} report={shown.report} size={shown.size} scan={shown.scan} img={img} stages={meta?.stages || []} />}
      </div>
    </>
  )
}

const LEVEL_WORD = { NONE: 'no warning signs', SEE_DOCTOR: 'see a doctor', URGENT: 'urgent' }
const COMP_WORD = { infection: 'Infection', biliary: 'Biliary communication', rupture: 'Rupture' }
const fmtT = t => t ? new Date(t * 1000).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) : '?'

function DeviceCard({ d, onConfirm }) {
  const urg = { URGENT: ['#FBE3E1', '#B3261E'], SOON: ['#FBEFD2', '#8A5D00'], ROUTINE: ['#E1F0E5', '#2F7D4F'] }[d.urgency] || ['#EFE9DF', 'var(--muted)']
  return (
    <>
      <h2 className="section">VEYRA device report <span className="exp">Decision factor</span></h2>
      <Card>
        <div className="row" style={{ justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '.5rem' }}>
          <div><b>{d.wearer || 'Wearer'}</b>{d.area ? ` · ${d.area}` : ''} · {d.device} · {fmtT(d.period?.from)} to {fmtT(d.period?.to)}</div>
          <span style={{ background: urg[0], color: urg[1], borderRadius: 999, padding: '.15rem .7rem', fontWeight: 700 }}>Urgency: {d.urgency}</span>
        </div>
        <div className="fine" style={{ margin: '.3rem 0 .8rem' }}>
          Device said: <b>{LEVEL_WORD[d.device_alert?.level] || '-'}</b>{d.device_alert?.reasons?.length ? ` (${d.device_alert.reasons.join('; ')})` : ''}
          {' · '}{d.checksum_ok ? 'data check OK' : <b style={{ color: '#B3261E' }}>data check FAILED: the report may have been edited</b>}
        </div>
        {d.items.length === 0 && <div className="note">No warning signs in the device report.</div>}
        <ul className="evid" style={{ paddingLeft: '1.1rem' }}>
          {d.items.map((it, i) => (
            <li key={i} style={{ marginBottom: '.5rem' }}>
              <b>{it.text}</b> <span className="fine">({it.dates.slice(0, 4).join(', ')}{it.dates.length > 4 ? ` +${it.dates.length - 4} more` : ''})</span>
              <div>{it.effect}</div>
            </li>))}
        </ul>
        {d.exposure?.length > 0 && <div className="fine">Exposure: {d.exposure.join(' · ')}</div>}
        {d.complication_suspected && !d.complication_confirmed && d.suggested_complication && (
          <div className="warn" style={{ marginTop: '.8rem' }}>
            <b>Possible complication:</b> {d.complication_reasons.join(', ')}. Check it clinically, then
            <button type="button" className="btn small" style={{ marginLeft: '.5rem' }} onClick={() => onConfirm(d.suggested_complication)}>
              Confirm: {COMP_WORD[d.suggested_complication]}</button>
          </div>)}
        {d.complication_confirmed && <div className="note" style={{ marginTop: '.8rem' }}>Complication confirmed by the doctor: treatment options below use the complicated-cyst pathway.</div>}
        {d.check_lungs && <div className="note" style={{ marginTop: '.5rem' }}>Low oxygen or chest symptoms: image the lungs too.</div>}
        <div className="fine" style={{ marginTop: '.8rem' }}>{d.note}</div>
      </Card>
    </>
  )
}

function EmptyState({ stages }) {
  const steps = [
    ['Read', 'Finds the WHO-IWGE signs in the report (wall, membranes, daughter cysts, calcification) and what was said to be absent.'],
    ['Weigh', 'Three engines vote: a WHO rule checklist, an ML text model and a memory of similar cases. A conformal set shows how sure it is.'],
    ['Hand over', 'Shows the evidence, guideline management options, and who needs monitoring with the VEYRA wearable. The doctor signs off.'],
  ]
  return (
    <>
      <h2 className="section">How it works</h2>
      <div className="grid3">
        {steps.map(([t, d], i) => <Card key={t}><span className="num">{i + 1}</span><div className="feat">{t}</div><div style={{ color: 'var(--muted)' }}>{d}</div></Card>)}
      </div>
      <h2 className="section">The 7 WHO-IWGE stages</h2>
      <div className="stagechips">
        {stages.map(s => <div className="stagechip" key={s}><b>{s}</b><span style={{ color: PHASE_COLOR[PHASE_OF[s]] }}>{PHASE_OF[s]}</span></div>)}
      </div>
    </>
  )
}

function Result({ res, scan, meta }) {
  const soft = res.status !== 'CONFIDENT'
  const top = res.most_likely, topP = res.probabilities[top]
  let big = res.stage, sub = ''
  if (!res.stage) { big = '?'; sub = topP >= 0.4 ? `Leaning ${top} (${pct(topP)}), not enough to stage` : 'Cannot stage from this report' }
  const ph = res.stage ? res.phase : 'undetermined'
  const all = res.prediction_set.length === (meta?.stages || []).length
  const reasons = res.reasons.length ? res.reasons : ['All 3 engines agree, only one stage is left in the prediction set, and the case looks like the reference cases in memory.']
  const cov = meta?.eval?.synthetic_test?.conformal_coverage
  return (
    <div className={`result fade${soft ? ' soft' : ''}`} aria-live="polite">
      <Rings />
      <div>
        <div className="k">WHO-IWGE stage</div>
        <div className="stage">{big}{sub && <small>{sub}</small>}</div>
        <span className="phase" style={{ background: PHASE_COLOR[ph] }}>{ph.toUpperCase()}</span>
      </div>
      <div>
        <Pill map={STATUS} value={res.status} />
        {soft && <span className="caution">Treat this stage as a suggestion only</span>}
        <ul className="reasons">{reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
        <div className="k" style={{ marginBottom: '.4rem' }}>Prediction set · 90% coverage</div>
        {all ? <span className="chip">All 7 stages still possible</span>
          : res.prediction_set.map(s => <span key={s} className={`chip${s === top ? ' top' : ''}`}>{s}</span>)}
        {cov && <div className="fine" style={{ color: 'inherit', opacity: .8 }}>In testing, the true stage was inside this set {pct(cov)} of the time.</div>}
        <div className="meta">
          <div>Scan<b>{scan}</b></div>
          <div>Size<b>{res.size_cm ? `${res.size_cm} cm` : 'not found'}</b></div>
          <div>Location<b>{res.location || 'not found'}</b></div>
          <div>Most likely<b>{top} · {pct(topP)}</b></div>
          <div>Model<b>v{res.model_version}</b></div>
        </div>
      </div>
    </div>
  )
}

function ImageCard({ img, err, res }) {
  return (
    <>
      <h2 className="section">Image opinion <span className="exp">Experimental</span></h2>
      <div className="grid2">
        <Card title={img ? `${img.modality} image model` : 'Image'}>
          {err && <div className="err">{err}</div>}
          {img && (img.ok ? (
            <>
              {img.heatmap && <figure style={{ margin: '0 0 .8rem' }}>
                <img src={img.heatmap} alt={`${img.modality} scan with a heat map of where the model looked`} style={{ width: '100%', maxWidth: 320, borderRadius: 16, display: 'block' }} />
                <figcaption className="fine" style={{ marginTop: '.3rem' }}>Warm colour = where the model looked (Grad-CAM). Check it sits on the cyst.</figcaption>
              </figure>}
              <Bars probs={img.probs} top={img.stage} />
              {img.phase_probs && !img.phase_only && <div className="fine">Phase: {Object.entries(img.phase_probs).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${pct(v)}`).join(' · ')}</div>}
              {img.phase_only && <div className="fine">This model gives the phase only (active / transitional / inactive), not the exact stage.</div>}
              {res && (img.phase_only
                ? (PHASE_OF[res.most_likely] === img.stage || res.prediction_set.some(s => PHASE_OF[s] === img.stage)
                  ? <div className="note">Image agrees with the report ({img.stage} phase).</div>
                  : <div className="warn"><b>Image and report disagree.</b> Image suggests the {img.stage} phase, report suggests {res.most_likely} ({PHASE_OF[res.most_likely]}). Expert review.</div>)
                : (img.stage === res.most_likely || res.prediction_set.includes(img.stage)
                  ? <div className="note">Image agrees with the report ({img.stage}).</div>
                  : <div className="warn"><b>Image and report disagree.</b> Image suggests {img.stage}, report suggests {res.most_likely}. Expert review.</div>))}
            </>
          ) : <div className="note">{img.message}</div>)}
          {img && <div className="fine">{img.note}</div>}
        </Card>
        {img?.memory && (
          <Card title={`Case memory · confirmed ${img.modality} scans`}>
            {img.memory.n === 0
              ? <div className="note">No confirmed scans of this type yet. When a doctor signs off this case, the de-identified scan is stored and the next similar scan finds it.</div>
              : <>{img.memory.top_k.map(t => <div className="rowi" key={t.case_id}><div>Case {t.case_id}</div><span className="tag" style={{ background: '#E7EEE8', color: 'var(--green)' }}>{t.stage} · {t.similarity.toFixed(2)}</span></div>)}
                <div className="fine">{img.memory.n} confirmed scans in memory{img.memory.novel ? ' · this scan is unlike any of them' : ''}.</div></>}
          </Card>
        )}
      </div>
    </>
  )
}

function Details({ res, text, scan }) {
  const signs = Object.entries(res.signs).filter(([, s]) => s && typeof s === 'object')
  const known = signs.filter(([, s]) => s.value === 'present' || s.value === 'absent')
  const top = res.most_likely
  return (
    <>
      <h2 className="section">Why this stage</h2>
      <div className="grid3">
        <Card title="Stage probabilities"><Bars probs={res.probabilities} top={top} highlight={res.prediction_set} /></Card>
        <Card title="Three independent opinions">
          {Object.keys(ENGINE).map(k => {
            const v = res.engines[k], agree = v === top
            const [bg, col] = agree ? ['#E1F0E5', '#2F7D4F'] : v ? ['#FBEFD2', '#8A5D00'] : ['#EFE9DF', 'var(--muted)']
            return (
              <div className="rowi" key={k}>
                <div>{ENGINE[k][0]}<small>{ENGINE[k][1]}{k === 'rules' ? ` · ${res.rule.confidence} confidence` : ''}</small></div>
                <span className="tag" style={{ background: bg, color: col }}>{v || 'cannot stage'}</span>
              </div>
            )
          })}
        </Card>
        <Card title="WHO rules that fired">
          {res.rule.fired_rules?.length ? <ul>{res.rule.fired_rules.map((r, i) => <li key={i}>{r}</li>)}</ul>
            : <div style={{ color: 'var(--muted)' }}>No WHO rule could fire on this report.</div>}
        </Card>
      </div>

      <h2 className="section">Evidence in the report</h2>
      <div className="grid2 wl">
        <Card title="Report with highlights">
          <Highlight text={text} signs={res.signs} />
          <div className="legend"><span><span className="yes">green</span> WHO sign found</span><span><span className="no">struck out</span> said to be absent</span></div>
        </Card>
        <Card title="WHO signs">
          {known.length ? known.map(([k, s]) => (
            <div className="rowi" key={k}>
              <div>{s.label}<small>“{s.evidence}”{s.hedged ? ' · hedged' : ''}</small></div>
              <span className="tag" style={s.value === 'present' ? { background: '#E1F0E5', color: '#2F7D4F' } : { background: '#EFE9DF', color: '#6B6F68' }}>
                {s.value === 'present' ? 'Found' : 'Absent'}</span>
            </div>
          )) : <div style={{ color: 'var(--muted)' }}>No WHO signs mentioned.</div>}
          <div className="fine">{signs.length - known.length} other WHO signs are not mentioned in this report.</div>
        </Card>
      </div>

      <div className="grid2" style={{ marginTop: '1rem' }}>
        <Card title="What would resolve the uncertainty">
          {res.missing.length ? <ul>{res.missing.map(m => <li key={m.sign}>Not documented: <b>{m.label}</b>. Check on repeat {scan.toLowerCase()}.</li>)}</ul>
            : <div style={{ color: 'var(--muted)' }}>No key sign is missing.</div>}
        </Card>
        <Card title="Similar reference cases (Hopfield memory)">
          <div className="fine" style={{ marginTop: 0, marginBottom: '.4rem' }}>Best similarity {res.memory.best_similarity?.toFixed(2)}
            {res.memory.novel && <b style={{ color: 'var(--bad)' }}> · novel case</b>}</div>
          {res.memory.top_k.map((c, i) => (
            <div className="rowi" key={i}><div><small>“{c.snippet}…”</small></div>
              <span className="tag" style={{ background: '#E7EEE8', color: 'var(--green)' }}>{c.stage} · {c.similarity.toFixed(2)}</span></div>
          ))}
        </Card>
      </div>

      <h2 className="section">Guideline management options</h2>
      <Card title="For the clinician to review">
        <ul>{res.management.options.map((o, i) => <li key={i}>{o}</li>)}</ul>
        {res.management.warnings.map((w, i) => <div className="warn" key={i}><b>Warning.</b> {w}</div>)}
        {res.management.notes.map((n, i) => <div className="note" key={i}>{n}</div>)}
        <div className="fine">{res.management.disclaimer}</div>
      </Card>
    </>
  )
}

function Stage2({ res, report, size, onMonitor }) {
  const p = res.monitoring_profile
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (!p) return null
  const none = !p.risk || p.risk === 'none' || p.profile === 'follow_up_only'
  async function start(source) {
    setBusy(true); setErr('')
    try {
      const s = await api.monitorStart({ report, size_cm: size ? Number(size) : null, source })
      if (s.started) onMonitor(s.code, source); else setErr(s.message)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <>
      <h2 className="section">Stage 2 · VEYRA monitoring</h2>
      <Card className="r1 no-print">
        <div className="row" style={{ alignItems: 'flex-start' }}>
          <div style={{ flex: '2 1 18rem' }}>
            <h3>What the wearable should watch</h3>
            <div style={{ fontFamily: 'var(--display)', fontWeight: 800, fontSize: '1.7rem', marginBottom: '.4rem' }}>
              {p.profile.replace(/_/g, ' ')} {p.risk && p.risk !== 'none' && <span className="tag" style={{ fontSize: '.8rem', verticalAlign: 'middle' }}>{p.risk} risk</span>}
            </div>
            <ul style={{ margin: '0 0 .6rem', paddingLeft: '1.1rem' }}>{(p.why || []).map((w, i) => <li key={i}>{w}</li>)}</ul>
            {!none && <div style={{ opacity: .85 }}>Watch {p.hours} h · {(p.priority || []).map(k => ({ spo2: 'SpO2', hr: 'pulse', skin_temp: 'skin temperature', motion: 'falls', gps: 'location' }[k] || k)).join(', ')} · sample every {p.sample_s} s</div>}
            <div style={{ opacity: .85 }}>Next scan: {p.next_scan}</div>
          </div>
          {!none && (
            <div style={{ flex: '1 1 14rem', display: 'grid', gap: '.5rem' }}>
              <button type="button" className="btn primary" disabled={busy} onClick={() => start('live')}>Start VEYRA monitoring</button>
              <button type="button" className="btn ghost" disabled={busy} onClick={() => start('demo')}>Demo playback</button>
            </div>
          )}
        </div>
        {err && <div className="note" style={{ marginTop: '.8rem' }}>{err}</div>}
        <div className="fine" style={{ color: 'rgba(246,239,228,.7)' }}>{p.disclaimer}</div>
      </Card>
    </>
  )
}

function Signoff({ res, report, size, scan, img, stages }) {
  const [decision, setDecision] = useState('Accept')
  const [final, setFinal] = useState(res.most_likely)
  const [who, setWho] = useState('')
  const [reason, setReason] = useState('')
  const [teach, setTeach] = useState(true)
  const [teachImg, setTeachImg] = useState(true)
  const [busy, setBusy] = useState(false)
  const [msgs, setMsgs] = useState([])
  const [err, setErr] = useState('')
  useEffect(() => { setFinal(res.most_likely); setMsgs([]); setErr('') }, [res])
  useEffect(() => { if (decision === 'Accept') setFinal(res.most_likely) }, [decision, res])

  async function save(e) {
    e.preventDefault(); setErr(''); setMsgs([])
    if (decision === 'Override' && !reason.trim()) { setErr('Please give a reason for the override.'); return }
    if (!who.trim()) { setErr('Please enter a clinician name or ID.'); return }
    setBusy(true)
    try {
      const r = await api.signoff({ report, size_cm: size ? Number(size) : null, scan_type: scan, clinician: who, decision, final_stage: final,
        reason, teach_report: teach, image_id: img && teachImg ? img.image_id : null })
      setMsgs(r.messages)
    } catch (e2) { setErr(e2.message) } finally { setBusy(false) }
  }
  return (
    <>
      <h2 className="section">Clinician sign-off</h2>
      <form className="card no-print" onSubmit={save}>
        <div className="row field">
          <div><span className="lbl" id="dec-l">Decision</span>
            <div className="seg" role="group" aria-labelledby="dec-l">
              {['Accept', 'Override'].map(d => <button key={d} type="button" aria-pressed={decision === d} onClick={() => setDecision(d)}>{d}</button>)}
            </div></div>
          <div><label className="lbl" htmlFor="fs">Final stage</label>
            <select id="fs" value={final} onChange={e => setFinal(e.target.value)} disabled={decision === 'Accept'}>{stages.map(s => <option key={s}>{s}</option>)}</select></div>
          <div><label className="lbl" htmlFor="who">Clinician name / ID</label>
            <input id="who" type="text" value={who} onChange={e => setWho(e.target.value)} autoComplete="name" /></div>
        </div>
        {decision === 'Override' && <div className="field"><label className="lbl" htmlFor="rsn">Reason (required)</label>
          <input id="rsn" type="text" value={reason} onChange={e => setReason(e.target.value)} /></div>}
        <label className="row" style={{ gap: '.6rem', marginBottom: '.6rem', alignItems: 'flex-start' }}>
          <input type="checkbox" checked={teach} onChange={e => setTeach(e.target.checked)} style={{ flex: '0 0 auto', width: '1.2rem', height: '1.2rem', marginTop: '.2rem' }} />
          <span style={{ flex: 1 }}>Teach EchinoAI with this report. The de-identified text and the confirmed stage update the report model: instantly in its case memory, and retrained behind a safety gate every 10 reports.</span>
        </label>
        {img && <label className="row" style={{ gap: '.6rem', marginBottom: '.6rem', alignItems: 'flex-start' }}>
          <input type="checkbox" checked={teachImg} onChange={e => setTeachImg(e.target.checked)} style={{ flex: '0 0 auto', width: '1.2rem', height: '1.2rem', marginTop: '.2rem' }} />
          <span style={{ flex: 1 }}>Also keep the de-identified {scan} scan in the case memory (crop out any printed name first).</span>
        </label>}
        {err && <div className="err" role="alert">{err}</div>}
        {msgs.map((m, i) => <div className="note" role="status" key={i}>{m}</div>)}
        <div className="row" style={{ marginTop: '.6rem' }}>
          <button type="submit" className="btn primary" disabled={busy}>{busy ? <><Spinner /> Saving…</> : 'Save to audit log'}</button>
          <button type="button" className="btn ghost" onClick={() => (window.EchinoAndroid ? window.EchinoAndroid.print() : window.print())}>Download case report (PDF)</button>
        </div>
      </form>
    </>
  )
}
