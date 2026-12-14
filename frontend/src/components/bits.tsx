import type { ReactNode } from 'react'
import { SEV } from '../lib/format'

/** Small status shapes so the level is never shown by colour alone. */
export function SevIcon({ level, size = 12 }: { level: number; size?: number }) {
  const c = SEV[level].color
  const s = size
  if (level === 0) return <svg width={s} height={s} viewBox="0 0 12 12"><circle cx="6" cy="6" r="5.5" fill={c} /><path d="M3.4 6.2l1.8 1.8 3.5-3.6" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" /></svg>
  if (level === 1) return <svg width={s} height={s} viewBox="0 0 12 12"><circle cx="6" cy="6" r="5.5" fill={c} /><rect x="5.2" y="2.6" width="1.6" height="4.4" rx=".8" fill="white" /><circle cx="6" cy="8.8" r=".9" fill="white" /></svg>
  if (level === 2) return <svg width={s} height={s} viewBox="0 0 12 12"><path d="M6 .6l5.6 10.2H.4z" fill={c} /><rect x="5.25" y="4" width="1.5" height="3.6" rx=".75" fill="white" /><circle cx="6" cy="9.1" r=".85" fill="white" /></svg>
  return <svg width={s} height={s} viewBox="0 0 12 12"><path d="M3.5.5h5l3 3v5l-3 3h-5l-3-3v-5z" fill={c} /><rect x="5.25" y="2.6" width="1.5" height="4.4" rx=".75" fill="white" /><circle cx="6" cy="9" r=".9" fill="white" /></svg>
}

export function Status({ level, big = false }: { level: number; big?: boolean }) {
  const s = SEV[level]
  return (
    <span className={`pill border ${s.bg} ${s.text} ${s.border} ${big ? 'px-3 py-1 text-sm' : ''}`}>
      <SevIcon level={level} size={big ? 14 : 12} />{s.name}
    </span>
  )
}

/** 0-100 ring gauge. */
export function Ring({ value, level, size = 56, label }: { value: number; level: number; size?: number; label?: string }) {
  const r = size / 2 - 5
  const c = 2 * Math.PI * r
  const v = Math.max(0, Math.min(100, value))
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-label={`${label ?? 'risk'} ${Math.round(v)} of 100`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#f0ece4" strokeWidth="6" />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={SEV[level].color} strokeWidth="6" strokeLinecap="round"
        strokeDasharray={`${(c * v) / 100} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="52%" textAnchor="middle" dominantBaseline="middle" fontSize={size * 0.28} fontWeight="700" fill="#1c1917">{Math.round(v)}</text>
    </svg>
  )
}

/** Tiny line chart with no axes. Optional dashed "normal" line. */
/** ref0 (e.g. the Watch line) is kept inside the scale so ordinary noise looks flat and a real rise stands out. */
export function Spark({ data, normal, color = '#78716c', w = 120, h = 30, max, ref0 }: { data: number[]; normal?: number[]; color?: string; w?: number; h?: number; max?: number; ref0?: number }) {
  if (data.length < 2) return <svg width={w} height={h} />
  const all = [...data, ...(normal ?? []), ...(ref0 !== undefined && Number.isFinite(ref0) ? [ref0] : [])]
  const hi = max ?? Math.max(...all)
  const lo = max !== undefined ? 0 : Math.min(...all)
  const span = hi - lo || 1
  const pts = (arr: number[]) => arr.map((v, i) => `${((i / (arr.length - 1)) * (w - 2) + 1).toFixed(1)},${(h - 2 - ((v - lo) / span) * (h - 4)).toFixed(1)}`).join(' ')
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="overflow-visible">
      {normal && <polyline points={pts(normal)} fill="none" stroke="#a8a29e" strokeWidth="1.2" strokeDasharray="3 3" />}
      <polyline points={pts(data)} fill="none" stroke={color} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

export function Panel({ title, right, children, className = '', pad = true }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`panel ${className}`}>
      {(title || right) && (
        <div className="flex items-center justify-between gap-3 px-5 pt-4">
          {title && <h2>{title}</h2>}
          {right}
        </div>
      )}
      <div className={pad ? 'panel-pad' : ''}>{children}</div>
    </section>
  )
}

export function Seg<T extends string>({ value, options, onChange }: { value: T; options: { id: T; label: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div className="seg">
      {options.map((o) => <button key={o.id} className={o.id === value ? 'on' : ''} onClick={() => onChange(o.id)}>{o.label}</button>)}
    </div>
  )
}

export function Flame({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <circle cx="16" cy="16" r="15" fill="#f26b1d" />
      <path d="M16 7c1.5 4 5.5 5.5 5.5 10.5a5.5 5.5 0 01-11 0c0-2.4 1.5-4 2.4-4.8 0 2.4 1.6 3.2 1.6 3.2 0-4 1.5-6.4 1.5-8.9z" fill="white" />
    </svg>
  )
}
