import '../interviews/interviews.css'
import './offers.css'
import { useMemo } from 'react'
import { type Application, OFFER_STATUS, notifyApplicationsChanged } from '../applications/api.ts'
import ApplicationsLayout from '../applications/ApplicationsLayout.tsx'
import { type ApplicationPageProps, useApplicationList } from '../applications/useApplicationList.ts'
import { pageHref } from '../shell/nav.ts'
import OfferCard from './OfferCard.tsx'
import { type Lead, compareOffers } from './offerComparison.ts'

const NO_LEADS: ReadonlySet<Lead> = new Set()

/** Applications with an offer, as cards, each answered right from its card and marked where
 * it leads the other offers. */
export default function OffersPage({ detailId, version, onOpen, onBack, onCrumbsChange }: ApplicationPageProps) {
  const list = useApplicationList({ status: OFFER_STATUS, detailId, version, onBack, onCrumbsChange })
  const { applications, setApplications } = list
  const offers = useMemo(() => (applications ?? []).filter((a) => a.status?.key === OFFER_STATUS), [applications])
  const leads = useMemo(() => compareOffers(offers), [offers])
  // The recommendation helps weigh offers against each other; with a single offer it lives
  // only in the application's Recommendation tab.
  const showGrowth = offers.length > 1

  /** An offer was accepted from a card: it leaves the offers, and the page moves on to the
   * position it became in My Career. */
  const accepted = (updated: Application) => {
    setApplications((prev) => prev?.filter((a) => a.id !== updated.id) ?? prev)
    notifyApplicationsChanged()
    window.location.hash = pageHref('work-history', updated.work_history_id)
  }

  /** An offer was declined from a card: it leaves the offers. */
  const declined = (updated: Application) => {
    setApplications((prev) => prev?.filter((a) => a.id !== updated.id) ?? prev)
    notifyApplicationsChanged()
  }

  return (
    <ApplicationsLayout
      list={list}
      onOpen={onOpen}
      onBack={onBack}
      emptyText="No offers yet. When a company makes you an offer, set that application's status to Offer and it lands here, ready to compare."
      renderList={(items, onOpenCompany) => (
        <ul className="offer-grid">
          {items.map((a) => (
            <li key={a.id}>
              <OfferCard
                application={a}
                statuses={list.statuses}
                leads={leads.get(a.id) ?? NO_LEADS}
                showGrowth={showGrowth}
                onOpen={onOpen}
                onOpenCompany={onOpenCompany}
                onAccepted={accepted}
                onDeclined={declined}
                onChange={list.replace}
                onError={list.setError}
              />
            </li>
          ))}
        </ul>
      )}
    />
  )
}
