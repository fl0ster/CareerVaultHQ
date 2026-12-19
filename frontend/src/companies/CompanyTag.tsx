import { Fragment, useState } from 'react'
import CompanyLink from '../applications/CompanyLink.tsx'
import { PickerPill } from '../applications/StatusBadge.tsx'
import { describeError } from '../cv/api.ts'
import { type CompanyStats, OUTCOMES, useCompanyApplicationStats } from './applicationStats.ts'
import { COMPANY_TAGS, nextTag, setCompanyTag, tagInfo, useCompanyFilteredOut, useCompanyTag } from './tags.ts'
import './tags.css'

type Props = {
  companyId: string | null | undefined
  /** The tag as loaded from the server; changes made in this session take precedence. */
  tag: string | null | undefined
  /** When given, the company name is shown inside the pill, between the tag icon and the stats. */
  name?: string
  /** Opens the company popup when the name is clicked. */
  onOpenCompany?: (companyId: string) => void
  /** The company's "filter out" flag as loaded from the server (changes made in this session
   * take precedence): the name is crossed out. */
  filteredOut?: boolean
}

const NONE = ''

const pill = (key: string) => {
  const info = tagInfo(key)
  return info ? (
    <span className={`badge company-tag tag-${info.key}`}>
      <span aria-hidden="true">{info.icon}</span> {info.label}
    </span>
  ) : (
    <span className="badge company-tag none">
      <span aria-hidden="true">☆</span> No tag
    </span>
  )
}

const OPTIONS = [...COMPANY_TAGS.map((t) => t.key), NONE].map((key) => ({
  key,
  text: tagInfo(key)?.label ?? 'no tag',
  label: pill(key),
}))

/** The applications by outcome and the positions held, or null without any. */
function statsBadges(stats: CompanyStats) {
  const shown = OUTCOMES.filter((o) => (stats[o.key] ?? 0) > 0)
  if (!shown.length) return null
  return (
    <span className="company-app-stats">
      {shown.map((o) => (
        <span key={o.key} className={`company-app-stat ${o.key.toLowerCase()}`} title={`${o.label}: ${stats[o.key]}`}>
          <span className="company-app-stat-icon" aria-hidden="true">
            {o.icon}
          </span>
          {stats[o.key]}
        </span>
      ))}
    </span>
  )
}

/** The company's tag and stats as a pill that only shows them, for a list to pick a company from. */
export function CompanyPill({ companyId, tag }: { companyId: string; tag: string | null }) {
  const info = tagInfo(useCompanyTag(companyId, tag))
  const stats = statsBadges(useCompanyApplicationStats(companyId))
  return (
    <span className={`badge company-tag ${info ? `tag-${info.key}` : 'none'} app-status-control`}>
      <span className={stats ? 'app-status-main' : 'app-status-main alone'} title={info?.label ?? 'No tag'}>
        <span aria-hidden="true">{info?.icon ?? '☆'}</span>
        <span className="visually-hidden">{info?.label ?? 'No tag'}</span>
      </span>
      {stats && <span className="app-status-sep" aria-hidden="true" />}
      {stats}
    </span>
  )
}

/** The company's tag pill. With `name`, the pill reads: tag icon | company name | stats. Clicking
 * the tag cycles the tag (none → each tag → none); the right part counts the applications to the
 * company by outcome and the positions held there (💼), when there are any. Safe to use inside
 * another button. Renders nothing without a company id. */
export function CompanyTagBadge({ companyId, tag, name, onOpenCompany, filteredOut }: Props) {
  const current = useCompanyTag(companyId, tag)
  const isFilteredOut = useCompanyFilteredOut(companyId, filteredOut)
  const [error, setError] = useState<string | null>(null)
  const stats = useCompanyApplicationStats(companyId)
  if (companyId == null) return null

  const info = tagInfo(current)
  const select = async (key: string) => {
    setError(null)
    try {
      await setCompanyTag(companyId, key || null, current)
    } catch (err) {
      setError(describeError(err))
    }
  }

  const statsEl = statsBadges(stats)
  const nameEl =
    name != null ? (
      <span
        className={isFilteredOut ? 'company-tag-name filtered-out' : 'company-tag-name'}
        title={isFilteredOut ? `${name} — filtered out of To decide` : name}
      >
        {onOpenCompany ? <CompanyLink name={name} companyId={companyId} onOpen={onOpenCompany} /> : name}
      </span>
    ) : null
  // The parts right of the tag icon, each after a divider (PickerPill draws the first one).
  const parts = [nameEl, statsEl].filter((p) => p != null)
  const extra = parts.length
    ? parts.map((part, i) => (
        <Fragment key={i}>
          {i > 0 && <span className="app-status-sep" aria-hidden="true" />}
          {part}
        </Fragment>
      ))
    : null
  const tagTitle = info ? info.label : 'No tag'

  // Clicks anywhere on the pill (name, stats, dividers, error) stay here instead of reaching an
  // enclosing row button.
  return (
    <span className="company-tag-wrap" onClick={(e) => e.stopPropagation()}>
      <PickerPill
        className={`badge company-tag ${info ? `tag-${info.key}` : 'none'}`}
        options={OPTIONS}
        currentKey={current ?? NONE}
        nextKey={nextTag(current) ?? NONE}
        onSelect={select}
        extra={extra}
        title={error ? `Could not save the tag: ${error}` : `${tagTitle} — click to change`}
      >
        <span aria-hidden="true">{info?.icon ?? '☆'}</span>
        <span className="visually-hidden">{tagTitle}</span>
      </PickerPill>
      {error && <span className="error company-tag-error"> Not saved</span>}
    </span>
  )
}
