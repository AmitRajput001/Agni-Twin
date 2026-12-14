import { useState, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { SEV } from '../lib/format'
import { useLive } from '../lib/live'
import { Flame, SevIcon } from './bits'

const NAV = [
  { to: '/', label: 'Live' },
  { to: '/rooms', label: 'Rooms' },
  { to: '/patterns', label: 'Pattern map' },
  { to: '/report', label: 'Report card' },
]

export function Shell({ children }: { children: ReactNode }) {
  const { state, error } = useLive()
  const [drills, setDrills] = useState(false)
  const [help, setHelp] = useState(false)
  return (
    <div className="min-h-screen pb-28">
      <header className="sticky top-0 z-30 border-b border-line bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <Flame />
            <div className="leading-tight">
              <div className="text-[17px] font-bold tracking-tight text-stone-900">AGNI-Twin</div>
              <div className="text-[11px] text-stone-500">fire-risk twin for a data centre</div>
            </div>
          </div>
          <nav className="flex flex-1 flex-wrap gap-1">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end className={({ isActive }) =>
                `rounded-full px-3.5 py-1.5 text-sm font-medium no-underline transition ${isActive ? 'bg-stone-900 text-white hover:text-white' : 'text-stone-600 hover:bg-stone-100 hover:text-stone-900'}`}>
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <button className="btn btn-fire" onClick={() => setDrills(true)}>Run a drill</button>
            <button className="btn h-8 w-8 !px-0" title="How it works" onClick={() => setHelp(true)}>?</button>
          </div>
        </div>
      </header>
      {error && <div className="mx-auto mt-4 max-w-7xl px-5"><div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-red-800">{error}</div></div>}
      <main className="mx-auto max-w-7xl px-5 py-6">{state ? children : <div className="muted py-20 text-center">Connecting to the twin…</div>}</main>
      <footer className="mx-auto max-w-7xl px-5 text-xs text-stone-400">
        All readings are computer-generated for a pretend data centre. AGNI-Twin only gives advice; it never operates real fire equipment.
      </footer>
      {state && <Dock />}
      {drills && <DrillDrawer onClose={() => setDrills(false)} />}
      {help && <Help onClose={() => setHelp(false)} />}
    </div>
  )
}

/** Floating media-player style time control. */
function Dock() {
  const { state, control } = useLive()
  if (!state) return null
  const pct = state.total > 1 ? state.tick / (state.total - 1) : 0
  return (
    <div className="fixed inset-x-0 bottom-4 z-30 flex justify-center px-3">
      <div className="flex w-full max-w-3xl items-center gap-3 rounded-full border border-line bg-white px-3 py-2 shadow-dock">
        <button onClick={() => control(state.playing ? 'pause' : 'play')} title={state.playing ? 'Pause' : 'Play'}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-stone-900 text-white hover:bg-stone-700">
          {state.playing
            ? <svg width="14" height="14" viewBox="0 0 14 14"><rect x="2" y="1" width="3.5" height="12" rx="1" fill="white" /><rect x="8.5" y="1" width="3.5" height="12" rx="1" fill="white" /></svg>
            : <svg width="14" height="14" viewBox="0 0 14 14"><path d="M3 1.5v11l9.5-5.5z" fill="white" /></svg>}
        </button>
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex items-baseline justify-between gap-2 text-xs">
            <span className="truncate font-medium text-stone-700" title={state.scenario.name}>{state.scenario.name}</span>
            <span className="shrink-0 tabular-nums text-stone-500"><b className="text-stone-900">{state.clock}</b> · minute {state.tick} of {state.total - 1}</span>
          </div>
          <input type="range" className="scrub w-full" min={0} max={state.total - 1} value={state.tick}
            style={{ background: `linear-gradient(to right, #f26b1d ${pct * 100}%, #e7e5e4 ${pct * 100}%)` }}
            onChange={(e) => control('seek', { tick: Number(e.target.value) })} />
        </div>
        <div className="seg hidden shrink-0 sm:inline-flex">
          {[1, 4, 16].map((s) => <button key={s} className={state.speed === s ? 'on' : ''} onClick={() => control('speed', { speed: s })}>{s}×</button>)}
        </div>
        <button className="shrink-0 rounded-full p-2 text-stone-500 hover:bg-stone-100" title="Start this drill again from the beginning" onClick={() => control('seek', { tick: 0 })}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="M2.5 8a5.5 5.5 0 105.5-5.5H5" /><path d="M6.5 1L4.5 2.6l2 1.8" /></svg>
        </button>
      </div>
    </div>
  )
}

function DrillDrawer({ onClose }: { onClose: () => void }) {
  const { meta, state, control, zoneName } = useLive()
  if (!meta || !state) return null
  const fire = meta.scenarios.filter((s) => s.hazard)
  const calm = meta.scenarios.filter((s) => !s.hazard)
  const start = async (id: string) => {
    await control('load', { scenario: id, autoplay: true })
    onClose()
  }
  const Row = ({ s }: { s: (typeof fire)[number] }) => (
    <li className={`flex items-center gap-3 rounded-xl px-3 py-2.5 ${state.scenario.id === s.id ? 'bg-agni-50' : 'hover:bg-stone-50'}`}>
      <div className="min-w-0 flex-1">
        <div className="font-medium text-stone-900">{s.name}</div>
        <div className="truncate text-xs text-stone-500">{s.zones.map(zoneName).join(' + ') || 'Whole site'} · {s.description}</div>
      </div>
      <a className="shrink-0 text-xs" href={`/api/dataset/${s.id}.csv?seed=${state.seed}`} title="Download this drill's data as a spreadsheet (CSV)">data</a>
      <button className="btn shrink-0 !px-3 !py-1 text-xs" onClick={() => start(s.id)}>Start</button>
    </li>
  )
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-stone-900/30" onClick={onClose}>
      <aside className="h-full w-full max-w-lg overflow-y-auto bg-white p-5 shadow-dock" onClick={(e) => e.stopPropagation()}>
        <div className="mb-1 flex items-center justify-between">
          <h1 className="!text-xl">Run a drill</h1>
          <button className="btn !px-3" onClick={onClose}>Close</button>
        </div>
        <p className="muted mb-4 text-sm">Each drill is a 3-hour pretend morning. If something goes wrong, it starts at minute 20, and the twin is not told what it is. Every start uses a fresh random day (new noise, load and weather).</p>
        <div className="eyebrow mb-1">Fire risks · {fire.length}</div>
        <ul className="mb-5">{fire.map((s) => <Row key={s.id} s={s} />)}</ul>
        <div className="eyebrow mb-1">Should stay calm · {calm.length}</div>
        <ul>{calm.map((s) => <Row key={s.id} s={s} />)}</ul>
      </aside>
    </div>
  )
}

function Help({ onClose }: { onClose: () => void }) {
  const steps = [
    ['Knows what is normal', 'For every sensor the twin works out what it should read right now, from how busy the servers are, the battery current and whether the generator is running. It judges the gap, not the raw number.'],
    ['Ignores broken sensors', 'A sensor that freezes, jumps alone or reads something impossible is set aside and reported as broken, so it can never cause a fire alarm.'],
    ['Checks the three fire ingredients', 'Fire needs heat, fuel and a spark. One ingredient alone is not raised. Two together raise a Warning; all three raise Danger.'],
    ['Recognises patterns', 'A self-organising map (a small neural network) has learned what each kind of trouble looks like across all sensors in a room. It often spots trouble before any single sensor crosses its limit.'],
    ['Explains and advises', 'Each alert says what is wrong, why, how soon it may reach Danger and what to do: from "do now" to "specialist only". It never operates real fire equipment.'],
  ]
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-stone-900/30 p-4" onClick={onClose}>
      <div className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-dock" onClick={(e) => e.stopPropagation()}>
        <h1 className="!text-xl">How AGNI-Twin thinks</h1>
        <p className="muted mb-4 text-sm">Every simulated minute, for each of the six rooms:</p>
        <ol className="space-y-3">
          {steps.map(([t, d], i) => (
            <li key={t} className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-agni-100 text-xs font-bold text-agni-700">{i + 1}</span>
              <div><div className="font-semibold text-stone-900">{t}</div><div className="text-sm text-stone-600">{d}</div></div>
            </li>
          ))}
        </ol>
        <div className="mt-5 flex flex-wrap gap-2 text-xs text-stone-600">
          {SEV.map((s, i) => <span key={s.name} className="inline-flex items-center gap-1"><SevIcon level={i} /> {s.name}</span>)}
        </div>
        <div className="mt-5 text-right"><button className="btn" onClick={onClose}>Got it</button></div>
      </div>
    </div>
  )
}
