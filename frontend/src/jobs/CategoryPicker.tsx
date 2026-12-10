import { useState } from 'react'
import { Check, Plus } from 'lucide-react'
import type { JobCategory } from './categories.ts'

/** Best fit first when the categories are scored; otherwise a random order, so no category
 * is favoured by its place in the catalogue. Fixed for the picker's lifetime. */
function order(categories: JobCategory[]): string[] {
  if (categories.some((c) => c.score !== null)) {
    return [...categories].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)).map((c) => c.key)
  }
  const keys = categories.map((c) => c.key)
  for (let i = keys.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[keys[i], keys[j]] = [keys[j], keys[i]]
  }
  return keys
}

const postings = (count: number | null) =>
  count === null ? undefined : `${count.toLocaleString()} open ${count === 1 ? 'posting' : 'postings'}`

/** The role categories as toggle pills, each with its fit score (when there is a work history). */
export default function CategoryPicker({
  categories,
  selected,
  onToggle,
  label = 'Job categories',
}: {
  categories: JobCategory[]
  selected: ReadonlySet<string>
  onToggle: (key: string) => void
  label?: string
}) {
  const [keys] = useState(() => order(categories))
  const byKey = new Map(categories.map((c) => [c.key, c]))
  return (
    <div className="cat-pills" role="group" aria-label={label}>
      {keys.map((key) => {
        const category = byKey.get(key)
        if (!category) return null
        const on = selected.has(key)
        const percent = category.score === null ? null : Math.round(category.score * 100)
        return (
          <button
            key={key}
            type="button"
            className="cat-pill"
            aria-pressed={on}
            onClick={() => onToggle(key)}
            aria-label={percent === null ? category.label : `${category.label}, ${percent}% match`}
            title={postings(category.count)}
          >
            {on ? <Check size={14} aria-hidden="true" /> : <Plus size={14} aria-hidden="true" />}
            {category.label}
            {percent !== null && (
              <span className="cat-pill-score" aria-hidden="true">
                {percent}%
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
