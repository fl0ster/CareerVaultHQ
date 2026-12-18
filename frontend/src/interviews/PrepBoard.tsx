import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import type { PrepSheet } from '../applications/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import InterviewerAvatar from './InterviewerAvatar.tsx'
import PrepMarkdown from './PrepMarkdown.tsx'
import type { Evidence, Gap, PrepBoardModel, Question } from './prepSheetModel.ts'

type Props = {
  sheet: PrepSheet
  model: PrepBoardModel
}

/** A prep sheet as a board to take in at a glance: what the round is about on top, then the
 * questions to expect, what to watch out for and what to ask. Answers and the lines they rest on
 * open on demand. */
export default function PrepBoard({ sheet, model }: Props) {
  return (
    <div className="prep-board">
      {model.brief && <MagpieSays>{model.brief}</MagpieSays>}

      <div className="prep-cols">
        <Questions model={model} checked={sheet.sources != null && !sheet.edited} />
        <div className="prep-side">
          {/* Without a description there was nothing to compare the record with. */}
          {(model.watchOut || model.gaps.length > 0 || (model.noGaps && sheet.sources?.posting !== false)) && <WatchOut model={model} />}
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
      <header className="prep-questions-head">
        <InterviewerAvatar />
        <h3 id="prep-questions">What they’ll ask you</h3>
        {tabs.length > 1 && (
          <div className="prep-tabs">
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
          </div>
        )}
      </header>
      <ul key={shown.key} className="prep-list">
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

/** The remark for a sheet that names no trap of its own (made before sheets did): its own gaps. */
function gapsRemark(gaps: Gap[]): string {
  if (gaps.length === 0) return 'Nothing important: your record covers what the posting asks for.'
  // Up to three by name, the rest counted.
  const names = gaps.slice(0, 3).map((g) => `“${g.requirement}”`)
  if (gaps.length > 3) names.push(`${gaps.length - 3} more`)
  const list = names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0]
  return `Be ready for questions on ${list}. Open ${gaps.length === 1 ? 'it' : 'each'} for an honest answer.`
}

/** The trap in this round, then what the posting asks for that the record does not show, each
 * with an honest answer. */
function WatchOut({ model }: { model: PrepBoardModel }) {
  return (
    <section aria-labelledby="prep-watch-out">
      <h3 id="prep-watch-out">Watch out for</h3>
      <MagpieSays compact tip>
        {model.watchOut ?? gapsRemark(model.gaps)}
      </MagpieSays>
      {model.gaps.length > 0 && (
        <>
          <p className="prep-gaps-label">They ask for it, your record doesn’t show it</p>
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
        </>
      )}
    </section>
  )
}
