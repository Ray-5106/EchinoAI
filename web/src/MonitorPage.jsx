import React, { useEffect, useState } from 'react'
import { api } from './api.js'
import { Card, LEVEL, LineChart, Pill, Spinner } from './ui.jsx'

const SENSORS = [
  ['ESP32-S3', 'controller, Wi-Fi link to the Pi'], ['MAX30102', 'pulse + SpO2'], ['TMP117', 'skin temperature'],
  ['MPU6500', 'motion and falls'], ['A7670C 4G', 'SMS alerts'], ['GPS', 'location for SOS'], ['SSD1306 OLED', 'patient code + readings'],
  ['AD8232', 'single-lead ECG'], ['BME688', 'environment'], ['Grove GSR', 'sweating, supporting sign only'], ['microSD', 'offline log'], ['SOS button + buzzer', 'manual alarm'],
]

export default function MonitorPage({ code: initial, source: initialSrc, meta }) {
  const [code, setCode] = useState(initial)
  const [data, setData] = useState(null)
  const [list, setList] = useState([])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [scenario, setScenario] = useState('anaphylaxis')
  const scenarios = meta?.scenarios || {}

  useEffect(() => { setCode(initial) }, [initial])
  useEffect(() => { api.monitors().then(setList).catch(() => {}) }, [code])

  useEffect(() => {
    if (!code) return
    let stop = false
    const load = () => api.monitor(code).then(d => { if (!stop) { setData(d); setErr('') } }).catch(e => !stop && setErr(e.message))
    if (initialSrc === 'demo' && code === initial) {
      setBusy(true)
      api.monitorDemo(code, scenario).then(d => !stop && setData(d)).catch(e => setErr(e.message)).finally(() => setBusy(false))
    } else load()
    const t = setInterval(() => { if (data?.source !== 'demo') load() }, 3000)
    return () => { stop = true; clearInterval(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code])

  async function play(sc) {
    setScenario(sc); setBusy(true)
    try { setData(await api.monitorDemo(code, sc)) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  const rows = data?.readings || []
  const last = rows[rows.length - 1]
  const labels = rows.map(r => r.t)

  return (
    <>
      <h2 className="page">Stage 2 · VEYRA monitoring</h2>
      <p className="lead" style={{ display: 'block' }}>EchinoAI decides <b>who</b> to watch and <b>what</b> to watch for. The VEYRA wearable watches,
        learns each patient's own normal, and raises an alert when several signs agree.</p>

      {!code && (
        <Card>
          <div className="note">No patient is being monitored yet. Stage a case on the <b>Stage a case</b> page: for a high-risk cyst you get a
            <b> Start VEYRA monitoring</b> button.</div>
          {list.length > 0 && <>
            <h3 style={{ marginTop: '1rem' }}>Recent sessions</h3>
            {list.map(s => <div className="rowi" key={s.code}><div><b>{s.code}</b><small>{s.created} · {s.source}</small></div>
              <button className="btn small ghost" onClick={() => setCode(s.code)}>Open</button></div>)}
          </>}
        </Card>
      )}

      {code && (
        <>
          <div className="grid2 wl">
            <Card title="Patient on the wearable">
              <div className="code">{code}</div>
              <div className="fine" style={{ marginTop: '.2rem' }}>The wearable shows this code, never a name. It picks up the newest patient started on this Pi automatically.</div>
              {data && <div style={{ marginTop: '1rem' }}>
                <div style={{ fontWeight: 700, color: 'var(--green)', fontSize: '1.15rem' }}>{data.profile.profile.replace(/_/g, ' ')} · {data.profile.stage} · {data.profile.risk} risk</div>
                <ul style={{ paddingLeft: '1.1rem' }}>{data.profile.why.map((w, i) => <li key={i}>{w}</li>)}</ul>
                <div className="fine">Watching {data.profile.hours} h · until {data.profile.until?.replace('T', ' ')} · SMS on {data.profile.sms_on.join(', ')}</div>
              </div>}
            </Card>
            <Card title="Right now">
              {data ? <>
                <span className="level" style={{ background: LEVEL[data.level]?.bg, color: LEVEL[data.level]?.col }} role="status">
                  <span aria-hidden="true">{LEVEL[data.level]?.icon}</span>{LEVEL[data.level]?.label}</span>
                <div className="grid3" style={{ marginTop: '1rem', gap: '.6rem' }}>
                  <div className="vital"><b>{last?.hr != null ? Math.round(last.hr) : '–'}</b><small> bpm pulse</small></div>
                  <div className="vital"><b>{last?.spo2 != null ? Math.round(last.spo2) : '–'}</b><small> % SpO2</small></div>
                  <div className="vital"><b>{last?.skin_temp != null ? last.skin_temp.toFixed(1) : '–'}</b><small> °C skin</small></div>
                </div>
                <div className="fine">Source: {data.source === 'demo' ? 'demo playback (simulated readings)' : data.mqtt_connected ? 'live from the wearable via the Pi' : 'live, but the Pi MQTT broker is not connected'}
                  {last?.news2_partial != null && ` · partial NEWS2 ${last.news2_partial}`}</div>
              </> : <Spinner />}
              {err && <div className="err">{err}</div>}
            </Card>
          </div>

          <Card className="no-print" style={{ marginTop: '1rem' }}>
            <h3>Demo playback</h3>
            <div className="quick">
              {Object.entries(scenarios).map(([label, key]) => (
                <button key={key} className={`btn small ${scenario === key && data?.source === 'demo' ? 'dark' : 'ghost'}`} disabled={busy} onClick={() => play(key)}>{label}</button>
              ))}
            </div>
            <div className="fine" style={{ marginTop: 0 }}>Simulated readings, clearly labelled. In live mode the chart updates every 3 seconds from the wearable.</div>
          </Card>

          {rows.length > 0 && (
            <div className="grid2" style={{ marginTop: '1rem' }}>
              <Card title="Pulse and oxygen">
                <LineChart labels={labels} title="Pulse and SpO2 over time" series={[
                  { name: 'Pulse (bpm)', color: '#C2410C', values: rows.map(r => r.hr) },
                  { name: "Patient's normal pulse", color: '#C2410C', dash: true, width: 1.5, values: rows.map(r => r.hr_base) },
                  { name: 'SpO2 (%)', color: '#1E3A2B', values: rows.map(r => r.spo2) },
                ]} />
              </Card>
              <Card title="Skin temperature">
                <LineChart labels={labels} unit="°" title="Skin temperature over time" series={[{ name: 'Skin temperature (°C)', color: '#8F6408', values: rows.map(r => r.skin_temp) }]} />
              </Card>
            </div>
          )}

          {data?.alerts?.length > 0 && (
            <Card title="Alerts" style={{ marginTop: '1rem' }}>
              {data.alerts.map((a, i) => (
                <div className="rowi" key={i}><div><b>{a.t}</b>{a.why.map((w, j) => <small key={j}>{w}</small>)}</div><Pill map={LEVEL} value={a.level} /></div>
              ))}
            </Card>
          )}
        </>
      )}

      <h2 className="section">The wearable: VEYRA, our Round 1 prototype</h2>
      <div className="grid2">
        <Card className="r1">
          <h3>Team Tech Forge · DATANYX Round 1</h3>
          <p style={{ marginTop: 0 }}>VEYRA is the privacy-first health wearable we built and tested in Round 1 (sensors, on-device inference, GPS and 4G SOS).
            Its plan still needed a backend, a companion app and a caregiver dashboard. EchinoAI now provides all three, running on our own Raspberry Pi.</p>
          <div className="quick">{SENSORS.map(([n, d]) => <span className="tag" key={n} title={d}>{n}</span>)}</div>
          <div className="fine" style={{ color: 'rgba(246,239,228,.75)' }}>Reused with the organisers' permission. Hobby sensors, not medical grade; thresholds are prototype values, not clinical ones.</div>
        </Card>
        <Card title="How the two stages connect">
          <ol style={{ margin: 0, paddingLeft: '1.2rem' }}>
            <li>EchinoAI stages the cyst and picks a monitoring profile (rupture watch, lung cyst, after PAIR or surgery, albendazole at home).</li>
            <li>The Pi sends the profile to the wearable over local Wi-Fi (MQTT on the Pi itself, nothing goes to the cloud).</li>
            <li>VEYRA learns the patient's own baseline and only alerts when signs agree, e.g. pulse up <b>and</b> oxygen down for an allergic reaction.</li>
            <li>Readings and alerts come back to this page; red alerts also go out by SMS from the 4G module.</li>
          </ol>
        </Card>
      </div>
    </>
  )
}
