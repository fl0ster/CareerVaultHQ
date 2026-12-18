export type Day<T> = {
  /** Local midnight of the day. */
  day: Date
  items: T[]
}

/** The items grouped by the local day `at` gives them, newest day first. Within a day they
 * keep the order they came in. */
export function groupByDay<T>(items: T[], at: (item: T) => Date): Day<T>[] {
  const days = new Map<number, Day<T>>()
  for (const item of items) {
    const time = at(item)
    const day = new Date(time.getFullYear(), time.getMonth(), time.getDate())
    const group = days.get(day.getTime())
    if (group) group.items.push(item)
    else days.set(day.getTime(), { day, items: [item] })
  }
  return [...days.values()].sort((a, b) => b.day.getTime() - a.day.getTime())
}
