import type { ReactNode } from 'react'
import { Banknote, CalendarDays, Hourglass, Layers, MapPin, Route } from 'lucide-react'
import {
  type Application,
  type ApplicationStatus,
  APPLIED_STATUS,
  OFFER_STATUS,
  WORK_MODES,
  formatDay,
  formatSalary,
  heldRounds,
  offerEvent,
  serverDate,
} from '../applications/api.ts'
import ApplicationStatusControl from '../applications/ApplicationStatusControl.tsx'
import { AcceptOfferButton, DeclineOfferButton } from '../applications/OfferActions.tsx'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import { formatShortDay, relativeDay } from '../interviews/interviewRounds.ts'
import { CardOpenButton } from '../shell/OpenChevron.tsx'
import { openOnClick } from '../shell/openOnClick.ts'
import CareerGrowth from './CareerGrowth.tsx'
import { type Lead, salaryOf } from './offerComparison.ts'

type Props = {
  application: Application
  statuses: ApplicationStatus[]
  /** What this offer leads the other offers on. */
  leads: ReadonlySet<Lead>
  onOpen: (id: number) => void
  onOpenCompany: (id: number) => void
  onAccepted: (updated: Application) => void
  onDeclined: (updated: Application) => void
  onChange: (updated: Application) => void
  onError: (message: string) => void
}

const DAY_MS = 86_400_000

/** Whole days between two dates (calendar days in local time). */
const daysBetween = (from: Date, to: Date) =>
  Math.round(
    (Date.UTC(to.getFullYear(), to.getMonth(), to.getDate()) -
      Date.UTC(from.getFullYear(), from.getMonth(), from.getDate())) /
      DAY_MS,
  )

/** One fact of the offer: an icon and label over its value, with a tag when it leads. */
function Fact({
  icon,
  label,
  lead,
  wide = false,
  children,
}: {
  icon: ReactNode
  label: string
  lead?: string | false
  wide?: boolean
  children: ReactNode
}) {
  return (
    <div className={`offer-fact${wide ? ' wide' : ''}`}>
      <dt className="offer-fact-label">
        {icon}
        {label}
        {lead && <span className="offer-lead">{lead}</span>}
      </dt>
      <dd>{children}</dd>
    </div>
  )
}

/** An application with an offer: the job and the decision up top, then the facts to weigh it
 * against the other offers. */
export default function OfferCard({
  application: a,
  statuses,
  leads,
  onOpen,
  onOpenCompany,
  onAccepted,
  onDeclined,
  onChange,
  onError,
}: Props) {
  const isOffer = a.status?.key === OFFER_STATUS
  const salary = formatSalary(salaryOf(a))
  const mode = WORK_MODES.find((m) => m.key === (a.work_mode_override ?? a.parsed_work_mode))?.label
  const offer = offerEvent(a)
  const offeredAt = offer ? serverDate(offer.occurred_at) : null
  const rounds = heldRounds(a).length
  const applied = a.events.find((e) => e.status.key === APPLIED_STATUS)
  const processDays = offeredAt ? daysBetween(serverDate(applied?.occurred_at ?? a.created_at), offeredAt) : null
  const tech = a.technologies
  const techTotal = tech ? tech.matched.length + tech.missing.length : 0

  return (
    <article className="iv-card offer-card clickable-card" onClick={openOnClick(() => onOpen(a.id))}>
      <header className="iv-card-head">
        <div className="iv-card-title">
          <button type="button" className="iv-card-job item-title" onClick={() => onOpen(a.id)}>
            {a.job.title ?? a.job.link}
          </button>
          <div className="iv-card-meta">
            {a.job.company && (
              <CompanyTagBadge
                companyId={a.job.company_id}
                tag={a.job.company_tag}
                name={a.job.company}
                onOpenCompany={onOpenCompany}
              />
            )}
          </div>
        </div>
        {/* The decision sits top right, left of the open chevron, like the interview cards' status. */}
        <div className="iv-card-head-actions" data-no-open>
          {isOffer ? (
            <>
              <DeclineOfferButton application={a} onDeclined={onDeclined} />
              <AcceptOfferButton application={a} onAccepted={onAccepted} onError={onError} />
            </>
          ) : (
            <ApplicationStatusControl application={a} statuses={statuses} onChange={onChange} onError={onError} />
          )}
          <CardOpenButton label="Open application" onOpen={() => onOpen(a.id)} />
        </div>
      </header>

      <dl className="offer-facts">
        <CareerGrowth application={a} leads={leads.has('growth')} onChange={onChange} />

        <Fact icon={<Banknote size={13} aria-hidden="true" />} label="Salary" lead={leads.has('pay') && 'Highest'}>
          {salary || <span className="muted">Not stated</span>}
        </Fact>
        <Fact icon={<MapPin size={13} aria-hidden="true" />} label="Work mode">
          {mode ?? <span className="muted">Not stated</span>}
        </Fact>
        <Fact icon={<CalendarDays size={13} aria-hidden="true" />} label="Start" lead={leads.has('start') && 'Soonest'}>
          {a.start_date ? formatDay(a.start_date) : <span className="muted">Not agreed yet</span>}
        </Fact>
        <Fact icon={<Hourglass size={13} aria-hidden="true" />} label="Offer received">
          {offeredAt ? (
            <>
              {formatShortDay(offeredAt)} <span className="offer-fact-sub">{relativeDay(offeredAt)}</span>
            </>
          ) : (
            <span className="muted">Unknown</span>
          )}
        </Fact>
        <Fact icon={<Route size={13} aria-hidden="true" />} label="Process" wide>
          {rounds > 0 ? `${rounds} interview round${rounds === 1 ? '' : 's'}` : 'No interview rounds'}
          {processDays != null && processDays >= 0 && (
            <span className="offer-fact-sub">
              {' · '}
              {processDays === 0 ? 'offer the same day' : `${processDays} day${processDays === 1 ? '' : 's'} from applying to offer`}
            </span>
          )}
        </Fact>
        {tech && techTotal > 0 && (
          <Fact
            icon={<Layers size={13} aria-hidden="true" />}
            label="Tech stack"
            lead={leads.has('stack') && 'Best match'}
            wide
          >
            <span>
              {tech.matched.length} of {techTotal} you've used
            </span>
            <span className="offer-stack-meter" aria-hidden="true">
              <span style={{ width: `${(tech.matched.length / techTotal) * 100}%` }} />
            </span>
            {tech.missing.length > 0 && (
              <span className="offer-stack-new">
                <span className="offer-fact-sub">New to you:</span>
                {tech.missing.map((name) => (
                  <span key={name} className="offer-chip">
                    {name}
                  </span>
                ))}
              </span>
            )}
          </Fact>
        )}
        {offer?.note && (
          <Fact icon={<span aria-hidden="true">“</span>} label="Offer note" wide>
            <span className="offer-note">{offer.note}</span>
          </Fact>
        )}
      </dl>
    </article>
  )
}
