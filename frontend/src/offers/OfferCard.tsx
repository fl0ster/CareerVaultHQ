import type { ReactNode } from 'react'
import { Banknote, Layers, MapPin } from 'lucide-react'
import {
  type Application,
  type ApplicationStatus,
  OFFER_STATUS,
  WORK_MODES,
  formatSalary,
  offerEvent,
} from '../applications/api.ts'
import ApplicationStatusControl from '../applications/ApplicationStatusControl.tsx'
import { AcceptOfferButton, DeclineOfferButton } from '../applications/OfferActions.tsx'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import { CardOpenButton } from '../shell/OpenChevron.tsx'
import { openOnClick } from '../shell/openOnClick.ts'
import CareerGrowth from './CareerGrowth.tsx'
import { type Lead, salaryOf } from './offerComparison.ts'

type Props = {
  application: Application
  statuses: ApplicationStatus[]
  /** What this offer leads the other offers on. */
  leads: ReadonlySet<Lead>
  /** Show the career-growth recommendation: only worth it beside other offers to weigh. */
  showGrowth: boolean
  onOpen: (id: number) => void
  onOpenCompany: (id: string) => void
  onAccepted: (updated: Application) => void
  onDeclined: (updated: Application) => void
  onChange: (updated: Application) => void
  onError: (message: string) => void
}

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
  showGrowth,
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
  const tech = a.technologies
  const techTotal = tech ? tech.matched.length + tech.missing.length : 0

  return (
    <article data-vt={a.id} className="iv-card offer-card clickable-card" onClick={openOnClick(() => onOpen(a.id))}>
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
        <div className="iv-card-head-actions" data-no-open>
          {!isOffer && (
            <ApplicationStatusControl application={a} statuses={statuses} onChange={onChange} onError={onError} />
          )}
          <CardOpenButton label="Open application" onOpen={() => onOpen(a.id)} />
        </div>
      </header>

      <dl className="offer-facts">
        <Fact icon={<Banknote size={13} aria-hidden="true" />} label="Salary" lead={leads.has('pay') && 'Highest'}>
          {salary || <span className="muted">Not stated</span>}
        </Fact>
        <Fact icon={<MapPin size={13} aria-hidden="true" />} label="Work mode">
          {mode ?? <span className="muted">Not stated</span>}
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
        {showGrowth && <CareerGrowth application={a} leads={leads.has('growth')} onChange={onChange} />}
      </dl>

      {/* The decision closes the card, centred under the facts it weighs. */}
      {isOffer && (
        <footer className="offer-decision" data-no-open>
          <DeclineOfferButton application={a} onDeclined={onDeclined} />
          <AcceptOfferButton application={a} onAccepted={onAccepted} onError={onError} />
        </footer>
      )}
    </article>
  )
}
