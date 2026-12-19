import { type Application, APPLIED_STATUS, serverDate } from './api.ts'
import { type Day, groupByDay } from '../shell/days.ts'

/** When the application was sent: its APPLIED state, else when it was created (recorded
 * straight into a later state). */
export function appliedAt(application: Application): Date {
  const applied = application.events.find((e) => e.status.key === APPLIED_STATUS)
  return serverDate(applied?.occurred_at ?? application.created_at)
}

/** The applications grouped by the local day they were sent, newest day (and newest
 * application within it) first. */
export function groupByAppliedDay(applications: Application[]): Day<Application>[] {
  const sorted = [...applications].sort((x, y) => appliedAt(y).getTime() - appliedAt(x).getTime() || y.id - x.id)
  return groupByDay(sorted, appliedAt)
}
