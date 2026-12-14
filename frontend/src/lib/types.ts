export interface Zone { id: string; name: string; short: string; description: string }
export interface SensorMeta {
  id: string; zone: string; name: string; unit: string; role: 'H' | 'F' | 'I' | null; group: string
  hi: (number | null)[]; lo: (number | null)[]; resid: number[] | null; binary: boolean; loadAware: boolean; description: string
}
export interface ScenarioMeta { id: string; name: string; factor: string; zones: string[]; issue: string | null; hazard: boolean; description: string; ramp: number }
export interface Action { tier: string; text: string }
export interface IssueMeta { id: string; name: string; factor: string; fire: boolean; required: string[]; signature: string[]; actions: Action[] }
export interface Meta {
  zones: Zone[]; levels: string[]; speeds: number[]; sensors: SensorMeta[]; scenarios: ScenarioMeta[]; issues: IssueMeta[]
  factors: { name: string; description: string; issue: string }[]
}
export interface SomNow { bmu: [number, number]; qe: number; qeThreshold: number; label: string | null; unfamiliar: boolean; contrib: { sensor: string; z: number }[] }
export interface ZoneState {
  id: string; name: string; severity: number; severityName: string; fti: number; ftiLevel: number
  tri: { H: number; F: number; I: number }; triSource: { H: string | null; F: string | null; I: string | null }
  som: SomNow | null; notes: string[]; alerts: string[]
  readiness: { sensor: string; name: string; value: number; unit: string; level: number }[]
}
export interface Evidence {
  sensor: string; name: string; value: number; expected: number; unit: string; level: number; levelName: string
  score: number; health: string; loadAware: boolean; role: string | null
}
export interface Alert {
  key: string; zone: string; issue: string; name: string; factor: string; fire: boolean; severity: number; severityName: string
  peak: number; opened: number; closed: number | null; active: boolean; source: string; somAgrees: boolean
  evidence: Evidence[]; eta: { sensor: string; name: string; toLevel: string; minutes: number } | null
  actions: Action[]; history: [number, number][]; ageMin: number
}
export interface SensorNow { id: string; value: number; expected: number; level: number; staticLevel: number; health: string }
export interface LeadTime {
  zones: string[]; ours: number | null; static: number | null; critical: number | null
  oursClock: string | null; staticClock: string | null; criticalClock: string | null
  aheadOfStatic: number | null; aheadOfCritical: number | null
}
export interface LiveState {
  tick: number; total: number; clock: string; playing: boolean; speed: number; seed: number
  scenario: { id: string; name: string; factor: string; description: string; zones: string[]; hazard: boolean; onsetClock: string }
  site: { severity: number; severityName: string; maxFti: number; openAlerts: number }
  zones: ZoneState[]; alerts: Alert[]; sensors: SensorNow[]; faults: string[]; leadTime: LeadTime; dataLabel: string
}
export interface Series {
  ticks: number[]; clock: string[]
  series: Record<string, { value: number[]; expected: number[]; level: number[]; health: number[] }>
}
export interface SomView {
  zone: string; rows: number; cols: number; labels: (string | null)[][]; umatrix: number[][]; hits: number[][]
  sensors: string[]; qeThreshold: number; trail: { t: number; bmu: [number, number]; qe: number; label: string | null }[]
  current: SomNow | null
}
export interface MethodSummary {
  label: string; detected: number; meanDelay: number | null; meanWarning: number | null; meanTimeToHigh: number | null
  falseAlarms: number; diagnosisAccuracy: number | null; meanEarlierThanStatic?: number | null
}
export interface EvalRow {
  scenario: string; name: string; factor: string; hazard: boolean; truth: string | null; seed: number
  criticalTick: number | null; staticTick: number | null; staticHighTick: number | null; falseStatic: number
  variants: Record<string, { tick: number | null; highTick: number | null; issue: string | null; correct: boolean | null; false: number }>
}
export interface Evaluation {
  status: 'idle' | 'running' | 'done' | 'error'; progress: number; error?: string
  result: { rows: EvalRow[]; seeds: number[]; summary: { hazardRuns: number; nonHazardRuns: number; methods: Record<string, MethodSummary> } } | null
}

export interface StoryEvent { t: number; clock: string; zone: string; kind: 'drill' | 'open' | 'up' | 'down' | 'clear'; severity: number; issue: string | null; text: string }
export interface Story { tick: number; clock: string[]; events: StoryEvent[]; severity: Record<string, number[]>; risk: Record<string, number[]> }
