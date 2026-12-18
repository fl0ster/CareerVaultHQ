/**
 * A prep sheet read back into its sections, for the board the Prepare view shows.
 *
 * The sheet is stored as Markdown only (`render` in backend/app/tasks/interview_prep.py), as the
 * user may edit it and sheets are never made again by themselves. So this reads every format the
 * worker has written, and whatever it does not recognise ends up in `rest`, never dropped.
 */

export type NoteLink = { label: string; href: string }
export type CvLine = { text: string; where: string | null }

/** What a tip is based on. */
export type Evidence = {
  /** A passage of the job posting, word for word. */
  posting: string | null
  /** A line of the CV made for the job. */
  cv: CvLine | null
  /** Journal notes the answer draws on. */
  notes: NoteLink[]
}

export type Question = Evidence & {
  question: string
  /** The one point the answer has to land. */
  key: string | null
  /** The answer outline, in Markdown. */
  answer: string
}

export type Gap = { requirement: string; answer: string }
export type AskThem = { question: string; posting: string | null }

export type PrepBoardModel = {
  brief: string | null
  /** The one thing most likely to cost the user this round; `null` when the sheet names none. */
  watchOut: string | null
  likely: Question[]
  /** One question per line of the CV. */
  probes: Question[]
  gaps: Gap[]
  /** The sheet says that nothing important is missing. */
  noGaps: boolean
  askThem: AskThem[]
  /** Markdown that belongs to none of the above (the user's additions). */
  rest: string
}

type Section = 'brief' | 'watchOut' | 'probes' | 'gaps' | 'likely' | 'ask' | 'rest'

const SECTIONS: [RegExp, Section][] = [
  [/^the round in short$/i, 'brief'],
  [/^watch out for$/i, 'watchOut'],
  [/^they.ll probe these lines$/i, 'probes'],
  [/^gaps\b/i, 'gaps'],
  [/^likely questions$/i, 'likely'],
  [/^questions to ask them$/i, 'ask'],
]

const HEADING = /^#{1,6}\s+(.*?)\s*$/
const CV_LINE = /^\*\*“(.+)”\*\*(?:\s+_\((.+)\)_)?\s*$/
const FIELD = /^[-*]\s+\*\*(Q|A|In short):\*\*\s*(.*)$/
const LIKELY = /^\*\*Q:\s*(.+?)\*\*\s*$/
const KEY = /^_In short:_\s*(.+)$/
const CITED_CV = /^_Your CV:_\s*“(.+)”(?:\s+_\((.+)\)_)?\s*$/
const GAP = /^[-*]\s+\*\*(.+?):?\*\*:?\s*(.*)$/
const ASK = /^(?:\d+[.)]|[-*])\s+(.+)$/
const NO_GAPS = /^Nothing important: your record covers what the posting asks for\.$/
const POSTING = /\s*_Posting:_\s*“(.+)”\s*$/
const NOTE = /\[([^\]]*)\]\((#\/[^)\s]+)\)/g
const NOTES = /\s*_Your notes:_\s*((?:\[[^\]]*\]\(#\/[^)\s]+\)(?:,\s*)?)+)$/

/** A line without the passage of the posting quoted at its end. */
function takePosting(line: string): { text: string; posting: string | null } {
  const m = line.match(POSTING)
  return m ? { text: line.slice(0, m.index), posting: m[1] } : { text: line, posting: null }
}

/** Adds a line of a question's block to it: what it is based on, or a line of the answer. */
function addTo(q: Question, line: string) {
  let m: RegExpMatchArray | null
  if (!q.key && (m = line.match(KEY))) {
    q.key = m[1]
    return
  }
  if (!q.cv && (m = line.match(CITED_CV))) {
    q.cv = { text: m[1], where: m[2] ?? null }
    return
  }
  let text = line
  if (!q.posting) {
    const taken = takePosting(text)
    q.posting = taken.posting
    text = taken.text
  }
  if ((m = text.match(NOTES))) {
    for (const [, label, href] of m[1].matchAll(NOTE)) q.notes.push({ label, href })
    text = text.slice(0, m.index)
  }
  if (text.trim() || !line.trim()) q.answer += `${q.answer && '\n'}${text}`
}

const newQuestion = (question: string, cv: CvLine | null = null): Question => ({
  question,
  key: null,
  answer: '',
  posting: null,
  cv,
  notes: [],
})

/** The sheet's sections; `null` when none of it can be read as one (rewritten by the user). */
export function parsePrepSheet(markdown: string): PrepBoardModel | null {
  const model: PrepBoardModel = {
    brief: null,
    watchOut: null,
    likely: [],
    probes: [],
    gaps: [],
    noGaps: false,
    askThem: [],
    rest: '',
  }
  const rest: string[] = []
  const brief: string[] = []
  const watchOut: string[] = []
  let section: Section = 'rest'
  // The probed CV line, until its question is read.
  let cvLine: { raw: string; cv: CvLine; used: boolean } | null = null
  // The question or gap that the next lines add to.
  let question: Question | null = null
  let gap: Gap | null = null

  const leaveCvLine = () => {
    if (cvLine && !cvLine.used) rest.push(cvLine.raw, '')
    cvLine = null
  }

  for (const line of markdown.split('\n').map((l) => l.trimEnd())) {
    let m: RegExpMatchArray | null
    if ((m = line.match(HEADING))) {
      leaveCvLine()
      question = null
      gap = null
      const title = m[1]
      section = SECTIONS.find(([re]) => re.test(title))?.[1] ?? 'rest'
      if (section === 'rest') rest.push('', line)
      continue
    }
    if (section === 'brief') {
      brief.push(line)
    } else if (section === 'watchOut') {
      watchOut.push(line)
    } else if (section === 'probes') {
      if ((m = line.match(CV_LINE))) {
        leaveCvLine()
        question = null
        cvLine = { raw: line, cv: { text: m[1], where: m[2] ?? null }, used: false }
      } else if ((m = line.match(FIELD)) && m[1] === 'Q') {
        question = newQuestion(m[2], cvLine?.cv ?? null)
        if (cvLine) cvLine.used = true
        model.probes.push(question)
      } else if (question) {
        if (m && m[1] === 'In short' && !question.key) question.key = m[2]
        else addTo(question, m && m[1] === 'A' ? m[2] : line)
      } else {
        rest.push(line)
      }
    } else if (section === 'likely') {
      if ((m = line.match(LIKELY))) {
        question = newQuestion(m[1])
        model.likely.push(question)
      } else if (question) {
        addTo(question, line)
      } else {
        rest.push(line)
      }
    } else if (section === 'gaps') {
      if ((m = line.match(GAP))) {
        // The passage of the posting is not shown: the requirement says enough.
        gap = { requirement: m[1], answer: takePosting(m[2]).text }
        model.gaps.push(gap)
      } else if (NO_GAPS.test(line)) {
        model.noGaps = true
      } else if (gap) {
        gap.answer += `\n${line}`
      } else {
        rest.push(line)
      }
    } else if (section === 'ask') {
      if ((m = line.match(ASK))) {
        const { text, posting } = takePosting(m[1])
        model.askThem.push({ question: text, posting })
      } else {
        rest.push(line)
      }
    } else {
      rest.push(line)
    }
  }
  leaveCvLine()

  for (const item of [...model.likely, ...model.probes, ...model.gaps]) item.answer = item.answer.trim()
  model.brief = brief.join('\n').trim() || null
  model.watchOut = watchOut.join('\n').trim() || null
  model.rest = rest.join('\n').trim()
  const read = model.likely.length + model.probes.length + model.gaps.length + model.askThem.length
  return read > 0 ? model : null
}
