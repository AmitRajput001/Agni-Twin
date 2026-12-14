import { useNavigate } from 'react-router-dom'
import { Panel, Ring, SevIcon, Spark, Status } from '../components/bits'
import { INGREDIENT, SEV } from '../lib/format'
import { useLive } from '../lib/live'

export function LivePage() {
  const { state, story, zoneName } = useLive()
  const nav = useNavigate()
  if (!state) return null
  const active = state.alerts.filter((a) => a.active)
  const top = active[0]
  const level = state.site.severity
  const lead = state.leadTime
  const s = SEV[level]

  return (
    <div className="space-y-5">
      {/* Headline banner */}
      <section className={`rounded-2xl border ${s.border} p-5`} style={{ background: s.soft }}>
        <div className="flex flex-wrap items-start gap-4">
          <SevIcon level={level} size={34} />
          <div className="min-w-0 flex-1">
            {level === 0 || !top ? (
              <>
                <h1>All six rooms look safe</h1>
                <p className="mt-1 text-stone-600">
                  {active.length ? `${active.length} small note${active.length > 1 ? 's' : ''}: ${active.map((a) => `${a.name} (${zoneName(a.zone)})`).join(', ')}.` : 'Every sensor is close to what it should read right now.'}
                </p>
              </>
            ) : (
              <>
                <div className={`eyebrow ${s.text}`}>{s.name} · {zoneName(top.zone)}</div>
                <h1 className="mt-0.5">{top.name}</h1>
                <p className="mt-1 text-stone-700">
                  {top.eta ? <>At the current trend, <b>{top.eta.name}</b> crosses its own {top.eta.toLevel} line in about <b>{top.eta.minutes} min</b>. </> : null}
                  Open for {top.ageMin} min.{' '}
                  <button className="font-semibold text-agni-600 underline-offset-2 hover:underline" onClick={() => nav(`/rooms?room=${top.zone}`)}>See why and what to do →</button>
                </p>
              </>
            )}
          </div>
          {state.scenario.hazard && (
            <div className="rounded-xl bg-white/70 px-4 py-3 text-sm">
              <div className="eyebrow">Compared with a fixed-limit alarm</div>
              {lead.ours === null ? <div className="mt-1 text-stone-600">Nothing raised yet</div>
                : lead.aheadOfStatic !== null ? <div className="mt-1"><span className="text-2xl font-bold text-stone-900">{lead.aheadOfStatic}</span> <span className="text-stone-600">min earlier</span></div>
                  : <div className="mt-1 text-stone-700">The fixed alarm <b>hasn’t noticed yet</b>; the twin warned at {lead.oursClock}</div>}
            </div>
          )}
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-3">
        {/* Room cards */}
        <div className="grid gap-4 sm:grid-cols-2 lg:col-span-2">
          {state.zones.map((z) => {
            const zAlerts = active.filter((a) => a.zone === z.id)
            const hist = story?.risk[z.id] ?? []
            return (
              <button key={z.id} onClick={() => nav(`/rooms?room=${z.id}`)}
                className="panel group p-4 text-left transition hover:-translate-y-0.5 hover:border-stone-300">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold text-stone-900">{z.name}</div>
                    <div className="mt-1"><Status level={z.severity} /></div>
                  </div>
                  <div className="text-center">
                    <Ring value={z.fti} level={z.severity} size={54} label="fire risk" />
                    <div className="text-[10px] uppercase tracking-wide text-stone-400">fire risk</div>
                  </div>
                </div>
                <div className="mt-3 flex gap-2">
                  {(['H', 'F', 'I'] as const).map((k) => {
                    const v = z.tri[k]
                    return (
                      <div key={k} className="flex-1" title={`${INGREDIENT[k].name}: ${INGREDIENT[k].hint}`}>
                        <div className="text-[10px] font-semibold uppercase tracking-wide text-stone-400">{INGREDIENT[k].name}</div>
                        <div className="mt-0.5 h-1.5 rounded-full bg-stone-100">
                          <div className="h-1.5 rounded-full" style={{ width: `${Math.max(3, v * 100)}%`, background: v >= 0.6 ? SEV[3].color : v >= 0.3 ? SEV[2].color : v >= 0.12 ? SEV[1].color : '#a8a29e' }} />
                        </div>
                      </div>
                    )
                  })}
                </div>
                <div className="mt-3 flex items-end justify-between gap-2">
                  <div className="min-w-0 truncate text-sm text-stone-600">{zAlerts.length ? zAlerts.map((a) => a.name).join(' · ') : 'Nothing unusual'}</div>
                  <Spark data={hist.slice(-60)} max={100} color={SEV[z.severity].color} w={90} h={24} />
                </div>
              </button>
            )
          })}
        </div>

        {/* Event timeline */}
        <Panel title="What happened" right={<span className="text-xs text-stone-400">newest first</span>}>
          {!story || story.events.length === 0 ? (
            <p className="muted text-sm">Nothing has happened yet. Press play in the bar at the bottom, or pick a drill.</p>
          ) : (
            <ol className="relative ml-1.5 border-l border-line">
              {story.events.slice(0, 14).map((e, i) => (
                <li key={i} className="mb-3 ml-4">
                  <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full ring-2 ring-white"
                    style={{ background: e.kind === 'drill' ? '#a8a29e' : e.kind === 'clear' ? SEV[0].color : SEV[e.severity].color }} />
                  <div className="text-xs tabular-nums text-stone-400">{e.clock}</div>
                  <div className={`text-sm ${e.kind === 'drill' ? 'italic text-stone-500' : 'text-stone-800'}`}>{e.text}</div>
                </li>
              ))}
            </ol>
          )}
        </Panel>
      </div>
    </div>
  )
}
