import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Panel, SevIcon, Spark, Status } from '../components/bits'
import { get } from '../lib/api'
import { INGREDIENT, SEV, TIER, fmtVal } from '../lib/format'
import { useLive } from '../lib/live'
import type { Alert, Series, SensorMeta } from '../lib/types'

export function RoomsPage() {
  const { meta, state, sensor } = useLive()
  const [params, setParams] = useSearchParams()
  const room = params.get('room') ?? state?.zones.find((z) => z.severity === state.site.severity)?.id ?? 'HA'
  const [series, setSeries] = useState<Series | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const ids = (meta?.sensors ?? []).filter((s) => s.zone === room).map((s) => s.id)
  const key = `${room}-${state?.scenario.id}-${state?.seed}-${state?.tick}`
  useEffect(() => {
    if (!ids.length) return
    get<Series>(`/api/series?sensors=${ids.join(',')}&window=90`).then(setSeries).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, meta])
  if (!meta || !state) return null
  const z = state.zones.find((x) => x.id === room)!
  const alerts = state.alerts.filter((a) => a.zone === room && a.active)
  const cleared = state.alerts.filter((a) => a.zone === room && !a.active).slice(0, 3)
  const sensors = meta.sensors.filter((s) => s.zone === room)
  const triCount = (['H', 'F', 'I'] as const).filter((k) => z.tri[k] >= 0.3).length

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {state.zones.map((x) => (
          <button key={x.id} onClick={() => { setParams({ room: x.id }); setOpen(null) }}
            className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-medium transition ${x.id === room ? 'border-stone-900 bg-stone-900 text-white' : 'border-line bg-white text-stone-700 hover:border-stone-400'}`}>
            <SevIcon level={x.severity} /> {x.name}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <h1>{z.name}</h1>
        <Status level={z.severity} big />
        <span className="muted text-sm">{meta.zones.find((x) => x.id === room)?.description}</span>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {alerts.length === 0 ? (
            <Panel>
              <div className="flex items-center gap-3">
                <SevIcon level={0} size={26} />
                <div>
                  <div className="font-semibold text-stone-900">Nothing wrong in this room</div>
                  <div className="text-sm text-stone-500">Every working sensor is close to what it should read right now.{cleared.length ? ` Recently cleared: ${cleared.map((a) => a.name).join(', ')}.` : ''}</div>
                </div>
              </div>
            </Panel>
          ) : alerts.map((a) => <AlertCard key={a.key} a={a} />)}

          <Panel title="Sensors in this room" right={<span className="text-xs text-stone-400">last 90 min · dashed = what it should read</span>} pad={false}>
            <table className="tbl mt-2">
              <thead><tr><th>Sensor</th><th className="num">Now</th><th className="num">Should be</th><th>Status</th><th className="hidden sm:table-cell">Trend</th></tr></thead>
              <tbody>
                {sensors.map((m) => {
                  const now = state.sensors.find((s) => s.id === m.id)
                  if (!now) return null
                  const ser = series?.series[m.id]
                  const bad = now.health !== 'ok'
                  return [
                    <tr key={m.id} className="cursor-pointer hover:bg-stone-50" onClick={() => setOpen(open === m.id ? null : m.id)}>
                      <td>
                        <div className="font-medium text-stone-800">{m.name}</div>
                        {m.role && <div className="text-[11px] text-stone-400">{INGREDIENT[m.role].name} ingredient</div>}
                      </td>
                      <td className="num font-semibold">{fmtVal(now.value, m.unit, m.binary)}</td>
                      <td className="num text-stone-500">{m.loadAware ? fmtVal(now.expected, m.unit, m.binary) : '—'}</td>
                      <td>{bad ? <span className="pill border border-stone-300 bg-stone-100 text-stone-700">Broken ({now.health})</span> : <Status level={now.level} />}</td>
                      <td className="hidden sm:table-cell">{ser && !m.binary && <Spark data={ser.value} normal={m.loadAware ? ser.expected : undefined} color={SEV[now.level].color} w={110} h={26} ref0={watchLine(m, now.expected)} />}</td>
                    </tr>,
                    open === m.id && ser ? <tr key={m.id + '-c'}><td colSpan={5} className="bg-stone-50"><BigChart m={m} s={series!} /></td></tr> : null,
                  ]
                })}
              </tbody>
            </table>
            <p className="px-5 pb-4 pt-2 text-xs text-stone-400">Click a sensor to see its chart.</p>
          </Panel>
        </div>

        <div className="space-y-5">
          <Panel title="Fire ingredients">
            <p className="mb-3 text-sm text-stone-600">
              {triCount === 0 ? 'No ingredient is worrying.' : triCount === 1 ? 'One ingredient is worrying. On its own this does not raise the level.' : triCount === 2 ? 'Two ingredients together: this is enough for a Warning.' : 'All three ingredients are present: Danger.'}
            </p>
            <div className="space-y-3">
              {(['H', 'F', 'I'] as const).map((k) => {
                const v = z.tri[k]
                const src = z.triSource[k] ? sensor(z.triSource[k]!)?.name : null
                return (
                  <div key={k}>
                    <div className="flex justify-between text-sm"><span className="font-semibold text-stone-800">{INGREDIENT[k].name}</span><span className="tabular-nums text-stone-500">{Math.round(v * 100)}%</span></div>
                    <div className="mt-1 h-2 rounded-full bg-stone-100">
                      <div className="h-2 rounded-full" style={{ width: `${Math.max(2, v * 100)}%`, background: v >= 0.6 ? SEV[3].color : v >= 0.3 ? SEV[2].color : v >= 0.12 ? SEV[1].color : '#a8a29e' }} />
                    </div>
                    <div className="mt-0.5 text-xs text-stone-400">{v >= 0.05 && src ? `strongest sign: ${src}` : INGREDIENT[k].hint}</div>
                  </div>
                )
              })}
            </div>
            <div className="mt-4 rounded-xl bg-stone-50 px-3 py-2 text-sm">Fire risk score: <b>{Math.round(z.fti)}</b> / 100</div>
          </Panel>

          {z.som && (
            <Panel title="Pattern match">
              <div className="text-sm text-stone-600">The pattern map says this room looks like:</div>
              <div className="mt-1 text-lg font-semibold text-stone-900">{z.som.label === 'normal' || !z.som.label ? 'Normal operation' : meta.issues.find((i) => i.id === z.som!.label)?.name ?? z.som.label}</div>
              <div className="mt-2 text-xs text-stone-500">Familiarity: {Math.max(0, Math.round(100 - (z.som.qe / z.som.qeThreshold) * 50))}% {z.som.unfamiliar && <b className="text-orange-700">· unusual pattern</b>}</div>
            </Panel>
          )}

          {z.readiness.length > 0 && (
            <Panel title="Fire-safety equipment">
              <ul className="space-y-2 text-sm">
                {z.readiness.map((r) => (
                  <li key={r.sensor} className="flex items-center justify-between gap-2">
                    <span className="text-stone-700">{r.name}</span>
                    <span className="flex items-center gap-1.5 tabular-nums text-stone-500">{fmtVal(r.value, r.unit, r.unit === 'on/off')} <SevIcon level={r.level} /></span>
                  </li>
                ))}
              </ul>
            </Panel>
          )}

          {z.notes.length > 0 && (
            <Panel title="Notes">
              <ul className="list-disc space-y-1 pl-4 text-sm text-stone-600">{z.notes.map((n) => <li key={n}>{n}</li>)}</ul>
            </Panel>
          )}
        </div>
      </div>
    </div>
  )
}

function AlertCard({ a }: { a: Alert }) {
  const { meta } = useLive()
  const groups = ['now', 'ask', 'expert', 'never'].map((t) => ({ t, items: a.actions.filter((x) => x.tier === t) })).filter((g) => g.items.length)
  const label = a.source === 'som' ? 'spotted by the pattern map' : a.source === 'som+rules' ? 'pattern map and sensor limits agree' : a.source === 'health' ? 'sensor self-check' : 'sensor limits'
  return (
    <section className="panel overflow-hidden" style={{ borderLeft: `5px solid ${SEV[a.severity].color}` }}>
      <div className="p-5">
        <div className="flex flex-wrap items-center gap-2">
          <Status level={a.severity} />
          <span className="text-xs text-stone-400">open {a.ageMin} min · {label}</span>
        </div>
        <h2 className="mt-2 !text-lg">{a.name}</h2>
        {a.eta && <p className="mt-1 text-sm text-stone-700">At the current trend, <b>{a.eta.name}</b> crosses its own {a.eta.toLevel} line in about <b>{a.eta.minutes} min</b>.</p>}

        {a.evidence.length > 0 && (
          <>
            <div className="eyebrow mt-4">Why we think so</div>
            <ul className="mt-1.5 space-y-1.5">
              {a.evidence.slice(0, 6).map((e) => (
                <li key={e.sensor} className="flex items-start gap-2 text-sm">
                  <span className="mt-1"><SevIcon level={e.level} size={11} /></span>
                  <span><b className="text-stone-800">{e.name}</b> is {fmtVal(e.value, e.unit)}{e.loadAware ? <span className="text-stone-500">, but should be about {fmtVal(e.expected, e.unit)}</span> : null}</span>
                </li>
              ))}
            </ul>
          </>
        )}

        <div className="eyebrow mt-4">What to do</div>
        <div className="mt-1.5 grid gap-2 sm:grid-cols-2">
          {groups.map((g) => (
            <div key={g.t} className="rounded-xl border border-line p-3">
              <span className={`pill ${TIER[g.t]?.cls ?? ''}`}>{TIER[g.t]?.label ?? g.t}</span>
              <ul className="mt-2 space-y-1 text-sm text-stone-700">{g.items.map((x) => <li key={x.text}>• {x.text}</li>)}</ul>
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-stone-400">Shown as advice only. Fire group: {meta?.issues.find((i) => i.id === a.issue)?.factor}.</p>
      </div>
    </section>
  )
}

function watchLine(m: SensorMeta, expected: number): number | undefined {
  if (m.loadAware && m.resid) return expected + m.resid[0]
  if (m.hi[0] !== null && m.hi[0] !== undefined) return m.hi[0]
  if (m.lo[0] !== null && m.lo[0] !== undefined) return m.lo[0]
  return undefined
}

function BigChart({ m, s }: { m: SensorMeta; s: Series }) {
  const d = s.series[m.id]
  const warn = m.loadAware && m.resid ? m.resid[1] : null
  const rows = s.clock.map((c, i) => ({ c, v: d.value[i], e: m.loadAware ? d.expected[i] : undefined, w: warn !== null ? d.expected[i] + warn : undefined }))
  const danger = m.hi[2] ?? null
  return (
    <div className="h-56 px-2 py-3">
      <ResponsiveContainer>
        <LineChart data={rows} margin={{ top: 6, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#eeeae3" vertical={false} />
          <XAxis dataKey="c" tick={{ fontSize: 11, fill: '#78716c' }} interval="preserveStartEnd" minTickGap={40} />
          <YAxis tick={{ fontSize: 11, fill: '#78716c' }} width={48} domain={['auto', 'auto']} />
          <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid #e6e1d6', fontSize: 12 }} formatter={(v: number) => fmtVal(v, m.unit)} />
          {danger !== null && <ReferenceLine y={danger} stroke={SEV[3].color} strokeDasharray="4 4" label={{ value: 'Danger limit', position: 'insideTopRight', fontSize: 10, fill: SEV[3].color }} />}
          {m.loadAware && <Line type="monotone" dataKey="e" name="Should be" stroke="#a8a29e" strokeDasharray="4 3" dot={false} isAnimationActive={false} />}
          {warn !== null && <Line type="monotone" dataKey="w" name="Warning line" stroke={SEV[2].color} strokeOpacity={0.5} strokeWidth={1} dot={false} isAnimationActive={false} />}
          <Line type="monotone" dataKey="v" name="Measured" stroke="#1c1917" strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
