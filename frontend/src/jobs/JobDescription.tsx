import { Fragment } from 'react'
import { parseDescription } from './description.ts'

type Props = {
  text: string
  /** Values the page shows already (title, company): facts repeating them are left out. */
  shown: (string | null)[]
}

/** A job's scraped plain-text description, laid out as facts, headings, lists and paragraphs. */
export default function JobDescription({ text, shown }: Props) {
  return (
    <div className="job-text">
      {parseDescription(text).map((block, i) => {
        switch (block.kind) {
          case 'facts': {
            const facts = block.facts.filter((f) => !shown.includes(f.value))
            return (
              facts.length > 0 && (
                <dl key={i} className="job-facts">
                  {facts.map((f, j) => (
                    <Fragment key={j}>
                      <dt>{f.label}</dt>
                      <dd>{f.value}</dd>
                    </Fragment>
                  ))}
                </dl>
              )
            )
          }
          case 'heading':
            return <h3 key={i}>{block.text}</h3>
          case 'list':
            return (
              <ul key={i}>
                {block.items.map((item, j) => (
                  <li key={j}>{item}</li>
                ))}
              </ul>
            )
          case 'paragraph':
            return (
              <p key={i}>
                {block.label && <strong>{block.label}: </strong>}
                {block.text}
              </p>
            )
        }
      })}
    </div>
  )
}
