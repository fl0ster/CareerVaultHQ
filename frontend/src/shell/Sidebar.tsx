import { ChevronRight, Coffee } from 'lucide-react'
import { PathLink } from '../auth/PathLink.tsx'
import { useAuth } from '../auth/session.ts'
import { getExtensions } from '../extensions.ts'
import Magpie from '../mascot/Magpie.tsx'
import ProfileCard from './ProfileCard.tsx'
import ThemeSwitch from './ThemeSwitch.tsx'
import { prepHref } from '../interviews/prepReturn.ts'
import { openSupport, useSupport } from '../support/store.ts'
import type { InterviewBookmark } from './api.ts'
import {
  DASHBOARD_PAGE,
  NAV_SECTIONS,
  type NavGroup,
  type NavItem,
  type PageId,
  SETTINGS,
  findPage,
  isGroup,
} from './nav.ts'
import { useStoredState } from './useStoredState.ts'
import type { Theme } from './useTheme.ts'

type Badges = Partial<
  Record<
    PageId,
    {
      count: number
      title: string
      /** Something for the user (new jobs to review, an overdue journal): a sun counter with the magpie peeking out. */
      magpie?: boolean
    }
  >
>

type Props = {
  active: PageId
  onNavigate: (id: PageId) => void
  /** Opens a group (My Profile, Settings) on its last-used tab. */
  onOpenGroup: (id: NavGroup['id']) => void
  badges: Badges
  /** The bookmarked interview rounds, listed under Interviews. */
  bookmarks: InterviewBookmark[]
  /** Id of the interview round on screen (from the URL), if one is. */
  openRound: string | null
  mobileOpen: boolean
  onCloseMobile: () => void
  theme: Theme
  onThemeChange: (theme: Theme) => void
}

function PageLink({
  item,
  active,
  badge,
  marked,
  onNavigate,
}: {
  item: NavItem
  active: boolean
  badge?: Badges[PageId]
  /** Carries the bookmark: the tab in the page's colour that runs into the page. */
  marked: boolean
  onNavigate: (id: PageId) => void
}) {
  const Icon = item.icon
  return (
    <a
      href={`#/${item.id}`}
      className={`nav-item${active ? ' active' : ''}${marked ? ' bookmark' : ''}`}
      aria-current={marked ? 'page' : active ? 'true' : undefined}
      onClick={(e) => {
        e.preventDefault()
        onNavigate(item.id)
      }}
    >
      <Icon className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
      <span className="nav-label">{item.label}</span>
      {badge && badge.count > 0 && (
        <span
          className={`nav-pill${badge.magpie ? ' finds' : ''}`}
          title={badge.title}
          key={badge.count}
        >
          {badge.count}
          {badge.magpie && <Magpie head size={26} />}
          {badge.magpie && <span className="sr-only"> {badge.title}</span>}
        </span>
      )}
    </a>
  )
}

/** The Interviews entry with the bookmarked rounds under it, which its chevron shows or hides.
 * The open round carries the bookmark tab while the list shows it, else the entry does. */
function InterviewsEntry({
  item,
  active,
  badge,
  bookmarks,
  openRound,
  onNavigate,
  onCloseMobile,
}: {
  item: NavItem
  active: boolean
  badge?: Badges[PageId]
  bookmarks: InterviewBookmark[]
  openRound: string | null
  onNavigate: (id: PageId) => void
  onCloseMobile: () => void
}) {
  const [state, setState] = useStoredState('pica-interview-bookmarks', ['open', 'closed'], 'open')
  const open = state === 'open' && bookmarks.length > 0
  const isOpenRound = (b: InterviewBookmark) => String(b.event_id) === openRound
  const roundMarked = open && bookmarks.some(isOpenRound)
  return (
    <li className="nav-expandable">
      <PageLink item={item} active={active} marked={active && !roundMarked} badge={badge} onNavigate={onNavigate} />
      {bookmarks.length > 0 && (
        <button
          type="button"
          className="nav-toggle"
          aria-label="Bookmarked rounds"
          aria-expanded={open}
          title={open ? 'Hide bookmarked rounds' : 'Show bookmarked rounds'}
          onClick={() => setState(open ? 'closed' : 'open')}
        >
          <ChevronRight size={16} aria-hidden="true" />
        </button>
      )}
      {open && (
        <ul className="nav-sub" aria-label="Bookmarked rounds">
          {bookmarks.map((b) => {
            const current = isOpenRound(b)
            const label = b.title || `Round ${b.number}`
            const job = b.company ?? b.job_title
            return (
              <li key={b.event_id}>
                <a
                  href={prepHref(b.application_id, b.event_id)}
                  className={`nav-item${current ? ' active bookmark' : ''}`}
                  aria-current={current ? 'page' : undefined}
                  title={[label, b.job_title, b.company].filter(Boolean).join(' · ')}
                  onClick={(e) => {
                    if (e.metaKey || e.ctrlKey || e.shiftKey) return
                    onCloseMobile()
                    window.scrollTo({ top: 0 })
                  }}
                >
                  <span className="nav-label">
                    {label}
                    {job && <span className="nav-sub-job">{job}</span>}
                  </span>
                </a>
              </li>
            )
          })}
        </ul>
      )}
    </li>
  )
}

