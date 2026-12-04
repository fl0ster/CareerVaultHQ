import { useState } from 'react'
import { ChevronDown, Coffee, LogOut, Monitor, Moon, PanelLeftClose, PanelLeftOpen, Sun } from 'lucide-react'
import { authApi } from '../auth/api.ts'
import Magpie from '../mascot/Magpie.tsx'
import ProfileCard from './ProfileCard.tsx'
import { openSupport, useSupport } from '../support/store.ts'
import {
  DASHBOARD_PAGE,
  NAV_SECTIONS,
  type NavGroup,
  type NavItem,
  type PageId,
  SETTINGS,
  SETTINGS_PAGE_IDS,
  findPage,
  isGroup,
  isSettingsPage,
} from './nav.ts'
import type { Setup } from './useSetup.ts'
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
  /** Opens the settings page on its last-used tab. */
  onOpenSettings: () => void
  badges: Badges
  /** Pages left out of the menu (e.g. Interviews while there are none). */
  hiddenPages?: PageId[]
  /** Unfinished first-run setup: the profile card shows its progress in place of the greeting. */
  setup: Setup | null
  collapsed: boolean
  onToggleCollapsed: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
  theme: Theme
  onThemeChange: (theme: Theme) => void
}

type GroupId = NavGroup['id']

const THEME_OPTIONS = [
  { id: 'light', label: 'Light', icon: Sun },
  { id: 'system', label: 'Match system', icon: Monitor },
  { id: 'dark', label: 'Dark', icon: Moon },
] as const

function PageLink({
  item,
  active,
  badge,
  collapsed,
  marked,
  sub = false,
  onNavigate,
}: {
  item: NavItem
  active: boolean
  badge?: Badges[PageId]
  collapsed: boolean
  /** Carries the bookmark: the tab in the page's colour that runs into the page. */
  marked: boolean
  sub?: boolean
  onNavigate: (id: PageId) => void
}) {
  const Icon = item.icon
  return (
    <a
      href={`#/${item.id}`}
      className={`nav-item${sub ? ' nav-sub-item' : ''}${active ? ' active' : ''}${marked ? ' bookmark' : ''}`}
      aria-current={active ? 'page' : undefined}
      title={collapsed ? item.label : undefined}
      onClick={(e) => {
        e.preventDefault()
        onNavigate(item.id)
      }}
    >
      <Icon className="nav-icon" size={sub ? 17 : 19} strokeWidth={1.8} aria-hidden="true" />
      <span className="nav-label">{item.label}</span>
      {badge && badge.count > 0 && (
        <span
          className={`nav-pill${badge.magpie ? ' finds' : ''}`}
          title={badge.title}
          key={badge.count}
        >
          {badge.count}
          {badge.magpie && <Magpie head size={22} />}
          {badge.magpie && <span className="sr-only"> {badge.title}</span>}
        </span>
      )}
    </a>
  )
}

export default function Sidebar({
  active,
  onNavigate,
  onOpenSettings,
  badges,
  hiddenPages = [],
  setup,
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  theme,
  onThemeChange,
}: Props) {
  // Only menu groups (My profile) open in place; Settings is a single entry with tabs in the page.
  const pageGroup = findPage(active).group?.id ?? null
  const activeGroup = pageGroup === 'settings' ? null : pageGroup
  const onSettings = isSettingsPage(active)
  const SettingsIcon = SETTINGS.icon
  // "Buy me a coffee" joins the menu once the first offer has been accepted.
  const { unlocked: supportUnlocked } = useSupport()

  // My profile opens on click, and by itself when it holds the current page.
  const [open, setOpen] = useState<GroupId[]>(activeGroup ? [activeGroup] : [])
  const [prevGroup, setPrevGroup] = useState(activeGroup)
  if (activeGroup !== prevGroup) {
    setPrevGroup(activeGroup)
    if (activeGroup && !open.includes(activeGroup)) setOpen([...open, activeGroup])
  }

  const toggle = (id: GroupId) => setOpen((o) => (o.includes(id) ? o.filter((g) => g !== id) : [...o, id]))

  return (
    <aside className={`sidebar${collapsed ? ' collapsed' : ''}${mobileOpen ? ' open' : ''}`} aria-label="Main menu">
      <div className="sidebar-head">
        <ProfileCard
          dashboardActive={active === DASHBOARD_PAGE.id}
          collapsed={collapsed}
          setup={setup}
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
                  if (hiddenPages.includes(node.id) && node.id !== active) return null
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
                const expanded = open.includes(node.id)
                const holdsActive = node.id === activeGroup
                const Icon = node.icon
                return (
                  <li key={node.id} className={`nav-group${expanded ? ' expanded' : ''}`}>
                    <button
                      type="button"
                      className={`nav-item nav-parent${holdsActive ? ' active' : ''}${holdsActive && !expanded ? ' bookmark' : ''}`}
                      aria-expanded={expanded}
                      aria-controls={`nav-sub-${node.id}`}
                      title={collapsed ? node.label : undefined}
                      onClick={() => toggle(node.id)}
                    >
                      <Icon className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
                      <span className="nav-label">{node.label}</span>
                      <ChevronDown className="nav-chevron" size={16} strokeWidth={2} aria-hidden="true" />
                    </button>
                    <div className="nav-sub" id={`nav-sub-${node.id}`} inert={!expanded}>
                      <ul className="nav-sub-inner">
                        {node.items.map((item) => (
                          <li key={item.id}>
                            <PageLink
                              item={item}
                              sub
                              active={item.id === active}
                              marked={item.id === active && expanded}
                              badge={badges[item.id]}
                              collapsed={collapsed}
                              onNavigate={onNavigate}
                            />
                          </li>
                        ))}
                      </ul>
                    </div>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}

        <ul className="nav-list nav-bottom">
          <li>
            <a
              href={`#/${SETTINGS_PAGE_IDS[0]}`}
              className={`nav-item${onSettings ? ' active bookmark' : ''}`}
              aria-current={onSettings ? 'page' : undefined}
              title={collapsed ? SETTINGS.label : undefined}
              onClick={(e) => {
                e.preventDefault()
                onOpenSettings()
              }}
            >
              <SettingsIcon className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
              <span className="nav-label">{SETTINGS.label}</span>
            </a>
          </li>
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
          <li>
            <button
              type="button"
              className="nav-item"
              title={collapsed ? 'Sign out' : undefined}
              onClick={() => authApi.logout().finally(() => window.location.reload())}
            >
              <LogOut className="nav-icon" size={19} strokeWidth={1.8} aria-hidden="true" />
              <span className="nav-label">Sign out</span>
            </button>
          </li>
        </ul>
      </nav>

      <div className="sidebar-foot">
        <div className="theme-switch" role="radiogroup" aria-label="Colour theme">
          {THEME_OPTIONS.map((o) => {
            const Icon = o.icon
            return (
              <button
                key={o.id}
                type="button"
                role="radio"
                aria-checked={theme === o.id}
                className={theme === o.id ? 'active' : undefined}
                title={o.label}
                aria-label={o.label}
                onClick={() => onThemeChange(o.id)}
              >
                <Icon size={15} strokeWidth={1.9} />
              </button>
            )
          })}
        </div>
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
