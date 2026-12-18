import { useState } from 'react'
import type { OwnQuestion, PrepSheet } from '../applications/api.ts'

/** The questions the user added to a sheet, with those they are adding right now: such a one is
 * shown until the sheet has it, and dropped when left without a question. */
export function useOwnQuestions(sheet: PrepSheet, onSave: (question: OwnQuestion) => Promise<unknown>) {
  const [added, setAdded] = useState<OwnQuestion[]>([])
  const stored = (id: string) => sheet.own_questions.some((q) => q.id === id)

  /** Returns the id of the new question. */
  const add = (section: OwnQuestion['section']): string => {
    // Leaving the text being edited saves it, or drops a question left empty.
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
    const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
    setAdded((qs) => [...qs, { id, section, question: '', answer: '' }])
    return id
  }
  const save = (q: OwnQuestion) => {
    setAdded((qs) => (q.question ? qs.map((a) => (a.id === q.id ? q : a)) : qs.filter((a) => a.id !== q.id)))
    // One that was never stored needs no removing.
    return q.question || stored(q.id) ? onSave(q) : Promise.resolve()
  }
  return { own: [...sheet.own_questions, ...added.filter((a) => !stored(a.id))], add, save }
}
