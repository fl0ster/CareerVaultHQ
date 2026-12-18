import type { ReactNode } from 'react'
import { formatShortDay, relativeDay } from '../interviews/interviewRounds.ts'
import './dayGroup.css'

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

type Props = {
  day: Date
  /** What happened on the day ("Sent", "Found"), for the section's accessible name. */
  verb: string
  /** How many items the day has; null while more of them may still load. */
  count: number | null
  /** Heading level: 3 inside a section with its own heading. */
  level?: 2 | 3
  children: ReactNode
}

/** The list rows of one day, under how long ago that was ("2 days ago 16 Dec"). */
export default function DayGroup({ day, verb, count, level = 2, children }: Props) {
  const Heading = `h${level}` as const
  return (
    <section className="day-group" aria-label={`${verb} ${relativeDay(day)}`}>
      <Heading className="day-title">
        {capitalize(relativeDay(day))} <span className="day-date">{formatShortDay(day)}</span>
        {count !== null && <span className="day-count">{count}</span>}
      </Heading>
      {children}
    </section>
  )
}
