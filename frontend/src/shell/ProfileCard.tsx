import { type CSSProperties, useEffect, useState } from 'react'
import { UserRound } from 'lucide-react'
import { candidateDetailsStore, isProfileComplete, loadCandidateDetails } from '../candidate-profile/store.ts'
import { openUpdate, useUpdates } from '../updates/store.ts'
import { DASHBOARD_PAGE, type PageId, pageHref } from './nav.ts'
import { type Glow, photoGlow } from './photoPalette.ts'
import { useStore } from './store.ts'

type Props = {
  /** The dashboard is on screen: the card itself is the current page. */
  dashboardActive: boolean
  collapsed: boolean
  onNavigate: (id: PageId) => void
}

const greeting = (hour = new Date().getHours()) =>
  hour < 5 ? 'Good night' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'

const initials = (first: string, last: string) => `${first.trim().charAt(0)}${last.trim().charAt(0)}`.toUpperCase()

/**
 * The card at the top of the side menu: the user's picture and name. Clicking the card opens
 * the dashboard; the personal details are edited in Settings.
 */
export default function ProfileCard({ dashboardActive, collapsed, onNavigate }: Props) {
  const details = useStore(candidateDetailsStore)
  const update = useUpdates().info

  useEffect(() => {
    // A failed load just leaves the card without a name; the Personal details tab reports errors.
    loadCandidateDetails().catch(() => {})
  }, [])

  // The colours of the picture, keyed by it so a changed photo never shows the old glow.
  const photo = details?.photo
  const [glow, setGlow] = useState<{ photo: string; glow: Glow | null }>()
  useEffect(() => {
    if (!photo) return
    let live = true
    photoGlow(photo).then((g) => live && setGlow({ photo, glow: g }))
    return () => {
      live = false
    }
  }, [photo])
  const colours = photo && glow?.photo === photo ? glow.glow : null

  const complete = isProfileComplete(details)
  const name = complete ? `${details!.first_name.trim()} ${details!.last_name.trim()}` : 'Set up your profile'
  const loading = details === undefined

  return (
    <div
      className={`profile-card${dashboardActive ? ' active' : ''}${loading ? ' loading' : ''}`}
      title={collapsed ? `${DASHBOARD_PAGE.label}: ${name}` : undefined}
    >
      {colours && (
        <span
          className="profile-bg"
          aria-hidden="true"
          style={
            { '--glow-1': colours[0], '--glow-2': colours[1], '--glow-3': colours[2] } as CSSProperties
          }
        >
          <span className="profile-grain" />
        </span>
      )}
      {/* Covers the whole card: the card is the way to the dashboard. */}
      <a
        href={pageHref(DASHBOARD_PAGE.id)}
        className="profile-card-link"
        aria-current={dashboardActive ? 'page' : undefined}
        aria-label={DASHBOARD_PAGE.label}
        onClick={(e) => {
          e.preventDefault()
          onNavigate(DASHBOARD_PAGE.id)
        }}
      />
      {update && (
        <span className="update-ribbon-clip">
          <button
            type="button"
            className="update-ribbon"
            aria-haspopup="dialog"
            aria-label={`New version ${update.latest} available: how to update`}
            title={`New version ${update.latest} available`}
            onClick={openUpdate}
          >
            New version
          </button>
        </span>
      )}
      <span className="profile-avatar" aria-hidden="true">
        {details?.photo ? (
          <img src={details.photo} alt="" />
        ) : complete ? (
          initials(details!.first_name, details!.last_name)
        ) : (
          <UserRound size={20} strokeWidth={1.8} />
        )}
      </span>
      <span className="profile-text">
        {complete && <span className="profile-sub">{greeting()},</span>}
        {complete ? (
          <span className="profile-name">
            <span>{details!.first_name.trim()}</span>
            <span>{details!.last_name.trim()}</span>
          </span>
        ) : (
          <span className="profile-name">
            <span>{loading ? ' ' : name}</span>
          </span>
        )}
        {!complete && <span className="profile-sub">Dashboard</span>}
      </span>
    </div>
  )
}
