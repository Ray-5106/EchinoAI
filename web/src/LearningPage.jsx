import React, { useEffect, useState } from 'react'
import { api } from './api.js'
import { Card, LineChart, Spinner, Stat, pct } from './ui.jsx'

export default function LearningPage() {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [demo, setDemo] = useState(null)
  const [msg, setMsg] = useState('')
  const [store, setStore] = useState(null)

  const load = () => api.learning().then(setD).catch(e => setErr(e.message))
  useEffect(() => { load(); api.health().then(h => setStore(h.storage || null)).catch(() => {}) }, [])
  useEffect(() => {
    if (!demo?.running) return
    const t = setInterval(async () => {
      const s = await api.learningDemoStatus().catch(() => null)
      if (s) { setDemo(s); if (!s.running) load() }
    }, 1500)
    return () => clearInterval(t)
  }, [demo?.running])

  async function runDemo() { setMsg(''); setDemo(await api.learningDemo(60).catch(e => { setErr(e.message); return null })) }
  async function rollback() { const r = await api.rollback().catch(e => ({ message: e.message })); setMsg(r.message); load() }

  if (err && !d) return <div className="err">{err}</div>
  if (!d) return <Spinner />
  const s = d.summary, c = d.curve
  const act = s.versions.find(v => v.version === s.active)
  return (
    <>
      <h2 className="page">Continuous learning</h2>
      <p className="lead" style={{ display: 'block' }}>Every doctor sign-off teaches EchinoAI. The report goes into the case memory at once, and every 10 reports a
        new model is trained. A new version only goes live if it passes a fixed safety gate. Every point on the curve is scored <b>before</b> the model sees the doctor's answer.</p>

      <div className="grid4">
        <Stat value={`v${s.active}`}>live report model</Stat>
        <Stat value={s.n_learned}>doctor-confirmed reports learned</Stat>
        <Stat value={s.next_retrain_in}>more until the next retrain</Stat>
        <Stat value={`${s.weights.rules.toFixed(1)} / ${s.weights.ml.toFixed(1)} / ${s.weights.memory.toFixed(1)}`}>trust in rules / ML / memory</Stat>
      </div>

      <div className="row no-print" style={{ margin: '1rem 0' }}>
        <button className="btn primary" disabled={demo?.running} onClick={runDemo}>
          {demo?.running ? <><Spinner /> Case {demo.done}/{demo.total}…</> : 'Demo: a new hospital sends 60 CT reports'}</button>
        <button className="btn ghost" onClick={rollback}>Roll back the report model</button>
      </div>
      {msg && <div className="note">{msg}</div>}
      {store?.learning_paused && <div className="warn"><b>Learning paused:</b> storage is almost full. EchinoAI keeps working; free some space on the Pi.</div>}
      {s.n_quarantined > 0 && <div className="warn">{s.n_quarantined} report(s) in quarantine: the doctor's stage contradicts strong WHO evidence, so it waits for a second clinician.</div>}
      {s.drift?.alert && <div className="warn"><b>Drift alert.</b> Doctors overrode {pct(s.drift.override_rate)} of the last {s.drift.n} cases. Something about these reports is new: check before trusting.</div>}

      <Card title="Learning curve (last 20 cases, predict-then-learn)" style={{ marginTop: '1rem' }}>
        {c.length ? <LineChart yMin={0} yMax={100} unit="%" labels={c.map(r => `case ${r.case}`)} title="Accuracy over confirmed cases" series={[
          { name: 'Right overall', color: '#1E3A2B', values: c.map(r => r.accuracy * 100) },
          { name: 'Right when Confident', color: '#E2B23E', values: c.map(r => r.correct_when_confident == null ? null : r.correct_when_confident * 100) },
          { name: 'Called Confident', color: '#8F6408', dash: true, values: c.map(r => r.confident_rate * 100) },
        ]} /> : <div className="note">No confirmed reports yet. Press the demo button, or sign off cases on the Stage page.</div>}
        <div className="fine">Demo reports are synthetic CT-style reports from a simulated new hospital. Say so when presenting.</div>
      </Card>

      <Card title="Versions and the safety gate" style={{ marginTop: '1rem' }}>
        <div className="scroll"><table className="table">
          <thead><tr><th>Version</th><th>Status</th><th>Confirmed reports</th><th>Hard cases right when Confident</th><th>Failed checks</th></tr></thead>
          <tbody>{[...s.versions].reverse().map(v => (
            <tr key={v.version}>
              <td><b>v{v.version}</b>{v.time && <><br /><small>{v.time.replace('T', ' ')}</small></>}</td>
              <td>{v.version === s.active ? 'live' : v.accepted ? 'accepted' : 'rejected'}</td>
              <td>{v.n_confirmed ?? 0}</td>
              <td>{v.gate_candidate ? pct(v.gate_candidate.hard.acc_conf) : '–'}</td>
              <td>{v.checks ? Object.entries(v.checks).filter(([, ok]) => !ok).map(([k]) => k).join('; ') || '–' : v.note || '–'}</td>
            </tr>))}</tbody>
        </table></div>
        <div className="fine">Gate (anchored to the base model): hard cases still 100% right when Confident, top-1 at most 1 case lower, synthetic right-when-Confident within 0.5 points,
          coverage ≥ 90%, and not worse on kept-aside confirmed cases. Live: v{act?.version}.</div>
      </Card>
    </>
  )
}

