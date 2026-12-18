import { type ReactNode, useState } from 'react'
import { BriefcaseBusiness, ChevronDown, FileText, Milestone, NotebookPen } from 'lucide-react'
import type { Application, PrepSheet } from '../applications/api.ts'
import { cvApi } from '../cv/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import InterviewerAvatar from './InterviewerAvatar.tsx'
import PrepMarkdown from './PrepMarkdown.tsx'
import type { Evidence, PrepBoardModel, Question } from './prepSheetModel.ts'

const count = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

type Props = {
  application: Application
  sheet: PrepSheet
  model: PrepBoardModel
}

/** A prep sheet as a board to take in at a glance: what the round is about and what the sheet was
 * made from on top, then the questions to expect, what to watch out for and what to ask. Answers
 * and the lines they rest on open on demand. */
export default function PrepBoard({ application, sheet, model }: Props) {
  return (
    <div className="prep-board">
      <MagpieSays>
        {model.brief ?? 'These are the questions I would expect. Open one for an answer and the line it comes from.'}
      </MagpieSays>
      <MadeFrom application={application} sheet={sheet} model={model} />

      <div className="prep-cols">
        <Questions model={model} checked={sheet.sources != null && !sheet.edited} />
        <div className="prep-side">
          {/* Without a description there was nothing to compare the record with. */}
          {(model.gaps.length > 0 || (model.noGaps && sheet.sources?.posting !== false)) && <WatchOut model={model} />}
          {model.askThem.length > 0 && (
            <section aria-labelledby="prep-ask-them">
              <h3 id="prep-ask-them">Ask them</h3>
              <ol className="prep-ask-them">
                {model.askThem.map((q, i) => (
                  <li key={i}>
                    <span className="prep-q">{q.question}</span>
                    {q.posting && <Quote source="Posting">{q.posting}</Quote>}
                  </li>
                ))}
              </ol>
            </section>
          )}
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

/** The records the sheet was made from, so it is clear that nothing in it is made up. A sheet made
 * before they were recorded shows the ones it cites. */
function MadeFrom({ application, sheet, model }: Props) {
  const { sources } = sheet
  const questions = [...model.likely, ...model.probes]
  const cited = {
    cv: questions.some((q) => q.cv),
    notes: questions.some((q) => q.notes.length > 0),
    posting: model.gaps.length > 0 || model.noGaps,
  }
  const cvId = application.cv?.status === 'finished' ? application.cv.id : null
  return (
    <div className="prep-made-from">
      <span className="prep-made-from-label">Made from</span>
      <ul>
        {(sources ? sources.cv_lines > 0 : cited.cv) ? (
          <Source
            icon={<FileText size={14} aria-hidden="true" />}
            href={cvId != null ? cvApi.pdfUrl(cvId) : undefined}
            detail={sources && `${count(sources.cv_lines, 'line')} read`}
          >
            Your CV for this role
          </Source>
        ) : (
          sources && <Source missing>No finished CV for this role</Source>
        )}
        {(sources ? sources.posting : cited.posting) ? (
          <Source icon={<BriefcaseBusiness size={14} aria-hidden="true" />} href={application.job.link}>
            This job’s posting
          </Source>
        ) : (
          sources && <Source missing>The posting has no description</Source>
        )}
        {sources && <Source icon={<Milestone size={14} aria-hidden="true" />}>Your career history</Source>}
        {(sources ? sources.journal_notes > 0 : cited.notes) ? (
          <Source
            icon={<NotebookPen size={14} aria-hidden="true" />}
            detail={sources && `${count(sources.journal_notes, 'note')} read`}
          >
            Your journal
          </Source>
        ) : (
          sources && <Source missing>No journal notes yet</Source>
        )}
      </ul>
      {sheet.edited ? (
        <p className="muted">You have edited this sheet since.</p>
      ) : (
        sources?.posting && <p className="muted">Quotes from the posting are checked against its text.</p>
      )}
    </div>
  )
}

function Source({
  icon,
  href,
  detail,
  missing = false,
  children,
}: {
  icon?: ReactNode
  href?: string
  detail?: string | null
  /** The sheet had to do without it. */
  missing?: boolean
  children: ReactNode
}) {
  const content = (
    <>
      {icon}
      <span>{children}</span>
      {detail && <span className="prep-source-detail">· {detail}</span>}
    </>
  )
  return (
    <li>
      {href ? (
        <a className="prep-source" href={href} target="_blank" rel="noreferrer">
          {content}
        </a>
      ) : (
        <span className={`prep-source${missing ? ' missing' : ''}`}>{content}</span>
      )}
    </li>
  )
}

/** What the interviewers will ask: the round's likely questions, and one per line of the CV. */
function Questions({ model, checked }: { model: PrepBoardModel; checked: boolean }) {
  const tabs = [
    { key: 'likely', label: 'Most likely', questions: model.likely },
    { key: 'probes', label: 'About your CV', questions: model.probes },
  ].filter((t) => t.questions.length > 0)
  const [tab, setTab] = useState('likely')
  const shown = tabs.find((t) => t.key === tab) ?? tabs[0]
  if (!shown) return null
  return (
    <section className="prep-questions" aria-labelledby="prep-questions">
      <div className="prep-questions-head">
        <InterviewerAvatar />
        <h3 id="prep-questions">What they’ll ask you</h3>
        {tabs.length > 1 && (
          <div className="segmented" role="group" aria-label="Show questions">
            {tabs.map((t) => (
              <button
                key={t.key}
                type="button"
                className={t === shown ? 'tab active' : 'tab'}
                aria-pressed={t === shown}
                onClick={() => setTab(t.key)}
              >
                {t.label} <span className="prep-count">{t.questions.length}</span>
              </button>
            ))}
          </div>
        )}
      </div>
      <ul className="prep-list" key={shown.key}>
        {shown.questions.map((q, i) => (
          <li key={i}>
            <QuestionCard question={q} open={i === 0} checked={checked} />
          </li>
        ))}
      </ul>
    </section>
  )
}

function QuestionCard({ question: q, open, checked }: { question: Question; open: boolean; checked: boolean }) {
  return (
    <details className="prep-card" open={open}>
      <summary>
        <span className="prep-card-main">
          <span className="prep-q">{q.question}</span>
          {q.key && <span className="prep-key">{q.key}</span>}
          <Tags evidence={q} checked={checked} />
        </span>
        <ChevronDown size={18} className="prep-chevron" aria-hidden="true" />
      </summary>
      <div className="prep-card-body">
        {q.answer && (
          <>
            <span className="prep-label">Your answer, in outline</span>
            <PrepMarkdown text={q.answer} />
          </>
        )}
        {q.cv && <Quote source={q.cv.where ? `Your CV, ${q.cv.where}` : 'Your CV'}>{q.cv.text}</Quote>}
        {q.posting && <Quote source="Posting">{q.posting}</Quote>}
        {q.notes.length > 0 && (
          <p className="prep-notes">
            <span className="prep-quote-source">Your journal</span>
            {q.notes.map((n) => (
              <a key={n.href} href={n.href}>
                {n.label}
              </a>
            ))}
          </p>
        )}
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

/** What the posting asks for that the record does not show, each with an honest answer. */
function WatchOut({ model }: { model: PrepBoardModel }) {
  const n = model.gaps.length
  return (
    <section aria-labelledby="prep-watch-out">
      <h3 id="prep-watch-out">Watch out for</h3>
      <MagpieSays compact>
        {n === 0
          ? 'Nothing important: your record covers what the posting asks for.'
          : `They ask for ${n === 1 ? 'this, and your record doesn’t show it' : 'these, and your record doesn’t show them'}. Don’t claim ${n === 1 ? 'it' : 'them'}: open ${n === 1 ? 'it' : 'one'} for an honest answer.`}
      </MagpieSays>
      {n > 0 && (
        <ul className="prep-list">
          {model.gaps.map((g, i) => (
            <li key={i}>
              <details className="prep-card gap">
                <summary>
                  <span className="prep-card-main">
                    <span className="prep-q">{g.requirement}</span>
                    {g.posting && <Quote source="Posting">{g.posting}</Quote>}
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
