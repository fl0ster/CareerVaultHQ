import type { ReactNode } from 'react'

/** What a prep sheet asks the candidate to fill in: the journal had no story for it. */
const YOUR_EXAMPLE = '[your example]'

/** Inline marks, earliest match wins: a link inside the app (`#/...` only: the sheet's journal
 * citations), **bold**, _italic_ and the `[your example]` placeholder. */
const INLINE = /\[([^\]]+)\]\((#\/[^)\s]+)\)|\*\*(.+?)\*\*|(?<![\w])_([^_\n]+?)_(?![\w])|\[your example\]/

/** The only mark in text the user wrote: the rest stays as typed. */
const PLACEHOLDER = /\[your example\]/

function inline(text: string, key = 'i', marks = INLINE): ReactNode[] {
  const out: ReactNode[] = []
  let rest = text
  let n = 0
  while (rest) {
    const m = marks.exec(rest)
    if (!m) {
      out.push(rest)
      break
    }
    if (m.index > 0) out.push(rest.slice(0, m.index))
    const k = `${key}-${n++}`
    if (m[1] !== undefined) {
      out.push(
        <a key={k} href={m[2]} className="prep-cite">
          {inline(m[1], k)}
        </a>,
      )
    } else if (m[3] !== undefined) {
      out.push(<strong key={k}>{inline(m[3], k)}</strong>)
    } else if (m[4] !== undefined) {
      out.push(<em key={k}>{inline(m[4], k)}</em>)
    } else {
      out.push(
        <mark key={k} className="prep-yours" title="No journal note covers this: add a story of your own">
          {YOUR_EXAMPLE}
        </mark>,
      )
    }
    rest = rest.slice(m.index + m[0].length)
  }
  return out
}

type Block =
  | { kind: 'heading'; text: string }
  | { kind: 'ul' | 'ol'; items: string[] }
  | { kind: 'p'; lines: string[] }

const HEADING = /^#{1,6}\s+(.*)$/
const BULLET = /^\s*[-*]\s+(.*)$/
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/

/** The sheet's lines grouped into headings, lists and paragraphs. */
function blocks(text: string): Block[] {
  const out: Block[] = []
  for (const line of text.split('\n')) {
    const last = out[out.length - 1]
    let m: RegExpMatchArray | null
    if (!line.trim()) {
      out.push({ kind: 'p', lines: [] }) // a break: the next line starts a new block
    } else if ((m = line.match(HEADING))) {
      out.push({ kind: 'heading', text: m[1] })
    } else if ((m = line.match(BULLET)) || (m = line.match(NUMBERED))) {
      const kind = BULLET.test(line) ? 'ul' : 'ol'
      if (last?.kind === kind) last.items.push(m[1])
      else out.push({ kind, items: [m[1]] })
    } else if (last?.kind === 'p') {
      last.lines.push(line)
    } else {
      out.push({ kind: 'p', lines: [line] })
    }
  }
  return out.filter((b) => b.kind !== 'p' || b.lines.length > 0)
}

/** An answer: its first line, when more follows, is the point to land and stands out. `own`: the
 * user wrote it. */
export function PrepAnswer({ text, own }: { text: string; own: boolean }) {
  const marks = own ? PLACEHOLDER : INLINE
  const end = text.indexOf('\n')
  if (end < 0) return <>{inline(text, 'a', marks)}</>
  return (
    <>
      <strong className="prep-key">{inline(text.slice(0, end), 'k', marks)}</strong>
      {inline(text.slice(end + 1), 'a', marks)}
    </>
  )
}

/** A prep sheet's Markdown (the small subset the sheet uses), rendered as React elements: no
 * HTML is ever injected, and only links within the app are made clickable. */
export default function PrepMarkdown({ text }: { text: string }) {
  return (
    <div className="prep-md">
      {blocks(text).map((b, i) => {
        const k = `b${i}`
        if (b.kind === 'heading') return <h4 key={k}>{inline(b.text, k)}</h4>
        if (b.kind === 'p')
          return (
            <p key={k}>
              {b.lines.map((line, j) => (
                <span key={j}>
                  {j > 0 && <br />}
                  {inline(line, `${k}-${j}`)}
                </span>
              ))}
            </p>
          )
        const List = b.kind
        return (
          <List key={k}>
            {b.items.map((item, j) => (
              <li key={j}>{inline(item, `${k}-${j}`)}</li>
            ))}
          </List>
        )
      })}
    </div>
  )
}
