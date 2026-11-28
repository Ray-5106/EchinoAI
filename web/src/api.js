// Where the backend is. Website served by the Pi: same origin (""). Phone app: the Pi's public link, set in Settings.
const KEY = 'echinoai.api'
const DEFAULT = import.meta.env.VITE_API_BASE || ''

// The phone app opens index.html?api=<Pi link>: that becomes the default until the user changes it in Settings.
const FROM_URL = (() => { try { return new URLSearchParams(location.search).get('api') || '' } catch { return '' } })()

// Demo mode (open the site once with ?demo, ?demo=0 turns it off): shows the extras we use in the live pitch
// (example reports, the 58 test cases, the Learning page, monitoring playback). Doctors never need them.
export const DEMO = (() => {
  try {
    const q = new URLSearchParams(location.search).get('demo')
    if (q !== null) localStorage.setItem('echinoai.demo', q === '0' ? '' : '1')
    return !!localStorage.getItem('echinoai.demo')
  } catch { return false }
})()

export function apiBase() {
  try { return localStorage.getItem(KEY) ?? (FROM_URL || DEFAULT) } catch { return FROM_URL || DEFAULT }
}
export function setApiBase(url) {
  try { url ? localStorage.setItem(KEY, url.replace(/\/+$/, '')) : localStorage.removeItem(KEY) } catch { /* private mode */ }
}

async function call(path, opts = {}) {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), opts.timeout || 60000)
  try {
    const r = await fetch(apiBase() + path, { ...opts, signal: ctrl.signal })
    const ct = r.headers.get('content-type') || ''
    const body = ct.includes('json') ? await r.json() : await r.text()
    if (!r.ok) {
      const msg = typeof body === 'object' ? (typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail || body)) : body
      throw new Error(msg || `Error ${r.status}`)
    }
    return body
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('The EchinoAI server took too long to answer.')
    if (e instanceof TypeError) throw new Error("Can't reach the EchinoAI server. Check the Pi is on, or the server address in Settings.")
    throw e
  } finally { clearTimeout(timer) }
}

const json = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  health: () => call('/api/health', { timeout: 6000 }),
  meta: () => call('/api/meta'),
  analyse: (b) => call('/api/analyse', json('POST', b)),
  image: (file, scanType) => {
    const f = new FormData(); f.append('file', file); f.append('scan_type', scanType)
    return call('/api/image', { method: 'POST', body: f, timeout: 120000 })
  },
  deviceReport: (file) => {
    const f = new FormData(); f.append('file', file)
    return call('/api/device_report', { method: 'POST', body: f, timeout: 60000 })
  },
  signoff: (b) => call('/api/signoff', json('POST', b), ),
  audit: () => call('/api/audit'),
  learning: () => call('/api/learning'),
  learningDemo: (n = 60) => call(`/api/learning/demo?n=${n}`, { method: 'POST' }),
  learningDemoStatus: () => call('/api/learning/demo'),
  rollback: () => call('/api/learning/rollback', { method: 'POST' }),
  monitorStart: (b) => call('/api/monitor/start', json('POST', b)),
  monitorDemo: (code, scenario) => call(`/api/monitor/${code}/demo?scenario=${encodeURIComponent(scenario)}`, { method: 'POST' }),
  monitor: (code) => call(`/api/monitor/${code}`),
  monitors: () => call('/api/monitor'),
}
