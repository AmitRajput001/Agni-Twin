/** Status scale used everywhere in the UI (index = backend severity 0..3). */
export const SEV = [
  { name: 'Normal', color: '#16a34a', soft: '#ecfdf3', text: 'text-green-700', bg: 'bg-green-50', border: 'border-green-200' },
  { name: 'Watch', color: '#ca8a04', soft: '#fefce8', text: 'text-yellow-700', bg: 'bg-yellow-50', border: 'border-yellow-200' },
  { name: 'Warning', color: '#ea580c', soft: '#fff7ed', text: 'text-orange-700', bg: 'bg-orange-50', border: 'border-orange-200' },
  { name: 'Danger', color: '#dc2626', soft: '#fef2f2', text: 'text-red-700', bg: 'bg-red-50', border: 'border-red-200' },
]

export function fmtVal(v: number, unit: string, binary = false) {
  if (binary) return v > 0.5 ? 'on' : 'off'
  const a = Math.abs(v)
  const d = a >= 100 ? 0 : a >= 10 ? 1 : a >= 1 ? 1 : 2
  return `${v.toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d })} ${unit === 'on/off' ? '' : unit}`.trim()
}

export const INGREDIENT: Record<string, { name: string; hint: string }> = {
  H: { name: 'Heat', hint: 'something is hotter than it should be' },
  F: { name: 'Fuel', hint: 'burnable gas, vapour or smoke is present' },
  I: { name: 'Spark', hint: 'arcing, welding, water or static could ignite it' },
}

export const TIER: Record<string, { label: string; help: string; cls: string }> = {
  now: { label: 'Do now', help: 'safe to do straight away', cls: 'bg-green-100 text-green-800' },
  ask: { label: "Needs a manager's OK", help: 'a person must approve first', cls: 'bg-yellow-100 text-yellow-800' },
  expert: { label: 'Specialist only', help: 'trained, authorised person', cls: 'bg-sky-100 text-sky-800' },
  never: { label: 'Never by the twin', help: 'certified fire systems stay in charge', cls: 'bg-stone-200 text-stone-700' },
}

// Soft fixed colour for each pattern on the pattern map (identity, not rank).
export const PATTERN_COLOR: Record<string, string> = {
  normal: '#e7efe9', E1: '#fdba74', E2: '#fcd34d', B1: '#fca5a5', B2: '#f0abfc', C1: '#93c5fd', S1: '#cbd5e1',
  G1: '#d6b18a', R1: '#99f6e4', W1: '#a5b4fc', H1: '#bae6fd', O1: '#fde68a', N1: '#e7e5e4', P1: '#c4b5fd',
}
