import { Coffee, PanelLeftClose, PanelLeftOpen, ShieldCheck } from 'lucide-react'
import { ADMIN } from '../auth/path.ts'
import { PathLink } from '../auth/PathLink.tsx'
import { useAuth } from '../auth/session.ts'
import Magpie from '../mascot/Magpie.tsx'
import ProfileCard from './ProfileCard.tsx'
import ThemeSwitch from './ThemeSwitch.tsx'
import { openSupport, useSupport } from '../support/store.ts'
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
  collapsed: boolean
  onToggleCollapsed: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
  theme: Theme
  onThemeChange: (theme: Theme) => void
}

function PageLink({
  item,
  active,
  badge,
  collapsed,
  marked,
  onNavigate,
}: {
  item: NavItem
  active: boolean
  badge?: Badges[PageId]
  collapsed: boolean
  /** Carries the bookmark: the tab in the page's colour that runs into the page. */
  marked: boolean
  onNavigate: (id: PageId) => void
}) {
  const Icon = item.icon
  return (
    <a
      href={`#/${item.id}`}
      className={`nav-item${active ? ' active' : ''}${marked ? ' bookmark' : ''}`}
      aria-current={active ? 'page' : undefined}
      title={collapsed ? item.label : undefined}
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

export default function Sidebar({
  active,
  onNavigate,
  onOpenGroup,
  badges,
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  theme,
  onThemeChange,
}: Props) {
  // A group (My Profile, Settings) is one entry that opens its last-used tab; the tabs are in the page.
  const activeGroup = findPage(active).group?.id ?? null
  // Administrators of the managed service get a way into the admin console.
  const admin = useAuth()?.admin ?? false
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
        title={collapsed ? group.label : undefined}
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
    <aside className={`sidebar${collapsed ? ' collapsed' : ''}${mobileOpen ? ' open' : ''}`} aria-label="Main menu">
      <div className="sidebar-head">
        <ProfileCard
          dashboardActive={active === DASHBOARD_PAGE.id}
          collapsed={collapsed}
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
                if (!isGroup(node)) {
                  return (
                    <li key={node.id}>
                      <PageLink
                        item={node}
                        active={node.id === active}
                        marked={node.id === active}
                        badge={badges[node.id]}
                        collapsed={collapsed}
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
          {admin && (
            <li>
              <PathLink to={ADMIN} className="nav-item" title={collapsed ? 'Admin console' : undefined}>
                <ShieldCheck className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
                <span className="nav-label">Admin console</span>
              </PathLink>
            </li>
          )}
          {supportUnlocked && (
            <li>
              <button
                type="button"
                className="nav-item"
                aria-haspopup="dialog"
                title={collapsed ? 'Buy me a coffee' : undefined}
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
        <button
          type="button"
          className="icon-button collapse-toggle"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}
          title={collapsed ? 'Expand menu' : 'Collapse menu'}
        >
          {collapsed ? <PanelLeftOpen size={18} strokeWidth={1.8} /> : <PanelLeftClose size={18} strokeWidth={1.8} />}
        </button>
      </div>
    </aside>
  )
}
