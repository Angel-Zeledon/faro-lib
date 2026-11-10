import type { SessionInfo } from './types'

/**
 * Which sessions may drive planning — the frontend twin of
 * `backend/sessions/planning_scope.py`. COMPLETED, not archived, not a
 * back-test. A back-test was trained on deliberately truncated history: it is
 * a measurement, so no screen offers it as something to plan on, build a
 * scenario on or retrain on a schedule (the backend refuses those too).
 *
 * Every picker of "a forecast to plan on" filters through here instead of its
 * own `status === 'COMPLETED'` check — the schedule form and the scenario
 * picker each wrote that check and both forgot the back-test.
 */
export function drivesPlanning(
  s: Pick<SessionInfo, 'status' | 'is_backtest' | 'archived_at'>,
): boolean {
  return s.status === 'COMPLETED' && !s.is_backtest && !s.archived_at
}

/** The sessions that may drive planning, newest first. */
export function planningSessions<
  T extends Pick<SessionInfo, 'status' | 'is_backtest' | 'archived_at' | 'updated_at'>,
>(list: T[]): T[] {
  return list
    .filter(drivesPlanning)
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
}
