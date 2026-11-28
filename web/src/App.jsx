import React, { useEffect, useState } from 'react'
import { api, apiBase, setApiBase } from './api.js'
import { Card, Logo, Spinner } from './ui.jsx'
import StagePage from './StagePage.jsx'
import MonitorPage from './MonitorPage.jsx'
import LearningPage from './LearningPage.jsx'
import AboutPage from './AboutPage.jsx'

const PAGES = [
  ['stage', 'Stage a case', 'M4 12h16M12 4v16'],
  ['monitor', 'Monitoring', 'M3 12h4l3-7 4 14 3-7h4'],
  ['learning', 'Learning', 'M4 19l5-6 4 3 7-9'],
  ['about', 'About', 'M12 8v.01M11 12h1v5h1'],
]

const fromHash = () => (PAGES.find(p => location.hash === `#${p[0]}`) || PAGES[0])[0]

function Icon({ d }) {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
}

export default function App() {
  const [page, setPage] = useState(fromHash())
  const [meta, setMeta] = useState(null)
  const [health, setHealth] = useState(null)
  const [down, setDown] = useState('')
  const [mon, setMon] = useState({ code: null, source: null })
  const [settings, setSettings] = useState(false)

  const go = p => { setPage(p); history.replaceState(null, '', `#${p}`); window.scrollTo({ top: 0 }) }
  useEffect(() => { const h = () => setPage(fromHash()); addEventListener('hashchange', h); return () => removeEventListener('hashchange', h) }, [])

  const connect = () => {
    setDown('')
    api.meta().then(setMeta).catch(e => setDown(e.message))
    api.health().then(setHealth).catch(() => setHealth(null))
  }
  useEffect(() => { connect(); const t = setInterval(() => api.health().then(h => { setHealth(h); setDown('') }).catch(() => setHealth(null)), 20000); return () => clearInterval(t) }, [])

  const ok = !!health
  return (
    <div className="wrap">
      <a className="skip" href="#main">Skip to content</a>
      <header className="nav">
        <button className="brand" onClick={() => go('stage')} aria-label="EchinoAI home"><Logo /> EchinoAI</button>
        <nav className="tabs" aria-label="Main">
          {PAGES.map(([id, label]) => <button key={id} className="tab" aria-current={page === id ? 'page' : undefined} onClick={() => go(id)}>{label}</button>)}
        </nav>
        <button className="server" onClick={() => setSettings(s => !s)} aria-expanded={settings} aria-label={`Server ${ok ? 'connected' : 'not connected'}. Settings`}>
          <span className="dot" style={{ background: ok ? '#2F7D4F' : '#B3392F' }} aria-hidden="true" />
          <span className="lbl2">{ok ? `Pi online · model v${health.model_version}` : 'Server offline'}</span>
        </button>
      </header>

      {settings && <Settings health={health} onSave={() => { setSettings(false); connect() }} />}

      <div className="banner" role="note"><span aria-hidden="true">ⓘ</span>
        <div>Research prototype for clinical decision support. <b>Not a medical device and not a diagnosis.</b> A clinician makes every decision. Test data is synthetic.</div></div>

      <main id="main">
        {down && !meta ? (
          <Card>
            <div className="err" role="alert">{down}</div>
            <div className="row" style={{ marginTop: '.6rem' }}>
              <button className="btn primary" onClick={connect}>Try again</button>
              <button className="btn ghost" onClick={() => setSettings(true)}>Server settings</button>
            </div>
          </Card>
        ) : !meta ? <Spinner label="Connecting" /> : (
          <>
            {page === 'stage' && <StagePage meta={meta} onMonitor={(code, source) => { setMon({ code, source }); go('monitor') }} />}
            {page === 'monitor' && <MonitorPage meta={meta} code={mon.code} source={mon.source} />}
            {page === 'learning' && <LearningPage />}
            {page === 'about' && <AboutPage meta={meta} />}
          </>
        )}
      </main>

      <footer className="foot">EchinoAI · Team XLGAH · DATANYX'26, MJCET · decision support only, the clinician decides · <a href="./privacy.html">Privacy policy</a></footer>

      <nav className="bottombar" aria-label="Main">
        {PAGES.map(([id, label, d]) => <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => go(id)}><Icon d={d} />{label}</button>)}
      </nav>
    </div>
  )
}

function Settings({ health, onSave }) {
  const [url, setUrl] = useState(apiBase())
  return (
    <Card title="Server" style={{ marginBottom: '1rem' }}>
      <label className="lbl" htmlFor="srv">EchinoAI server address</label>
      <input id="srv" type="text" inputMode="url" value={url} onChange={e => setUrl(e.target.value)} placeholder="https://echinoai-pi.your-tailnet.ts.net" />
      <div className="hint">Leave empty on the website served by the Pi. In the phone app, use the Pi's public link, or http://&lt;Pi IP&gt;:8000 on the same Wi-Fi.</div>
      {health && <div className="fine">Connected · {health.version} · MQTT {health.mqtt.connected ? `on ${health.mqtt.host}` : 'not connected'} · {health.time}</div>}
      <div className="row" style={{ marginTop: '.8rem' }}>
        <button className="btn primary" onClick={() => { setApiBase(url.trim()); onSave() }}>Save and connect</button>
      </div>
    </Card>
  )
}
