import { useEffect, useState } from 'react'
import { Panel } from '../components/bits'
import { get, post } from '../lib/api'
import { useLive } from '../lib/live'
import type { Evaluation, EvalRow } from '../lib/types'

const ONSET = 20
const METHODS = [
  { id: 'static', label: 'Fixed-limit alarm', sub: 'rings when one reading crosses a fixed line' },
  { id: 'rules', label: '+ knows what is normal', sub: 'expected values and broken-sensor checks' },
  { id: 'triangle', label: '+ fire ingredients', sub: 'heat, fuel and spark counted together' },
  { id: 'full', label: 'AGNI-Twin (+ pattern map)', sub: 'everything, including the learned pattern map' },
]
const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)

export function ReportPage() {
  const { meta } = useLive()
  const [ev, setEv] = useState<Evaluation | null>(null)
  const load = () => get<Evaluation>('/api/evaluation').then(setEv).catch(() => {})
  useEffect(() => { load() }, [])
  useEffect(() => {
    if (ev?.status !== 'running') return
    const id = window.setInterval(load, 1500)
    return () => window.clearInterval(id)
  }, [ev?.status])
  if (!meta) return null
  const res = ev?.result
  const m = res?.summary.methods
  const run = async () => { await post('/api/evaluation/run'); load() }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1>Report card</h1>
          <p className="muted mt-1 max-w-3xl">Every drill was played on 3 fresh random days the pattern map never practised on: {res ? `${res.summary.hazardRuns} fire-risk runs and ${res.summary.nonHazardRuns} should-stay-calm runs` : '…'}. Four alarm designs were scored on the same runs, each adding one idea.</p>
        </div>
        <button className="btn" disabled={ev?.status === 'running'} onClick={run}>
          {ev?.status === 'running' ? `Testing… ${Math.round((ev.progress ?? 0) * 100)}%` : 'Run the test again'}
        </button>
      </div>

      {!m ? <Panel><p className="muted">No results yet. Press “Run the test again” (takes about a minute).</p></Panel> : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat big={`${m.full.detected}/${res!.summary.hazardRuns}`} label="fire risks caught" note={`fixed-limit alarm: ${m.static.detected}/${res!.summary.hazardRuns}`} />
            <Stat big={`${m.full.meanDelay} min`} label="average time to first warning" note={`fixed-limit alarm: ${m.static.meanDelay} min`} />
            <Stat big={`${m.full.falseAlarms}`} label="false alarms" note={`fixed-limit alarm: ${m.static.falseAlarms}`} />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Bars title="Minutes until the first warning" hint="shorter is better" unit=" min"
              items={METHODS.map((x) => ({ ...x, v: m[x.id]?.meanDelay ?? 0 }))} />
            <Bars title="False alarms in the should-stay-calm drills" hint="fewer is better" unit=""
              items={METHODS.map((x) => ({ ...x, v: m[x.id]?.falseAlarms ?? 0 }))} />
          </div>

          <Panel title="Drill by drill" right={<span className="text-xs text-stone-400">average of 3 days · minutes after the fault began</span>} pad={false}>
            <div className="overflow-x-auto">
              <table className="tbl mt-2">
                <thead><tr><th>Drill</th><th className="num">Fixed alarm</th><th className="num">AGNI-Twin</th><th className="num">Earlier by</th><th className="num">Right cause</th></tr></thead>
                <tbody>
                  {group(res!.rows).map(({ id, rows }) => {
                    const sc = meta.scenarios.find((s) => s.id === id)
                    const hazard = rows[0].hazard
                    if (!hazard) {
                      const fs = rows.reduce((a, r) => a + r.falseStatic, 0)
                      const fo = rows.reduce((a, r) => a + r.variants.full.false, 0)
                      return (
                        <tr key={id}>
                          <td><div className="font-medium text-stone-800">{sc?.name ?? id}</div></td>
                          <td className="num">{fs ? <span className="text-red-700">{fs} false alarm{fs > 1 ? 's' : ''}</span> : 'calm'}</td>
                          <td className="num">{fo ? <span className="text-red-700">{fo} false alarm{fo > 1 ? 's' : ''}</span> : <span className="text-green-700">calm ✓</span>}</td>
                          <td /><td />
                        </tr>
                      )
                    }
                    const st = avg(rows.filter((r) => r.staticTick !== null).map((r) => r.staticTick! - ONSET))
                    const ours = avg(rows.filter((r) => r.variants.full.tick !== null).map((r) => r.variants.full.tick! - ONSET))
                    const ok = rows.filter((r) => r.variants.full.correct).length
                    return (
                      <tr key={id}>
                        <td><div className="font-medium text-stone-800">{sc?.name ?? id}</div></td>
                        <td className="num text-stone-500">{st === null ? 'missed' : st.toFixed(0)}</td>
                        <td className="num font-semibold">{ours === null ? 'missed' : ours.toFixed(0)}</td>
                        <td className="num">{st !== null && ours !== null ? <span className={st - ours > 0 ? 'text-green-700' : 'text-stone-500'}>{(st - ours).toFixed(0)} min</span> : '—'}</td>
                        <td className="num">{ok}/{rows.length}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
          <p className="text-xs text-stone-500">Be fair when presenting this: the pretend data centre, its limits and the pattern map's practice days all come from our own simulator. These numbers show the method works as designed; they are not a measurement of a real building.</p>
        </>
      )}
    </div>
  )
}

function group(rows: EvalRow[]) {
  const out: { id: string; rows: EvalRow[] }[] = []
  rows.forEach((r) => {
    const g = out.find((x) => x.id === r.scenario)
    if (g) g.rows.push(r); else out.push({ id: r.scenario, rows: [r] })
  })
  return out.sort((a, b) => Number(b.rows[0].hazard) - Number(a.rows[0].hazard))
}

function Stat({ big, label, note }: { big: string; label: string; note: string }) {
  return (
    <div className="panel p-5">
      <div className="text-3xl font-bold tracking-tight text-stone-900">{big}</div>
      <div className="mt-0.5 text-sm text-stone-600">{label}</div>
      <div className="mt-2 text-xs text-stone-400">{note}</div>
    </div>
  )
}

function Bars({ title, hint, items, unit }: { title: string; hint: string; unit: string; items: { id: string; label: string; sub: string; v: number }[] }) {
  const max = Math.max(1, ...items.map((i) => i.v))
  return (
    <Panel title={title} right={<span className="text-xs text-stone-400">{hint}</span>}>
      <ul className="space-y-3">
        {items.map((i) => (
          <li key={i.id}>
            <div className="flex items-baseline justify-between gap-2 text-sm">
              <span className={i.id === 'full' ? 'font-semibold text-stone-900' : 'text-stone-700'}>{i.label}</span>
              <span className="tabular-nums font-semibold text-stone-900">{i.v}{unit}</span>
            </div>
            <div className="mt-1 h-3 rounded-full bg-stone-100">
              <div className="h-3 rounded-full" style={{ width: `${Math.max(1.5, (i.v / max) * 100)}%`, background: i.id === 'full' ? '#f26b1d' : '#a8a29e' }} />
            </div>
            <div className="mt-0.5 text-[11px] text-stone-400">{i.sub}</div>
          </li>
        ))}
      </ul>
    </Panel>
  )
}
