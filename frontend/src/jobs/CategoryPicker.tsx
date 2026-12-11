import { type CSSProperties, useState } from 'react'
import { Check, Plus } from 'lucide-react'
import type { JobCategory } from './categories.ts'

/** Best fit first when the categories are scored (and not `shuffle`d); otherwise a random
 * order, so no category is favoured by its place in the catalogue. Fixed for the picker's lifetime. */
function order(categories: JobCategory[], shuffle: boolean): string[] {
  if (!shuffle && categories.some((c) => c.score !== null)) {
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

/** Each category's fit relative to the others, 0 (worst) to 1 (best); 0.5 when there is
 * nothing to compare (no scores, or all equal). Sizes the tags of the cloud. */
function relativeFit(categories: JobCategory[]): Map<string, number> {
  const scores = categories.flatMap((c) => (c.score === null ? [] : [c.score]))
  const min = Math.min(...scores)
  const span = Math.max(...scores) - min
  return new Map(
    categories.map((c) => [c.key, c.score === null || !(span > 0) ? 0.5 : (c.score - min) / span]),
  )
}

/** Scores from here up are listed under "Good matches" when the picker is `grouped`. */
const GOOD_MATCH = 0.5

/** The role categories as toggle pills, each with its fit score (when there is a work history).
 * `grouped` splits scored categories into good matches and the rest. `cloud` shows them as a
 * shuffled tag cloud instead: no scores, the better the fit the bigger the tag. */
export default function CategoryPicker({
  categories,
  selected,
  onToggle,
  label = 'Job categories',
  grouped = false,
  cloud = false,
}: {
  categories: JobCategory[]
  selected: ReadonlySet<string>
  onToggle: (key: string) => void
  label?: string
  grouped?: boolean
  cloud?: boolean
}) {
  const [keys] = useState(() => order(categories, cloud))
  const byKey = new Map(categories.map((c) => [c.key, c]))
  const shown = keys.flatMap((key) => byKey.get(key) ?? [])

  if (cloud) {
    const fit = relativeFit(categories)
    return (
      <div className="cat-pills cat-cloud" role="group" aria-label={label}>
        {shown.map((category) => {
          const on = selected.has(category.key)
          return (
            <button
              key={category.key}
              type="button"
              className="cat-pill"
              aria-pressed={on}
              onClick={() => onToggle(category.key)}
              title={postings(category.count)}
              style={{ '--fit': fit.get(category.key) } as CSSProperties}
            >
              {on && <Check size="0.9em" aria-hidden="true" />}
              {category.label}
            </button>
          )
        })}
      </div>
    )
  }

  const pill = (category: JobCategory) => {
    const on = selected.has(category.key)
    const percent = category.score === null ? null : Math.round(category.score * 100)
    return (
      <button
        key={category.key}
        type="button"
        className="cat-pill"
        aria-pressed={on}
        onClick={() => onToggle(category.key)}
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
  }

  const good = shown.filter((c) => c.score !== null && c.score >= GOOD_MATCH)
  if (!grouped || good.length === 0 || good.length === shown.length) {
    return (
      <div className="cat-pills" role="group" aria-label={label}>
        {shown.map(pill)}
      </div>
    )
  }
  const rest = shown.filter((c) => !good.includes(c))
  return (
    <div className="cat-groups">
      <div className="cat-group" role="group" aria-labelledby="cat-group-good">
        <h3 id="cat-group-good">Good matches</h3>
        <div className="cat-pills">{good.map(pill)}</div>
      </div>
      <div className="cat-group" role="group" aria-labelledby="cat-group-more">
        <h3 id="cat-group-more">More</h3>
        <div className="cat-pills">{rest.map(pill)}</div>
      </div>
    </div>
  )
}
