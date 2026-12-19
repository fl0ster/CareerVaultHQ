import { type Ref, useLayoutEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import {
  type Application,
  formatDuration,
  fromLocalInput,
  isFinalStatus,
  roundLabel,
  toLocalInput,
} from '../applications/api.ts'
import DateTimePicker from '../shell/DateTimePicker.tsx'
import SaveSlide, { SaveAnnouncement } from '../shell/SaveSlide.tsx'
import { useSaveState } from '../shell/useSaveState.ts'
import type { Round } from './interviewRounds.ts'

type Props = {
  application: Application
  rounds: Round[]
  current: Round | null
  /** Dates a round (`null`: no date). `track` follows the request, for the round's name to show it. */
  onSchedule: (eventId: number, occurredAt: string | null, track: ReturnType<typeof useSaveState>['track']) => void
}

/** The interview rounds top to bottom: held rounds checked, the current one ringed, the rest
 * still to come. A round's date is set right on it. */
export default function InterviewStepper({ application, rounds, current, onSchedule }: Props) {
  const final = isFinalStatus(application.status) ? application.status!.key.toLowerCase() : null
  const heldCount = rounds.filter((r) => r.held).length
  const summary = `${heldCount} of ${rounds.length} interview rounds held`

  // The list never sets the card's height, so long ones are cut off (and fade out there).
  // Then it starts one round before the current one, so the current round and the ones after
  // it show first.
  const listRef = useRef<HTMLOListElement>(null)
  const currentRef = useRef<HTMLLIElement>(null)
  const [cut, setCut] = useState({ top: false, bottom: false })
  const currentId = current?.event.id
  useLayoutEffect(() => {
    const list = listRef.current
    if (!list) return
    const fit = () => {
      const step = currentRef.current
      list.scrollTop = 0
      if (step && list.scrollHeight > list.clientHeight) {
        // The round before the current one leads the list (it takes the fade when earlier
        // rounds are cut off), so the current round itself is always fully in view.
        const first = (step.previousElementSibling as HTMLElement | null) ?? step
        const ring = 4
        list.scrollTop = first.getBoundingClientRect().top - list.getBoundingClientRect().top - ring
      }
      const top = list.scrollTop > 0
      const bottom = list.scrollTop + list.clientHeight < list.scrollHeight - 1
      setCut((prev) => (prev.top === top && prev.bottom === bottom ? prev : { top, bottom }))
    }
    fit()
    // The height follows the current step beside it (e.g. its notes box being resized).
    const observer = new ResizeObserver(fit)
    observer.observe(list)
    return () => observer.disconnect()
  }, [currentId, rounds.length])

  return (
    <ol
      ref={listRef}
      className={`iv-stepper${final ? ` ${final}` : ''}${cut.top ? ' cut-top' : ''}${cut.bottom ? ' cut-bottom' : ''}`} aria-label={summary}>
      {rounds.map((round) => (
        <Step
          key={round.event.id}
          ref={round === current ? currentRef : undefined}
          round={round}
          current={round === current}
          last={round === rounds[rounds.length - 1]}
          onSchedule={onSchedule}
        />
      ))}
    </ol>
  )
}

function Step({
  ref,
  round,
  current,
  last,
  onSchedule,
}: {
  ref?: Ref<HTMLLIElement>
  round: Round
  current: boolean
  last: boolean
} & Pick<Props, 'onSchedule'>) {
  const { event, index, held } = round
  const { state, track } = useSaveState()
  const label = roundLabel(event, index)
  const hint = [label, formatDuration(event.duration_minutes), held ? 'held' : 'planned'].filter(Boolean).join(' · ')
  return (
    <li ref={ref} className={`iv-step is-${current ? 'current' : held ? 'held' : 'upcoming'}${held ? ' is-done' : ''}`}>
      <span className="iv-step-dot" aria-hidden="true">
        {held && (!current || last) ? <Check size={12} strokeWidth={3} /> : index + 1}
      </span>
      <div className="iv-step-label">
        <SaveSlide state={state} title={hint}>
          <span className="iv-step-name">{label}</span>
        </SaveSlide>
        <SaveAnnouncement state={state} />
        <span className="iv-step-when">
          <DateTimePicker
            value={event.occurred_at ? toLocalInput(event.occurred_at) : ''}
            onChange={(when) => onSchedule(event.id, fromLocalInput(when) ?? null, track)}
            label={`${label}: ${held ? 'held on' : 'scheduled for'}`}
            clearable={!held}
          />
        </span>
      </div>
      {current && <span className="sr-only">(current step)</span>}
    </li>
  )
}
