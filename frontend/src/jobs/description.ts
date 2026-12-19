/** A part of a job description, recognized from its plain text (see `parseDescription`). */
export type Block =
  | { kind: 'facts'; facts: { label: string; value: string }[] }
  | { kind: 'heading'; text: string }
  | { kind: 'list'; items: string[] }
  | { kind: 'paragraph'; label?: string; text: string }

const FACT = /^(\p{Lu}[^:]{0,39}): (.+)$/u
const BULLET = /^[-–•*]\s+(.+)$/
/** Section labels the source parsers write themselves; prose usually follows. */
const PROSE_LABEL = /^(Description|Requirements Description):$/
const MAX_ITEM = 200

function isHeading(line: string): boolean {
  if (line.length > 70) return false
  if (/[:?]$/.test(line)) return true
  // "NICE TO HAVE", but not an acronym such as "AWS" or "B2B".
  return /^[\p{Lu}\s/&-]+$/u.test(line) && (line.match(/\p{Lu}/gu)?.length ?? 0) >= 4
}

/**
 * The structure of a scraped description: "Label: value" lines at its top, headings
 * ("Requirements:"), "- " bullets and paragraphs. Most sites' own lists arrive as plain lines,
 * so three or more short lines right after a heading count as a list too. Nothing is dropped.
 */
export function parseDescription(text: string): Block[] {
  const lines: string[] = []
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    // Punctuation cut off from the line it ended, e.g. by a bold word before it.
    if (/^[.,;)]/.test(line) && lines.at(-1)) lines[lines.length - 1] += line
    else lines.push(line)
  }

  const blocks: Block[] = []
  let i = 0
  const facts: { label: string; value: string }[] = []
  for (; i < lines.length; i++) {
    const match = FACT.exec(lines[i])
    if (!match) break
    facts.push({ label: match[1], value: match[2] })
  }
  if (facts.length > 0) blocks.push({ kind: 'facts', facts })

  while (i < lines.length) {
    const line = lines[i]
    if (!line) {
      i++
      continue
    }
    if (BULLET.test(line)) {
      const items: string[] = []
      for (let m; i < lines.length && (m = BULLET.exec(lines[i])); i++) items.push(m[1])
      blocks.push({ kind: 'list', items })
      continue
    }
    i++
    if (!isHeading(line)) {
      const fact = FACT.exec(line)
      blocks.push(fact ? { kind: 'paragraph', label: fact[1], text: fact[2] } : { kind: 'paragraph', text: line })
      continue
    }
    blocks.push({ kind: 'heading', text: line.replace(/:$/, '') })
    if (PROSE_LABEL.test(line)) continue
    let end = i
    while (
      end < lines.length &&
      lines[end] &&
      lines[end].length <= MAX_ITEM &&
      !isHeading(lines[end]) &&
      !BULLET.test(lines[end])
    ) {
      end++
    }
    if (end - i >= 3) {
      blocks.push({ kind: 'list', items: lines.slice(i, end) })
      i = end
    }
  }
  return blocks
}
