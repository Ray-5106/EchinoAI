import React, { useEffect, useState } from 'react'
import { DEMO, api, apiBase, setApiBase } from './api.js'
import { Card, Logo, Spinner } from './ui.jsx'
import StagePage from './StagePage.jsx'
import LearningPage from './LearningPage.jsx'
import AboutPage from './AboutPage.jsx'

const PAGES = [
  ['stage', 'New case', 'M4 12h16M12 4v16'],
  ...(DEMO ? [['learning', 'Learning', 'M4 19l5-6 4 3 7-9']] : []),
  ['about', 'About', 'M12 8v.01M11 12h1v5h1'],
]

// Unknown links (#something-old) get a "not found" page instead of silently showing New case
const fromHash = () => {
  const h = location.hash.replace(/^#/, '')
  if (!h || h === 'main') return 'stage'
  return (PAGES.find(p => p[0] === h) || ['missing'])[0]
}

// Title and description per page, so tabs, bookmarks and shared links say where they point
const META = {
  stage: ['New case · EchinoAI', "Stage a hydatid cyst from the imaging report and scan: WHO-IWGE stage, the evidence, how sure EchinoAI is, and the treatment options."],
  learning: ['Learning · EchinoAI', 'How EchinoAI learns from cases that doctors sign off, with the scores before and after.'],
  about: ['About · EchinoAI', 'How to use EchinoAI, how it was tested, its limits, privacy and the team behind it.'],
  missing: ['Page not found · EchinoAI', 'This EchinoAI page does not exist.'],
}

function Icon({ d }) {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
}

export default function App() {
  const [page, setPage] = useState(fromHash())
  const [meta, setMeta] = useState(null)
  const [health, setHealth] = useState(null)
  const [down, setDown] = useState('')
  const [settings, setSettings] = useState(false)

  const go = p => { setPage(p); history.replaceState(null, '', `#${p}`); window.scrollTo({ top: 0 }) }
  useEffect(() => { const h = () => setPage(fromHash()); addEventListener('hashchange', h); return () => removeEventListener('hashchange', h) }, [])

  const connect = () => {
    setDown('')
    api.meta().then(setMeta).catch(e => setDown(e.message))
    api.health().then(setHealth).catch(() => setHealth(null))
  }
  useEffect(() => { connect(); const t = setInterval(() => api.health().then(h => { setHealth(h); setDown('') }).catch(() => setHealth(null)), 20000); return () => clearInterval(t) }, [])

  useEffect(() => {
    const [title, desc] = META[page] || META.stage
    document.title = title
    document.querySelector('meta[name="description"]')?.setAttribute('content', desc)
  }, [page])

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
          <span className="lbl2">{ok ? 'Connected' : 'Not connected'}</span>
        </button>
      </header>

      {settings && <Settings health={health} onSave={() => { setSettings(false); connect() }} />}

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
          <div className="page-enter" key={page}>
            {page === 'stage' && <StagePage meta={meta} />}
            {page === 'learning' && DEMO && <LearningPage />}
            {page === 'about' && <AboutPage meta={meta} />}
            {page === 'missing' && <NotFound onHome={() => go('stage')} />}
          </div>
        )}
      </main>

      <footer className="foot">
        <div className="disclaimer" role="note"><b>Not a diagnosis.</b> Only to be used as a doctor's aid tool.</div>
        <div>EchinoAI · Team Tech_Forge · DATANYX'26, MJCET, Banjara Hills, Hyderabad</div>
        <div className="footlinks">
          <a href="mailto:rayhanhameed5@gmail.com">rayhanhameed5@gmail.com</a>
          <a href="./privacy.html">Privacy policy</a>
          <a href="./terms.html">Terms of use</a>
        </div>
        <div className="fine">No cookies, no tracking.</div>
      </footer>

      <nav className="bottombar" aria-label="Main">
        {PAGES.map(([id, label, d]) => <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => go(id)}><Icon d={d} />{label}</button>)}
      </nav>
    </div>
  )
}

function NotFound({ onHome }) {
  return (
    <Card className="notfound">
      <p className="nf-code" aria-hidden="true">4<span>0</span>4</p>
      <h1 className="nf-h">We couldn't find that page</h1>
      <p className="fine">The link may be old or typed wrong. Nothing was lost.</p>
      <button className="btn primary" onClick={onHome}>Start a new case</button>
    </Card>
  )
}

function Settings({ health, onSave }) {
  const [url, setUrl] = useState(apiBase())
  return (
    <Card title="Server" style={{ marginBottom: '1rem' }}>
      <label className="lbl" htmlFor="srv">EchinoAI server address</label>
      <input id="srv" type="text" inputMode="url" value={url} onChange={e => setUrl(e.target.value)} placeholder="https://echinoai.taild2872f.ts.net" />
      <div className="hint">Leave empty on the website served by the Pi. In the phone app, use the Pi's public link, or http://&lt;Pi IP&gt;:8000 on the same Wi-Fi.</div>
      {health && <div className="fine">Connected · {health.version} · {health.time}</div>}
      <div className="row" style={{ marginTop: '.8rem' }}>
        <button className="btn primary" onClick={() => { setApiBase(url.trim()); onSave() }}>Save and connect</button>
      </div>
    </Card>
  )
}
