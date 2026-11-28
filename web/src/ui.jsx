import React, { useEffect, useRef, useState } from 'react'

export const STATUS = {
  'CONFIDENT': { col: 'var(--ok)', bg: 'var(--ok-bg)', label: 'Confident', icon: '✓' },
  'NEEDS EXPERT REVIEW': { col: 'var(--warn)', bg: 'var(--warn-bg)', label: 'Needs expert review', icon: '⚠︎' },
  'INSUFFICIENT DATA': { col: 'var(--bad)', bg: 'var(--bad-bg)', label: 'Insufficient data', icon: '○' },
}
export const PHASE_COLOR = { active: 'var(--active)', transitional: 'var(--transitional)', inactive: 'var(--inactive)', undetermined: 'var(--undetermined)' }
export const LEVEL = {
  GREEN: { col: 'var(--ok)', bg: 'var(--ok-bg)', label: 'Normal', icon: '✓' },
  AMBER: { col: 'var(--warn)', bg: 'var(--warn-bg)', label: 'Watch closely', icon: '⚠︎' },
  RED: { col: '#fff', bg: 'var(--bad)', label: 'Alert', icon: '!' },
  WAITING: { col: 'var(--muted)', bg: '#EFE9DF', label: 'Waiting for readings', icon: '○' },
}
export const pct = (x, d = 0) => (x == null ? '–' : `${(x * 100).toFixed(d)}%`)

export function Logo({ size = 34 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 34 34" aria-hidden="true" focusable="false">
      <circle cx="17" cy="17" r="17" fill="#E2B23E" />
      <circle cx="17" cy="17" r="10.5" fill="none" stroke="#1E3A2B" strokeWidth="2.2" />
      <circle cx="14" cy="16" r="3.2" fill="#1E3A2B" />
      <circle cx="20.5" cy="14.5" r="2.6" fill="#1E3A2B" opacity=".8" />
      <circle cx="19" cy="21" r="2.3" fill="#1E3A2B" opacity=".65" />
    </svg>
  )
}

export function Rings() {
  return (
    <svg className="rings" width="320" height="320" viewBox="0 0 320 320" aria-hidden="true" focusable="false">
      <g fill="none" stroke="#F6EFE4" strokeWidth="2"><circle cx="160" cy="160" r="150" /><circle cx="160" cy="160" r="110" /><circle cx="160" cy="160" r="70" /></g>
    </svg>
  )
}

export function Card({ title, children, className = '', ...rest }) {
  return (
    <section className={`card ${className}`} {...rest}>
      {title && <h3>{title}</h3>}
      {children}
    </section>
  )
}

export function Pill({ map, value }) {
  const s = map[value] || map.WAITING || {}
  return (
    <span className="status" role="status" style={{ background: s.bg, color: s.col }}>
      <span aria-hidden="true">{s.icon}</span>{s.label || value}
    </span>
  )
}

export function Bars({ probs, top, highlight = [] }) {
  return Object.entries(probs).map(([s, p]) => {
    const fill = s === top ? 'var(--mustard)' : highlight.includes(s) ? 'var(--green)' : '#C9BFAE'
    return (
      <div className="bar" key={s}>
        <span style={{ fontWeight: highlight.includes(s) ? 700 : 500 }}>{s}</span>
        <div className="t" role="img" aria-label={`${s} ${pct(p)}`}><div className="f" style={{ width: `${Math.max(2, p * 100)}%`, background: fill }} /></div>
        <span className="p">{pct(p)}</span>
      </div>
    )
  })
}

export function Spinner({ label = 'Working' }) {
  return <span className="spin" role="status" aria-label={label} />
}

export function Stat({ value, children }) {
  return <div className="stat"><b>{value}</b><span>{children}</span></div>
}

/** Small dependency-free line chart. series = [{name, color, values:[number|null], dash}] */
export function LineChart({ series, height = 200, yMin, yMax, labels = [], unit = '', title }) {
  const box = useRef(null)
  const [W, setW] = useState(600)
  useEffect(() => {
    if (!box.current || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, Math.round(e.contentRect.width))))
    ro.observe(box.current); return () => ro.disconnect()
  }, [])
  const H = height, P = { l: 42, r: 10, t: 12, b: 26 }
  const all = series.flatMap(s => s.values.filter(v => v != null))
  if (!all.length) return <div className="fine" ref={box}>No data yet.</div>
  const lo = yMin ?? Math.floor(Math.min(...all) - 1), hi = yMax ?? Math.ceil(Math.max(...all) + 1)
  const n = Math.max(...series.map(s => s.values.length))
  const x = i => P.l + (n <= 1 ? 0 : (i / (n - 1)) * (W - P.l - P.r))
  const y = v => P.t + (1 - (v - lo) / (hi - lo || 1)) * (H - P.t - P.b)
  const ticks = [lo, (lo + hi) / 2, hi]
  const path = vals => {
    let d = '', pen = false
    vals.forEach((v, i) => { if (v == null) { pen = false; return } d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true })
    return d
  }
  return (
    <figure style={{ margin: 0 }} ref={box}>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title || series.map(s => s.name).join(', ')}>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke="#E4D8C3" strokeDasharray="3 4" />
            <text x={P.l - 6} y={y(t) + 4} textAnchor="end" fontSize="12" fill="#5E6B62">{Number.isInteger(t) ? t : t.toFixed(1)}{unit}</text>
          </g>
        ))}
        {labels.length > 1 && [0, labels.length - 1].map(i => (
          <text key={i} x={x(i)} y={H - 6} textAnchor={i ? 'end' : 'start'} fontSize="12" fill="#5E6B62">{labels[i]}</text>
        ))}
        {series.map(s => <path key={s.name} d={path(s.values)} fill="none" stroke={s.color} strokeWidth={s.width || 2.4}
          strokeDasharray={s.dash ? '6 5' : undefined} strokeLinejoin="round" strokeLinecap="round" />)}
      </svg>
      <figcaption className="legend" style={{ marginTop: '.3rem' }}>
        {series.map(s => (
          <span key={s.name}><svg width="22" height="8" aria-hidden="true"><line x1="0" x2="22" y1="4" y2="4" stroke={s.color} strokeWidth="3" strokeDasharray={s.dash ? '5 4' : undefined} /></svg> {s.name}</span>
        ))}
      </figcaption>
    </figure>
  )
}
