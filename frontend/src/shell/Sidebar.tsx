import { useState } from 'react'
import { ChevronRight, Coffee } from 'lucide-react'
import { PathLink } from '../auth/PathLink.tsx'
import { useAuth } from '../auth/session.ts'
import { getExtensions } from '../extensions.ts'
import Magpie from '../mascot/Magpie.tsx'
import ProfileCard from './ProfileCard.tsx'
import ThemeSwitch from './ThemeSwitch.tsx'
import { prepHref } from '../interviews/prepReturn.ts'
import { openSupport, useSupport } from '../support/store.ts'
import type { ApplicationBookmark, InterviewBookmark } from './api.ts'
import {
  DASHBOARD_PAGE,
  NAV_SECTIONS,
  type NavGroup,
  type NavItem,
  type PageId,
  SETTINGS,
  findPage,
  isGroup,
  pageHref,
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
  /** Listed under Applications. Undefined until loaded. */
  applicationBookmarks: ApplicationBookmark[] | undefined
  /** The bookmarked rounds, listed under Interviews. Undefined until loaded. */
  interviewBookmarks: InterviewBookmark[] | undefined
  /** The page and detail view on screen, as a link to it. */
  openHref: string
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

/** A bookmarked detail view, as its entry in the menu shows it. */
type BookmarkLink = {
  href: string
  label: string
  /** Second, quieter line. */
  sub: string | null
  title: string
}

const applicationLink = (b: ApplicationBookmark): BookmarkLink => {
  const label = b.job_title ?? 'Untitled job'
  return {
    href: pageHref('applications', b.application_id),
    label,
    sub: b.company,
    title: [label, b.company].filter(Boolean).join(' · '),
  }
}

const roundLink = (b: InterviewBookmark): BookmarkLink => {
  const label = b.title || `Round ${b.number}`
  return {
    href: prepHref(b.application_id, b.event_id),
    label,
    sub: b.company ?? b.job_title,
    title: [label, b.job_title, b.company].filter(Boolean).join(' · '),
  }
}

/** A bookmark in the list, while it slides in or out too. */
type BookmarkRow = { link: BookmarkLink; motion?: 'arriving' | 'leaving' }

/** The rows to show for the links. One added after the first load is `arriving` and a removed one
 * stays in its place as `leaving`, until `settle` is called for it. */
function useBookmarkRows(links: BookmarkLink[] | undefined) {
  const [seen, setSeen] = useState<string | null>(null)
  const [rows, setRows] = useState<BookmarkRow[]>([])
  const key = links && JSON.stringify(links)
  if (links && key !== undefined && key !== seen) {
    const next = links.map((link): BookmarkRow => {
      const old = rows.find((row) => row.link.href === link.href)
      const arriving = old ? old.motion !== undefined : seen !== null
      return { link, motion: arriving ? 'arriving' : undefined }
    })
    rows.forEach((row, i) => {
      if (links.some((link) => link.href === row.link.href)) return
      const above = i > 0 ? next.findIndex(({ link }) => link.href === rows[i - 1].link.href) : -1
      next.splice(above + 1, 0, { link: row.link, motion: 'leaving' })
    })
    setSeen(key)
    setRows(next)
  }

  /** Ends the motion of one row, or of all. */
  const settle = (href?: string) =>
    setRows((current) =>
      current
        .filter((row) => row.motion !== 'leaving' || (href !== undefined && row.link.href !== href))
        .map((row) => (href === undefined || row.link.href === href ? { link: row.link } : row)),
    )
  return { rows, settle }
}

/** A page's entry with its bookmarks under it, which its chevron shows or hides. The open one
 * carries the bookmark tab while the list shows it, else the page's entry does. */
function BookmarksEntry({
  item,
  active,
  badge,
  name,
  storageKey,
  links,
  openHref,
  onNavigate,
  onCloseMobile,
}: {
  item: NavItem
  active: boolean
  badge?: Badges[PageId]
  /** What the list holds: "bookmarked rounds". */
  name: string
  /** Where it is remembered whether the list is open. */
  storageKey: string
  /** Undefined until loaded. */
  links: BookmarkLink[] | undefined
  openHref: string
  onNavigate: (id: PageId) => void
  onCloseMobile: () => void
}) {
  const [state, setState] = useStoredState(storageKey, ['open', 'closed'], 'open')
  const { rows, settle } = useBookmarkRows(links)
  // Nothing moves in a closed list, so nothing there would end a motion
  if (state === 'closed' && rows.some((row) => row.motion)) settle()
  const open = state === 'open' && rows.length > 0
  const linkMarked = open && rows.some((row) => row.link.href === openHref)
  return (
    <li className="nav-expandable">
      <PageLink item={item} active={active} marked={active && !linkMarked} badge={badge} onNavigate={onNavigate} />
      {rows.length > 0 && (
        <button
          type="button"
          className="nav-toggle"
          aria-label={name[0].toUpperCase() + name.slice(1)}
          aria-expanded={open}
          title={`${open ? 'Hide' : 'Show'} ${name}`}
          onClick={() => {
            settle()
            setState(open ? 'closed' : 'open')
          }}
        >
          <ChevronRight size={16} aria-hidden="true" />
        </button>
      )}
      {open && (
        <ul className="nav-sub" aria-label={name[0].toUpperCase() + name.slice(1)}>
          {rows.map(({ link, motion }) => {
            const current = link.href === openHref
            return (
              <li
                key={link.href}
                className={motion}
                inert={motion === 'leaving'}
                onTransitionEnd={(e) => {
                  if (e.target === e.currentTarget && e.propertyName === 'height') settle(link.href)
                }}
              >
                <a
                  href={link.href}
                  className={`nav-item${current ? ' active bookmark' : ''}`}
                  aria-current={current ? 'page' : undefined}
                  title={link.title}
                  onClick={(e) => {
                    if (e.metaKey || e.ctrlKey || e.shiftKey) return
                    onCloseMobile()
                    window.scrollTo({ top: 0 })
                  }}
                >
                  <span className="nav-label">
                    {link.label}
                    {link.sub && <span className="nav-sub-job">{link.sub}</span>}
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
  applicationBookmarks,
  interviewBookmarks,
  openHref,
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

  const bookmarkLists: Partial<Record<PageId, { name: string; storageKey: string; links: BookmarkLink[] | undefined }>> = {
    applications: {
      name: 'bookmarked applications',
      storageKey: 'pica-application-bookmarks',
      links: applicationBookmarks?.map(applicationLink),
    },
    interviews: {
      name: 'bookmarked rounds',
      storageKey: 'pica-interview-bookmarks',
      links: interviewBookmarks?.map(roundLink),
    },
  }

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
                const bookmarks = isGroup(node) ? undefined : bookmarkLists[node.id]
                if (!isGroup(node) && bookmarks) {
                  return (
                    <BookmarksEntry
                      key={node.id}
                      item={node}
                      active={node.id === active}
                      badge={badges[node.id]}
                      {...bookmarks}
                      openHref={openHref}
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
