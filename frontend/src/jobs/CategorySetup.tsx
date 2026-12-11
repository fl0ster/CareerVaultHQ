import { useState } from 'react'
import { describeError } from '../cv/api.ts'
import CategoryPicker from './CategoryPicker.tsx'
import { type JobCategories, saveJobCategories, cloudHint, scored } from './categories.ts'
import { useSelection } from './useSelection.ts'

/** First visit to the Jobs page: no job is pulled until the candidate opts in to at least
 * one category, or skips (then nothing is pulled until they choose later). */
export default function CategorySetup({ data }: { data: JobCategories }) {
  const [selected, toggle] = useSelection(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = async (keys: string[]) => {
    setSaving(true)
    setError(null)
    try {
      await saveJobCategories(keys)
    } catch (e) {
      setError(`Could not save: ${describeError(e)}`)
      setSaving(false)
    }
  }

  return (
    <section className="cat-setup" aria-labelledby="cat-setup-title">
      <h2 id="cat-setup-title">Which jobs should we look for?</h2>
      <p className="cat-hint">
        Pick the kinds of roles you want. Only jobs in these categories are pulled from the job boards and scored.{' '}
        {cloudHint(data)}
      </p>
      <CategoryPicker
        // Sized by fit once scores exist (re-mounted when they arrive).
        key={scored(data) ? 'scored' : 'unscored'}
        cloud
        categories={data.categories}
        selected={selected}
        onToggle={toggle}
      />
      {error && <p className="error">{error}</p>}
      <div className="cat-actions">
        <button type="button" className="primary" disabled={saving || selected.size === 0} onClick={() => save([...selected])}>
          {saving ? 'Saving…' : selected.size === 0 ? 'Find jobs' : `Find jobs in ${selected.size} ${selected.size === 1 ? 'category' : 'categories'}`}
        </button>
        <button type="button" className="secondary" disabled={saving} onClick={() => save([])}>
          Skip
        </button>
      </div>
    </section>
  )
}
