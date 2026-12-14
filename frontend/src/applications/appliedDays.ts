import { type Application, APPLIED_STATUS } from './api.ts'

/** When the application was sent: its APPLIED state, else when it was created (recorded
 * straight into a later state). */
export function appliedAt(application: Application): Date {
  const applied = application.events.find((e) => e.status.key === APPLIED_STATUS)
  return new Date(applied?.occurred_at ?? application.created_at)
}

export type AppliedDay = {
  /** Local midnight of the day. */
  day: Date
  applications: Application[]
}

/** The applications grouped by the local day they were sent, newest day (and newest
 * application within it) first. */
export function groupByAppliedDay(applications: Application[]): AppliedDay[] {
  const sorted = applications
    .map((a) => ({ a, at: appliedAt(a) }))
    .sort((x, y) => y.at.getTime() - x.at.getTime() || y.a.id - x.a.id)
  const groups: AppliedDay[] = []
  for (const { a, at } of sorted) {
    const day = new Date(at.getFullYear(), at.getMonth(), at.getDate())
    const last = groups[groups.length - 1]
    if (last && last.day.getTime() === day.getTime()) last.applications.push(a)
    else groups.push({ day, applications: [a] })
  }
  return groups
}
