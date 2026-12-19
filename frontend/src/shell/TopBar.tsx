import { Fragment } from 'react'
import { ChevronRight, Menu } from 'lucide-react'
import WorkerMascot from '../mascot/WorkerMascot.tsx'
import { type Crumb, findPage, type PageId, pageHref } from './nav.ts'

type Props = {
  active: PageId
  /** Entries after the page name, e.g. the open item's title; the last one is the current view. */
  crumbs: Crumb[]
  onOpenMenu: () => void
}

export default function TopBar({ active, crumbs, onOpenMenu }: Props) {
  const { group, item } = findPage(active)
  const trail: Crumb[] = [
    ...(group ? [{ label: group.label }] : []),
    { label: item.label, href: pageHref(item.id) },
    ...crumbs,
  ]
  const last = trail.length - 1
  // One entry is ellipsised when the trail doesn't fit, the others always show in full: the open
  // item's title, which can be any length, or else the trail's first entry (the group, if any).
  const givesWay = crumbs.length > 0 ? trail.length - crumbs.length : 0
  return (
    <header className="topbar">
      <button type="button" className="icon-button menu-button" onClick={onOpenMenu} aria-label="Open menu">
        <Menu size={20} />
      </button>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        {trail.map((crumb, i) => {
          const props = {
            className: i === givesWay ? 'crumb gives-way' : 'crumb',
            title: i === givesWay ? crumb.label : undefined,
          }
          return (
            <Fragment key={`${i}:${crumb.label}`}>
              {i > 0 && <ChevronRight size={15} className="crumb-sep" aria-hidden="true" />}
              {i === last ? (
                <span {...props} aria-current="page">
                  {crumb.label}
                </span>
              ) : crumb.href ? (
                <a {...props} href={crumb.href}>
                  {crumb.label}
                </a>
              ) : (
                <span {...props}>{crumb.label}</span>
              )}
            </Fragment>
          )
        })}
      </nav>
      <WorkerMascot />
    </header>
  )
}
