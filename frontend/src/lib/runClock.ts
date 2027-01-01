import type { Run } from './types'

export interface RunClock {
  state: 'before' | 'running' | 'over'
  /** From 0, the run has just started, to 1, its time is up. */
  progress: number
  minutesLeft: number
}

/** Where a run stands at this city time. */
export function clockOf(run: Pick<Run, 'starts_at' | 'ends_at' | 'status'>, cityNow: string): RunClock {
  const start = Date.parse(run.starts_at)
  const end = Date.parse(run.ends_at)
  const now = Date.parse(cityNow)
  if (run.status === 'ENDED') return { state: 'over', progress: 1, minutesLeft: 0 }
  return {
    state: run.status === 'JOINING' ? 'before' : 'running',
    progress: Math.min(1, Math.max(0, (now - start) / (end - start || 1))),
    minutesLeft: Math.max(0, Math.floor((end - now) / 60_000)),
  }
}
