import { useState } from 'react'

/** A toggleable selection as a set, starting from `initial`. */
export function useSelection(initial: readonly string[] | null | undefined) {
  const [selected, setSelected] = useState<ReadonlySet<string>>(() => new Set(initial ?? []))
  const toggle = (key: string) =>
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  return [selected, toggle] as const
}
