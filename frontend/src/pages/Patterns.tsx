import { useEffect, useState } from 'react'
import { Panel, SevIcon } from '../components/bits'
import { get } from '../lib/api'
import { PATTERN_COLOR } from '../lib/format'
import { useLive } from '../lib/live'
import type { SomView } from '../lib/types'

const C = 30 // cell size

export function PatternsPage() {
  const { meta, state, sensor } = useLive()
  const [room, setRoom] = useState(() => state?.scenario.zones[0] ?? 'UPS')
  const [view, setView] = useState<SomView | null>(null)
  useEffect(() => { get<SomView>(`/api/som/${room}`).then(setView).catch(() => {}) }, [room, state?.tick, state?.scenario.id, state?.seed])
  if (!meta || !state) return null
  const name = (id: string | null) => (!id ? 'Not enough examples' : id === 'normal' ? 'Normal operation' : meta.issues.find((i) => i.id === id)?.name ?? id)
  const z = state.zones.find((x) => x.id === room)!

  // centre of each pattern region, for writing its name on the map
  const regions: { id: string; x: number; y: number; n: number }[] = []
  if (view) {
    const acc = new Map<string, { x: number; y: number; n: number }>()
    view.labels.forEach((col, i) => col.forEach((lab, j) => {
      if (!lab) return
      const a = acc.get(lab) ?? { x: 0, y: 0, n: 0 }
      a.x += i; a.y += j; a.n += 1; acc.set(lab, a)
    }))
    acc.forEach((a, id) => regions.push({ id, x: a.x / a.n, y: a.y / a.n, n: a.n }))
  }
  const cur = view?.current
  const fam = cur ? Math.max(0, Math.min(100, Math.round(100 * (1 - cur.qe / (2 * cur.qeThreshold))))) : null
  const W = view ? view.rows * C : 0
  const H = view ? view.cols * C : 0

  return (
    <div className="space-y-5">
      <div>
        <h1>Pattern map</h1>
        <p className="muted mt-1 max-w-3xl">Each room has its own map of 144 squares. While learning, similar situations were placed close together, and each area is named after what it learned there. The dark ring shows where the room is <i>right now</i>; the dots show where it has been over the last 40 minutes.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {state.zones.map((x) => (
          <button key={x.id} onClick={() => setRoom(x.id)}
            className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-medium ${x.id === room ? 'border-stone-900 bg-stone-900 text-white' : 'border-line bg-white text-stone-700 hover:border-stone-400'}`}>
            <SevIcon level={x.severity} /> {x.name}
          </button>
        ))}
      </div>

      {view && (
        <div className="grid gap-5 lg:grid-cols-3">
          <Panel className="lg:col-span-2" title={`${z.name} · 12 × 12 map`}>
            <svg viewBox={`-4 -4 ${W + 8} ${H + 8}`} className="mx-auto w-full max-w-xl">
              {view.labels.map((col, i) => col.map((lab, j) => (
                <rect key={`${i}-${j}`} x={i * C + 1} y={j * C + 1} width={C - 2} height={C - 2} rx={5}
                  fill={lab ? PATTERN_COLOR[lab] ?? '#eee' : '#ffffff'} stroke={lab ? 'none' : '#e7e5e4'} strokeDasharray={lab ? undefined : '2 2'}>
                  <title>{`${name(lab)} · learned from ${view.hits[i][j]} examples`}</title>
                </rect>
              )))}
              {view.trail.length > 1 && (
                <polyline fill="none" stroke="#44403c" strokeOpacity={0.35} strokeWidth={1.5}
                  points={view.trail.map((p) => `${p.bmu[0] * C + C / 2},${p.bmu[1] * C + C / 2}`).join(' ')} />
              )}
              {view.trail.map((p, k) => <circle key={k} cx={p.bmu[0] * C + C / 2} cy={p.bmu[1] * C + C / 2} r={2.6} fill="#44403c" fillOpacity={0.15 + (0.6 * k) / view.trail.length} />)}
              {regions.filter((r) => r.n >= 4).map((r) => (
                <text key={r.id} x={r.x * C + C / 2} y={r.y * C + C / 2 + 4} textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#44403c"
                  style={{ paintOrder: 'stroke', stroke: 'rgba(255,255,255,.85)', strokeWidth: 3 }}>{r.id === 'normal' ? 'normal' : r.id}</text>
              ))}
              {cur && (
                <g>
                  <circle cx={cur.bmu[0] * C + C / 2} cy={cur.bmu[1] * C + C / 2} r={9} fill="none" stroke="#1c1917" strokeWidth={2.5} className="ping-soft" />
                  <circle cx={cur.bmu[0] * C + C / 2} cy={cur.bmu[1] * C + C / 2} r={9} fill="none" stroke="#1c1917" strokeWidth={3} />
                </g>
              )}
            </svg>
          </Panel>

          <div className="space-y-5">
            <Panel title="Right now">
              <div className="text-sm text-stone-500">This room looks like</div>
              <div className="text-lg font-semibold text-stone-900">{cur ? name(cur.label) : '—'}</div>
              {fam !== null && (
                <div className="mt-3">
                  <div className="flex justify-between text-sm"><span>How familiar is this?</span><b>{fam}%</b></div>
                  <div className="mt-1 h-2 rounded-full bg-stone-100"><div className="h-2 rounded-full bg-stone-800" style={{ width: `${fam}%` }} /></div>
                  <div className="mt-1 text-xs text-stone-400">{cur!.unfamiliar ? 'Unusual: unlike anything the map learned.' : 'Below 50% means the map has never seen anything like it.'}</div>
                </div>
              )}
              {cur && cur.contrib.length > 0 && (
                <>
                  <div className="eyebrow mt-4">Biggest differences from normal</div>
                  <ul className="mt-1.5 space-y-1.5">
                    {cur.contrib.slice(0, 5).map((c) => (
                      <li key={c.sensor} className="text-sm">
                        <div className="flex justify-between gap-2"><span className="truncate text-stone-700">{sensor(c.sensor)?.name ?? c.sensor}</span><span className="tabular-nums text-stone-500">{c.z > 0 ? '+' : ''}{c.z.toFixed(1)}</span></div>
                        <div className="h-1 rounded-full bg-stone-100"><div className="h-1 rounded-full bg-agni-500" style={{ width: `${Math.min(100, Math.abs(c.z) * 8)}%` }} /></div>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Panel>
            <Panel title="Areas on this map">
              <ul className="space-y-1.5 text-sm">
                {regions.sort((a, b) => b.n - a.n).map((r) => (
                  <li key={r.id} className="flex items-center gap-2">
                    <span className="h-3.5 w-3.5 shrink-0 rounded" style={{ background: PATTERN_COLOR[r.id] ?? '#eee' }} />
                    <span className="flex-1 text-stone-700">{name(r.id)} {r.id !== 'normal' && <span className="text-xs text-stone-400">({r.id})</span>}</span>
                    <span className="text-xs tabular-nums text-stone-400">{r.n}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          </div>
        </div>
      )}
    </div>
  )
}
