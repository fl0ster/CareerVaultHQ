import { useEffect, useRef, useState } from 'react'

export type SaveState = 'saving' | 'saved' | null

/** The spinner shows at least this long, as a save mostly takes a blink. */
const MIN_SAVING = 450
const SAVED_FOR = 1600

/** Follows the saves of one item: `track` runs one, `state` is what its title shows (`SaveSlide`). The last one
 * started counts; a failed one shows nothing here, as the text says so itself. */
export function useSaveState() {
  const [state, setState] = useState<SaveState>(null)
  const last = useRef(0)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])

  const track = <T,>(save: Promise<T>): Promise<T> => {
    const run = ++last.current
    const started = Date.now()
    window.clearTimeout(timer.current)
    setState('saving')
    save.then(
      () => {
        if (run !== last.current) return
        timer.current = window.setTimeout(
          () => {
            setState('saved')
            timer.current = window.setTimeout(() => setState(null), SAVED_FOR)
          },
          Math.max(0, started + MIN_SAVING - Date.now()),
        )
      },
      () => run === last.current && setState(null),
    )
    return save
  }
  return { state, track }
}
