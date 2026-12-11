import { useCallback, useEffect, useRef, useState } from 'react'
import { describeError } from '../cv/api.ts'
import { useStore } from '../shell/store.ts'
import CategoryPicker from './CategoryPicker.tsx'
import {
  type JobCategories,
  jobCategoriesStore,
  loadJobCategories,
  saveJobCategories,
  scored,
} from './categories.ts'
import { useSelection } from './useSelection.ts'
import ErrorState from '../mascot/ErrorState.tsx'

/** Popup to opt in to or out of job categories later (from the add-job pill or the empty feed). */
export default function JobCategoriesDialog({ onClose }: { onClose: () => void }) {
  const data = useStore(jobCategoriesStore)
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    loadJobCategories().catch((e) => setError(`Could not load the categories: ${describeError(e)}`))
  }, [])

  useEffect(() => {
    dialogRef.current?.showModal()
    if (jobCategoriesStore.get() === undefined) load()
  }, [load])

  const retry = () => {
    setError(null)
    load()
  }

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
        <div>
          <h2 id="cat-dialog-title">Job categories</h2>
          <p className="cat-subtitle">Only these jobs are pulled and scored.</p>
        </div>
        <button type="button" className="secondary small company-dialog-close" onClick={close} aria-label="Close">
          ✕
        </button>
      </header>
      <div className="company-dialog-body match-body">
        {data ? (
          <CategoryForm data={data} onDone={close} />
        ) : error ? (
          <ErrorState variant="inline" errors={error} onRetry={retry} />
        ) : (
          <p className="cat-loading">
            <span className="spinner" aria-hidden="true" /> Loading…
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
      {!data.has_work_history && <p className="cat-note">Add your work history to see match %.</p>}
      <CategoryPicker
        // Sorted once scores exist; random until then (re-mounted when they arrive).
        key={scored(data) ? 'scored' : 'unscored'}
        categories={data.categories}
        selected={selected}
        onToggle={toggle}
        grouped
      />
      {error && <p className="error">{error}</p>}
      <div className="cat-actions">
        <button type="button" className="primary" disabled={saving || !changed} onClick={() => void save()}>
          {saving ? 'Saving…' : 'Save'}
        </button>
        <button type="button" className="secondary" onClick={onDone}>
          Cancel
        </button>
        {selected.size === 0 && <span className="cat-warning">No new jobs will be pulled</span>}
      </div>
    </>
  )
}
