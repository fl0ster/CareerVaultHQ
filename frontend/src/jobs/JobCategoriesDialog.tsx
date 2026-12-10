import { useEffect, useRef, useState } from 'react'
import { describeError } from '../cv/api.ts'
import { useStore } from '../shell/store.ts'
import CategoryPicker from './CategoryPicker.tsx'
import {
  type JobCategories,
  jobCategoriesStore,
  loadJobCategories,
  saveJobCategories,
  scored,
  scoreHint,
} from './categories.ts'
import { useSelection } from './useSelection.ts'

/** Popup to opt in to or out of job categories later (from the add-job pill or the empty feed). */
export default function JobCategoriesDialog({ onClose }: { onClose: () => void }) {
  const data = useStore(jobCategoriesStore)
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    dialogRef.current?.showModal()
    if (jobCategoriesStore.get() === undefined) {
      loadJobCategories().catch((e) => setError(`Could not load the categories: ${describeError(e)}`))
    }
  }, [])

  const close = () => {
    dialogRef.current?.close()
    onClose()
  }

  return (
    <dialog
      ref={dialogRef}
      className="company-dialog match-dialog cat-dialog"
      onClose={onClose}
      onClick={(e) => e.target === dialogRef.current && close()}
      aria-labelledby="cat-dialog-title"
    >
      <header className="company-dialog-head">
        <h2 id="cat-dialog-title">Job categories</h2>
        <button type="button" className="secondary small company-dialog-close" onClick={close} aria-label="Close">
          ✕
        </button>
      </header>
      <div className="company-dialog-body match-body">
        {data ? (
          <CategoryForm data={data} onDone={close} />
        ) : error ? (
          <p className="error">{error}</p>
        ) : (
          <p className="cat-loading">
            <span className="spinner" aria-hidden="true" /> Matching categories to your experience…
          </p>
        )}
      </div>
    </dialog>
  )
}

function CategoryForm({ data, onDone }: { data: JobCategories; onDone: () => void }) {
  const [selected, toggle] = useSelection(data.selected)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const before = new Set(data.selected ?? [])
  const changed = data.selected === null || before.size !== selected.size || [...selected].some((k) => !before.has(k))

  const save = async () => {
    setSaving(true)
    setError(null)
    try {
      await saveJobCategories([...selected])
      onDone()
    } catch (e) {
      setError(`Could not save: ${describeError(e)}`)
      setSaving(false)
    }
  }

  return (
    <>
      <p className="match-hint">
        Only jobs in the selected categories are pulled from the job boards and scored. {scoreHint(data)}
      </p>
      <CategoryPicker
        // Sorted once scores exist; random until then (re-mounted when they arrive).
        key={scored(data) ? 'scored' : 'unscored'}
        categories={data.categories}
        selected={selected}
        onToggle={toggle}
      />
      {selected.size === 0 && (
        <p className="cat-warning">With no category selected, no new jobs are pulled. You can still add jobs yourself.</p>
      )}
      {error && <p className="error">{error}</p>}
      <div className="cat-actions">
        <button type="button" className="primary" disabled={saving || !changed} onClick={() => void save()}>
          {saving ? 'Saving…' : 'Save'}
        </button>
        <button type="button" className="secondary" onClick={onDone}>
          Cancel
        </button>
      </div>
    </>
  )
}
