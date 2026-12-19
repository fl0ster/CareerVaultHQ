import { type ToggleEvent, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { ChevronDown, Plus } from 'lucide-react'
import type { OwnQuestion, PrepSheet } from '../applications/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import EditableText from '../shell/EditableText.tsx'
import { SaveAnnouncement } from '../shell/SaveSlide.tsx'
import '../shell/sheet.css'
import { useSaveState } from '../shell/useSaveState.ts'
import CardTitle from './CardTitle.tsx'
import InterviewerAvatar from './InterviewerAvatar.tsx'
import PrepMarkdown, { PrepAnswer } from './PrepMarkdown.tsx'
import type { Evidence, PrepBoardModel, Question } from './prepSheetModel.ts'
import { useOwnQuestions } from './useOwnQuestions.ts'

type Props = {
  sheet: PrepSheet
  model: PrepBoardModel
  /** Stores the user's own answer to a question of the sheet, or their wording of one to ask; an
   * empty one goes back to the sheet's. */
  onSaveAnswer: (question: string, answer: string) => Promise<unknown>
  /** Adds or changes a question of the user's own; one without a question is removed. */
  onSaveOwn: (question: OwnQuestion) => Promise<unknown>
}

/** A prep sheet as a board to take in at a glance: what the round is about over the
 * questions to expect, and beside them what to watch out for and what to ask. */
export default function PrepBoard({ sheet, model, onSaveAnswer, onSaveOwn }: Props) {
  return (
    <div className="prep-board">
      <div className="prep-cols">
        <div className="prep-main">
          {model.brief && <MagpieSays>{model.brief}</MagpieSays>}
          <Questions sheet={sheet} model={model} onSaveAnswer={onSaveAnswer} onSaveOwn={onSaveOwn} />
        </div>
        <div className="prep-side">
          {/* Without a description there was nothing to compare the record with. */}
          {(model.watchOut || model.gaps.length > 0 || (model.noGaps && sheet.sources?.posting !== false)) && (
            <WatchOut model={model} making={sheet.status === 'queued'} />
          )}
          <AskThem sheet={sheet} model={model} onSaveAnswer={onSaveAnswer} onSaveOwn={onSaveOwn} />
        </div>
      </div>

      {model.rest && (
        <section className="prep-rest" aria-labelledby="prep-rest">
          <h3 id="prep-rest">Your notes</h3>
          <PrepMarkdown text={model.rest} />
        </section>
      )}
    </div>
  )
}

/** What the interviewers will ask: the round's likely questions, and one per line of the CV, each
 * followed by those the user added. All are open, until the interviewer is pressed: in quiz mode they
 * are closed, and opening one closes the rest. */
function Questions({ sheet, model, onSaveAnswer, onSaveOwn }: Props) {
  const { own, add, save } = useOwnQuestions(sheet, onSaveOwn)
  const tabs = ([
    { key: 'likely', label: 'Most likely', questions: model.likely, own: own.filter((q) => q.section === 'likely') },
    { key: 'probes', label: 'About your CV', questions: model.probes, own: own.filter((q) => q.section === 'probes') },
  ] as const).filter((t) => t.key === 'likely' || t.questions.length + t.own.length > 0)
  const [tab, setTab] = useState<OwnQuestion['section']>(model.likely.length > 0 ? 'likely' : 'probes')
  const shown = tabs.find((t) => t.key === tab) ?? tabs[0]
  const [quiz, setQuiz] = useState(false)
  // The cards the user opened or closed themselves; the others are as the mode has them.
  const [toggled, setToggled] = useState<Record<string, boolean>>({})

  const toggleQuiz = () => {
    setQuiz(!quiz)
    setToggled({})
  }
  const card = (id: string) => {
    const open = toggled[id] ?? !quiz
    return {
      open,
      onToggle: (e: ToggleEvent<HTMLDetailsElement>) => {
        const el = e.currentTarget
        // Also fires for cards that were opened or closed from here.
        if (el.open === open) return
        if (!quiz) return setToggled((all) => ({ ...all, [id]: el.open }))
        flushSync(() => setToggled({ [id]: el.open }))
        // A long answer closing above can take the question off the screen.
        if (el.open) el.querySelector('summary')?.scrollIntoView({ block: 'nearest' })
      },
    }
  }
  const addOwn = () => {
    const id = add(shown.key)
    if (quiz) setToggled({ [id]: true })
  }

  return (
    <section className="sheet prep-questions" aria-labelledby="prep-questions">
      <header className="sheet-head">
        <InterviewerAvatar quiz={quiz} onToggle={toggleQuiz} />
        <h3 id="prep-questions">What they’ll ask you</h3>
        {tabs.length > 1 && (
          <div className="sheet-tabs">
            <div className="segmented" role="group" aria-label="Show questions">
              {tabs.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  className={t === shown ? 'tab active' : 'tab'}
                  aria-pressed={t === shown}
                  onClick={() => setTab(t.key)}
                >
                  {t.label} <span className="prep-count">{t.questions.length + t.own.length}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </header>
      <ul key={shown.key} className="prep-list">
        {shown.questions.map((q, i) => (
          <li key={i}>
            <QuestionCard
              {...card(`${shown.key}-${i}`)}
              question={q}
              answer={sheet.answers[q.question]}
              checked={sheet.sources != null && !sheet.edited}
              // About to be replaced by a new one.
              locked={sheet.status === 'queued'}
              onSave={(answer) => onSaveAnswer(q.question, answer)}
            />
          </li>
        ))}
        {shown.own.map((q) => (
          <li key={q.id}>
            <OwnQuestionCard {...card(q.id)} question={q} onSave={save} />
          </li>
        ))}
      </ul>
      <AddQuestion onAdd={addOwn} />
    </section>
  )
}

function AddQuestion({ onAdd }: { onAdd: () => void }) {
  return (
    // Pressing it does not take the focus, which could move it from under the pointer.
    <button type="button" className="prep-add" onMouseDown={(e) => e.preventDefault()} onClick={onAdd}>
      <Plus size={16} aria-hidden="true" /> Add your own question
    </button>
  )
}

/** What to ask the interviewers: the sheet's questions, which can be reworded, then the user's. */
function AskThem({ sheet, model, onSaveAnswer, onSaveOwn }: Props) {
  const { own, add, save } = useOwnQuestions(sheet, onSaveOwn)
  return (
    <section aria-labelledby="prep-ask-them">
      <h3 id="prep-ask-them">Ask them</h3>
      <ol className="prep-ask-them">
        {model.askThem.map((q, i) => (
          <AskItem
            key={i}
            value={sheet.answers[q.question] ?? q.question}
            original={q.question}
            posting={q.posting}
            locked={sheet.status === 'queued'}
            onSave={(text) => onSaveAnswer(q.question, text === q.question ? '' : text)}
          />
        ))}
        {own
          .filter((q) => q.section === 'ask')
          .map((q) => (
            <AskItem
              key={q.id}
              value={q.question}
              onSave={(question) => save({ ...q, question })}
              onEmpty={() => void save({ ...q, question: '' })}
            />
          ))}
      </ol>
      <AddQuestion onAdd={() => add('ask')} />
    </section>
  )
}

function AskItem({
  value,
  original,
  posting,
  locked,
  onSave,
  onEmpty,
}: {
  value: string
  /** The sheet's wording, which an emptied question goes back to; the user's own have none. */
  original?: string
  posting?: string | null
  locked?: boolean
  onSave: (question: string) => Promise<unknown>
  onEmpty?: () => void
}) {
  const [isNew] = useState(!value)
  const { state, track } = useSaveState()
  return (
    <li>
      <CardTitle state={state}>
        <EditableText
          className="prep-q"
          value={value}
          fallback={original}
          label="Question to ask them"
          placeholder={
            original ? 'Write your own question, or leave it empty to get the suggested one back' : 'What do you want to ask?'
          }
          singleLine
          autoFocus={isNew && !value}
          disabled={locked}
          onSave={(text) => track(onSave(text))}
          onEmpty={onEmpty}
        >
          {(text) => text}
        </EditableText>
      </CardTitle>
      <SaveAnnouncement state={state} />
      {posting && <Quote source="Posting">{posting}</Quote>}
    </li>
  )
}

type CardProps = {
  open: boolean
  onToggle: (e: ToggleEvent<HTMLDetailsElement>) => void
}

/** Works like a flash card: closed, only the question; open, also the point to land, a sample answer
 * and what they rest on. The point and the sample are one text, which the user can make their own. */
function QuestionCard({
  open,
  onToggle,
  question: q,
  answer,
  checked,
  locked,
  onSave,
}: CardProps & {
  question: Question
  /** The user's own answer, if any. */
  answer: string | undefined
  checked: boolean
  locked: boolean
  onSave: (answer: string) => Promise<unknown>
}) {
  const { state, track } = useSaveState()
  const original = [q.key, q.answer].filter(Boolean).join('\n')
  return (
    <details className="prep-card" open={open} onToggle={onToggle}>
      <summary>
        <CardTitle state={state}>
          <span className="prep-q">{q.question}</span>
        </CardTitle>
        <ChevronDown size={18} className="prep-chevron" aria-hidden="true" />
      </summary>
      <div className="prep-card-body">
        <SaveAnnouncement state={state} />
        <EditableText
          className="prep-answer"
          value={answer ?? original}
          fallback={original}
          label={`Your answer to: ${q.question}`}
          placeholder={original ? 'Write your own answer, or leave it empty to get the suggested one back' : 'Write your answer'}
          disabled={locked}
          onSave={(text) => track(onSave(text === original ? '' : text))}
        >
          {(text) => <PrepAnswer text={text} own={text !== original} />}
        </EditableText>
        <Tags evidence={q} checked={checked} />
      </div>
    </details>
  )
}

/** A question the user added. Once open, both its question and its answer are edited in place. */
function OwnQuestionCard({
  open,
  onToggle,
  question: q,
  onSave,
}: CardProps & { question: OwnQuestion; onSave: (q: OwnQuestion) => Promise<unknown> }) {
  const [isNew] = useState(!q.question)
  const card = useRef<HTMLDetailsElement>(null)
  const { state, track } = useSaveState()
  return (
    <details ref={card} className="prep-card" open={open} onToggle={onToggle}>
      <summary>
        <CardTitle state={state} editing={open}>
          {open ? (
            <EditableText
              className="prep-q"
              value={q.question}
              label="Your question"
              placeholder="What might they ask?"
              singleLine
              autoFocus={isNew && !q.question}
              onSave={(question) => track(onSave({ ...q, question }))}
              onEmpty={() => void onSave({ ...q, question: '' })}
              onEnter={() => card.current?.querySelector<HTMLElement>('.prep-answer')?.focus()}
            >
              {(text) => text}
            </EditableText>
          ) : (
            <span className="prep-q">{q.question}</span>
          )}
        </CardTitle>
        <ChevronDown size={18} className="prep-chevron" aria-hidden="true" />
      </summary>
      <div className="prep-card-body">
        <SaveAnnouncement state={state} />
        <EditableText
          className="prep-answer"
          value={q.answer}
          label={`Your answer to: ${q.question || 'your question'}`}
          placeholder="Write your answer"
          onSave={(answer) => track(onSave({ ...q, answer }))}
        >
          {(text) => <PrepAnswer text={text} own />}
        </EditableText>
      </div>
    </details>
  )
}

/** Which records a question rests on. One that rests on none says so, unless that is not known
 * (an edited sheet, or one made before questions had to say it: `checked` is false). */
function Tags({ evidence, checked }: { evidence: Evidence; checked: boolean }) {
  const tags = [
    evidence.cv && 'Your CV',
    evidence.posting && 'Posting',
    evidence.notes.length > 0 && 'Your journal',
  ].filter((t): t is string => !!t)
  if (tags.length === 0 && !checked) return null
  return (
    <span className="prep-tags">
      {tags.length > 0 ? (
        tags.map((t) => (
          <span key={t} className="prep-tag">
            {t}
          </span>
        ))
      ) : (
        <span className="prep-tag typical">Typical for this kind of round</span>
      )}
    </span>
  )
}

function Quote({ source, children }: { source: string; children: string }) {
  return (
    <span className="prep-quote">
      <span className="prep-quote-source">{source}</span> <q>{children}</q>
    </span>
  )
}

/** The one thing most likely to cost the user this round, then what the posting asks for that the
 * record does not show, each with an honest answer. A sheet that names no such thing has no remark:
 * the gaps speak for themselves. */
function WatchOut({ model, making }: { model: PrepBoardModel; making: boolean }) {
  const remark =
    model.watchOut ??
    (making
      ? 'I’m working out what could cost you this round…'
      : model.gaps.length === 0
        ? 'Nothing important: your record covers what the posting asks for.'
        : null)
  return (
    <section aria-labelledby="prep-watch-out">
      <h3 id="prep-watch-out">Watch out for</h3>
      {remark && (
        <MagpieSays compact tip>
          {remark}
        </MagpieSays>
      )}
      {model.gaps.length > 0 && (
        <ul className="prep-list">
          {model.gaps.map((g, i) => (
            <li key={i}>
              <details className="prep-card gap">
                <summary>
                  <span className="prep-card-main">
                    <span className="prep-q">{g.requirement}</span>
                  </span>
                  <ChevronDown size={18} className="prep-chevron" aria-hidden="true" />
                </summary>
                <div className="prep-card-body">
                  <PrepMarkdown text={g.answer} />
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
