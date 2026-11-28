import type { Application, Salary, SalaryPeriod } from '../applications/api.ts'

/** A fact on which one offer leads the others. */
export type Lead = 'pay' | 'growth' | 'stack' | 'start'

/** Working hours / days / weeks per month, to put every salary on a monthly scale. */
const PER_MONTH: Record<SalaryPeriod, number> = {
  hour: 168,
  day: 21,
  week: 52 / 12,
  month: 1,
  year: 1 / 12,
}

/** The salary of an application: the user's own when entered, else the parsed one. */
export const salaryOf = (a: Application): Salary | null => a.salary_override ?? a.parsed_salary

/** Monthly amount (the middle of a range); null without an amount. A salary without a period
 * is taken as monthly, the usual way offers are stated. */
function monthly(salary: Salary | null): number | null {
  if (!salary) return null
  const { min, max } = salary
  const amount = min != null && max != null ? (min + max) / 2 : (max ?? min)
  if (amount == null) return null
  return amount * PER_MONTH[salary.period ?? 'month']
}

/** Share of the job's technologies the work history uses; null when none are known. */
export function stackRatio(a: Application): number | null {
  const t = a.technologies
  const total = t ? t.matched.length + t.missing.length : 0
  return t && total > 0 ? t.matched.length / total : null
}

/** The id holding the single best value (`better(a, b)`: a beats b), or null on a tie or
 * with fewer than two offers having a value. */
function leader(values: [number, number][], better: (a: number, b: number) => boolean): number | null {
  if (values.length < 2) return null
  const sorted = [...values].sort(([, a], [, b]) => (better(a, b) ? -1 : better(b, a) ? 1 : 0))
  const [[id, top], [, second]] = sorted
  return better(top, second) ? id : null
}

/**
 * Which offer leads on what, for a "Best" tag on its fact: the highest monthly pay (only when
 * every stated salary is in one currency, and gross/net does not differ), the highest
 * career-growth score (current assessments only), the largest share of known technologies
 * and the earliest agreed start. Only with two offers or more, and never on a tie.
 */
export function compareOffers(applications: Application[]): Map<number, Set<Lead>> {
  const leads = new Map<number, Set<Lead>>()
  const mark = (id: number | null, lead: Lead) => {
    if (id == null) return
    leads.set(id, (leads.get(id) ?? new Set<Lead>()).add(lead))
  }
  const higher = (a: number, b: number) => a > b

  const paid = applications.flatMap((a) => {
    const salary = salaryOf(a)
    const amount = monthly(salary)
    return amount == null ? [] : [{ id: a.id, amount, currency: salary?.currency ?? null, gross: salary?.gross ?? null }]
  })
  const comparable =
    new Set(paid.map((p) => p.currency)).size === 1 &&
    new Set(paid.map((p) => p.gross).filter((g) => g != null)).size <= 1
  if (comparable) mark(leader(paid.map((p) => [p.id, p.amount]), higher), 'pay')

  const growth = applications.flatMap((a): [number, number][] => {
    const g = a.career_growth
    return g?.score != null && !g.outdated ? [[a.id, g.score]] : []
  })
  mark(leader(growth, higher), 'growth')

  const stack = applications.flatMap((a): [number, number][] => {
    const ratio = stackRatio(a)
    return ratio == null ? [] : [[a.id, ratio]]
  })
  mark(leader(stack, higher), 'stack')

  const starts = applications.flatMap((a): [number, number][] =>
    a.start_date ? [[a.id, new Date(`${a.start_date}T00:00:00`).getTime()]] : [],
  )
  mark(
    leader(starts, (a, b) => a < b),
    'start',
  )

  return leads
}