export default function Sidebar({
  active,
  onNavigate,
  onOpenGroup,
  badges,
  bookmarks,
  openRound,
  mobileOpen,
  onCloseMobile,
  theme,
  onThemeChange,
}: Props) {
  // A group (My Profile, Settings) is one entry that opens its last-used tab; the tabs are in the page.
  const activeGroup = findPage(active).group?.id ?? null
  // Entries a wrapping build adds (extensions.ts), each shown when it says so.
  const auth = useAuth()
  const extraLinks = getExtensions().sidebarLinks.filter((link) => link.show?.(auth) ?? true)
  // "Buy me a coffee" joins the menu once the first offer has been accepted.
  const { unlocked: supportUnlocked } = useSupport()

  const groupLink = (group: NavGroup) => {
    const current = group.id === activeGroup
    const Icon = group.icon
    return (
      <a
        href={`#/${group.items[0].id}`}
        className={`nav-item${current ? ' active bookmark' : ''}`}
        aria-current={current ? 'page' : undefined}
        onClick={(e) => {
          e.preventDefault()
          onOpenGroup(group.id)
        }}
      >
        <Icon className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
        <span className="nav-label">{group.label}</span>
      </a>
    )
  }

  return (
    <aside className={`sidebar${mobileOpen ? ' open' : ''}`} aria-label="Main menu">
      <div className="sidebar-head">
        <ProfileCard
          dashboardActive={active === DASHBOARD_PAGE.id}
          onNavigate={onNavigate}
        />
      </div>

      <nav className="sidebar-nav">
        {NAV_SECTIONS.map((section, i) => (
          <section key={section.label} className="nav-section" aria-labelledby={`nav-section-${i}`}>
            <h2 className="nav-section-label" id={`nav-section-${i}`}>
              <span>{section.label}</span>
            </h2>
            <ul className="nav-list">
              {section.nodes.map((node) => {
                if (node.id === 'interviews') {
                  return (
                    <InterviewsEntry
                      key={node.id}
                      item={node}
                      active={node.id === active}
                      badge={badges[node.id]}
                      bookmarks={bookmarks}
                      openRound={openRound}
                      onNavigate={onNavigate}
                      onCloseMobile={onCloseMobile}
                    />
                  )
                }
                if (!isGroup(node)) {
                  return (
                    <li key={node.id}>
                      <PageLink
                        item={node}
                        active={node.id === active}
                        marked={node.id === active}
                        badge={badges[node.id]}
                                      onNavigate={onNavigate}
                      />
                    </li>
                  )
                }
                return <li key={node.id}>{groupLink(node)}</li>
              })}
            </ul>
          </section>
        ))}

        <ul className="nav-list nav-bottom">
          <li>{groupLink(SETTINGS)}</li>
          {extraLinks.map((link) => (
            <li key={link.to}>
              <PathLink to={link.to} className="nav-item">
                {link.icon}
                <span className="nav-label">{link.label}</span>
              </PathLink>
            </li>
          ))}
          {supportUnlocked && (
            <li>
              <button
                type="button"
                className="nav-item"
                aria-haspopup="dialog"
                onClick={openSupport}
              >
                <Coffee className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
                <span className="nav-label">Buy me a coffee</span>
              </button>
            </li>
          )}
        </ul>
      </nav>

      <div className="sidebar-foot">
        <ThemeSwitch theme={theme} onChange={onThemeChange} />
      </div>
    </aside>
  )
}
