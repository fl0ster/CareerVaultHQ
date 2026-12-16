import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import './App.css'
import './shell/shell.css'
import ApplicationsPage from './applications/ApplicationsPage.tsx'
import InterviewsPage from './interviews/InterviewsPage.tsx'
import OffersPage from './offers/OffersPage.tsx'
import JobsPage from './jobs/JobsPage.tsx'
import CandidateProfilePage from './candidate-profile/CandidateProfilePage.tsx'
import CvSettingsPage from './cv-settings/CvSettingsPage.tsx'
import WorkHistoryPage from './work-history/WorkHistoryPage.tsx'
import EmploymentPage from './work-history/EmploymentPage.tsx'
import GmailMonitorPage from './gmail/GmailMonitorPage.tsx'
import CostPage from './cost/CostPage.tsx'
import DashboardPage from './dashboard/DashboardPage.tsx'
import ImportExportPage from './import-export/ImportExportPage.tsx'
import ErrorState from './mascot/ErrorState.tsx'
import ErrorBoundary from './shell/ErrorBoundary.tsx'
import SettingsHeader from './shell/SettingsHeader.tsx'
import Sidebar from './shell/Sidebar.tsx'
import TopBar from './shell/TopBar.tsx'
import SupportDialog from './support/SupportDialog.tsx'
import UpdateDialog from './updates/UpdateDialog.tsx'
import {
  type Crumb,
  type NavGroup,
  type PageId,
  PROFILE,
  type Route,
  SETTINGS,
  findPage,
  groupPageIds,
  pageHref,
  routeFromHash,
} from './shell/nav.ts'
import { useNavCounts } from './shell/useNavCounts.ts'
import { qk, queryClient } from './shell/queryClient.ts'
import { useStoredState } from './shell/useStoredState.ts'
import { canViewTransition, useTheme } from './shell/useTheme.ts'

function App() {
  const [route, setRoute] = useState<Route>(() => routeFromHash(window.location.hash))
  const routeRef = useRef(route)
  useEffect(() => {
    routeRef.current = route
  }, [route])
  const page = route.page
  const [menuOpen, setMenuOpen] = useState(false)
  const [theme, setTheme] = useTheme()
  // The My Profile and Settings entries in the menu reopen whichever of their tabs was used last.
  const group = findPage(page).group
  const profileIds = groupPageIds(PROFILE)
  const settingsIds = groupPageIds(SETTINGS)
  const [profileTab, setProfileTab] = useStoredState('cv-profile-tab', profileIds, profileIds[0])
  const [settingsTab, setSettingsTab] = useStoredState('cv-settings-tab', settingsIds, settingsIds[0])
  if (group === PROFILE && page !== profileTab) setProfileTab(page)
  if (group === SETTINGS && page !== settingsTab) setSettingsTab(page)
  const openGroup = (id: NavGroup['id']) => navigate(id === 'profile' ? profileTab : settingsTab)
  // Breadcrumb entries each page adds after its own name (the open detail's title).
  const [crumbs, setCrumbs] = useState<Partial<Record<PageId, Crumb[]>>>({})
  const onApplicationCrumbs = useCallback((c: Crumb[]) => setCrumbs((all) => ({ ...all, applications: c })), [])
  const onInterviewCrumbs = useCallback((c: Crumb[]) => setCrumbs((all) => ({ ...all, interviews: c })), [])
  const onOfferCrumbs = useCallback((c: Crumb[]) => setCrumbs((all) => ({ ...all, offers: c })), [])
  const onJobCrumbs = useCallback((c: Crumb[]) => setCrumbs((all) => ({ ...all, jobs: c })), [])
  const onCareerCrumbs = useCallback((c: Crumb[]) => setCrumbs((all) => ({ ...all, 'work-history': c })), [])
  const onEmploymentCrumbs = useCallback((c: Crumb[]) => setCrumbs((all) => ({ ...all, employment: c })), [])
  const detailHeading = route.detail !== null ? crumbs[page]?.at(-1)?.heading : undefined
  // Menu badges. Only the page on screen is mounted, so the shell keeps these fresh itself.
  const counts = useNavCounts(page)
  const jobsInbox = counts?.jobs_inbox ?? 0
  // Pages put back their own scroll position when leaving a detail view.
  useEffect(() => {
    window.history.scrollRestoration = 'manual'
  }, [])

  // The page lives in the URL hash so reloads and the back button keep your place.
  useEffect(() => {
    const onHash = () => {
      const next = routeFromHash(window.location.hash)
      const update = () => {
        setRoute(next)
        setMenuOpen(false)
      }
      // Into or out of a detail on the same page: slide between the two (shell.css, `detail-nav`).
      const from = routeRef.current
      const opening = next.detail !== null && from.detail === null
      const closing = next.detail === null && from.detail !== null
      if (next.page !== from.page || !(opening || closing) || !canViewTransition()) return update()
      const root = document.documentElement
      root.classList.add('detail-nav')
      root.classList.toggle('detail-back', closing)
      const nav = document.startViewTransition(() => flushSync(update))
      void nav.finished.finally(() => root.classList.remove('detail-nav', 'detail-back'))
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    if (!menuOpen) return
    const esc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false)
    }
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [menuOpen])

  const navigate = (id: PageId) => {
    setMenuOpen(false)
    if (id === page && route.detail === null) return
    const toList = id === page
    window.location.hash = pageHref(id)
    // Returning from a detail to its list: the page restores its own scroll position.
    if (!toList) window.scrollTo({ top: 0 })
  }

  const openIn = useCallback(
    (list: PageId) => (id: number) => {
      window.location.hash = pageHref(list, id)
    },
    [],
  )
  const openJob = useCallback((id: number) => {
    window.location.hash = pageHref('jobs', id)
  }, [])
  const openCareerEntry = useCallback((id: number) => {
    window.location.hash = pageHref('work-history', id)
  }, [])
  const backTo = (id: PageId) => () => {
    window.location.hash = pageHref(id)
  }
  const detailOf = (id: PageId) => (route.page === id ? route.detail : null)

  // A change in the counts (possibly made by a background task, e.g. the Gmail monitor) means
  // applications changed somewhere else: refetch them. The counts arriving at first is no change.
  const countsVersion = counts ? `${counts.applications}/${counts.shortlisted}/${counts.interviews}/${counts.offers}` : ''
  const seenCounts = useRef(countsVersion)
  useEffect(() => {
    const prev = seenCounts.current
    seenCounts.current = countsVersion
    if (prev === '' || prev === countsVersion) return
    // Joins a refetch already running (a change made here refetches the lists too).
    void queryClient.invalidateQueries({ queryKey: qk.applications.all }, { cancelRefetch: false })
  }, [countsVersion])

  /** Only the page on screen is created; entering a page mounts it, and it shows the data it
   * loaded last time from the query cache (shell/queryClient.ts) while refetching it. */
  const renderPage = (id: PageId): ReactNode => {
    switch (id) {
      case 'dashboard':
        return <DashboardPage />
      case 'interviews':
        return (
          <InterviewsPage
            detailId={detailOf('interviews')}
            onOpen={openIn('interviews')}
            onBack={backTo('interviews')}
            onCrumbsChange={onInterviewCrumbs}
          />
        )
      case 'offers':
        return (
          <OffersPage
            detailId={detailOf('offers')}
            onOpen={openIn('offers')}
            onBack={backTo('offers')}
            onCrumbsChange={onOfferCrumbs}
          />
        )
      case 'applications':
        return (
          <ApplicationsPage
            detailId={detailOf('applications')}
            onOpen={openIn('applications')}
            onBack={backTo('applications')}
            onCrumbsChange={onApplicationCrumbs}
          />
        )
      case 'jobs':
        return (
          <JobsPage
            detailId={detailOf('jobs')}
            inboxCount={counts?.jobs_inbox ?? null}
            onOpen={openJob}
            onBack={backTo('jobs')}
            onCrumbsChange={onJobCrumbs}
          />
        )
      case 'candidate-profile':
        return <CandidateProfilePage section="details" />
      case 'profile-languages':
        return <CandidateProfilePage section="languages" />
      case 'cv-settings':
        return <CvSettingsPage />
      case 'work-history':
        return (
          <WorkHistoryPage
            detailId={detailOf('work-history')}
            onOpen={openCareerEntry}
            onBack={backTo('work-history')}
            onCrumbsChange={onCareerCrumbs}
          />
        )
      case 'employment':
        return (
          <EmploymentPage
            detailId={detailOf('employment')}
            onOpen={openIn('employment')}
            onBack={backTo('employment')}
            onCrumbsChange={onEmploymentCrumbs}
          />
        )
      case 'gmail':
        return <GmailMonitorPage onOpenDetails={() => navigate('candidate-profile')} />
      case 'cost':
        return <CostPage />
      case 'import-export':
        return <ImportExportPage />
    }
  }
  const item = findPage(page).item
  // A page that crashes while rendering shows the error bird in its place; the menu still works.
  const pageContent = (
    <ErrorBoundary
      resetKey={route.detail}
      fallback={(error, reset) => (
        <ErrorState
          errors={`Something broke while showing this page: ${error instanceof Error ? error.message : String(error)}`}
          onRetry={reset}
        />
      )}
    >
      {renderPage(page)}
    </ErrorBoundary>
  )

  return (
    <div className="shell">
      <Sidebar
        active={page}
        onNavigate={navigate}
        onOpenGroup={openGroup}
        badges={{
          jobs: { count: jobsInbox, title: `${jobsInbox} relevant jobs to review`, magpie: true },
          applications: { count: counts?.shortlisted ?? 0, title: 'Shortlisted, not applied yet' },
          interviews: { count: counts?.interviews ?? 0, title: 'Applications in the interview stage' },
          offers: { count: counts?.offers ?? 0, title: 'Applications with an offer' },
          employment: {
            count: counts?.journal_overdue ?? 0,
            title:
              counts?.journal_overdue === 1
                ? 'Journal update due: 1 position without a note for a week'
                : `Journal update due: ${counts?.journal_overdue ?? 0} positions without a note for a week`,
            magpie: true,
          },
        }}
        mobileOpen={menuOpen}
        onCloseMobile={() => setMenuOpen(false)}
        theme={theme}
        onThemeChange={setTheme}
      />
      <div className={`scrim${menuOpen ? ' open' : ''}`} onClick={() => setMenuOpen(false)} aria-hidden="true" />

      <div className="main">
        <TopBar
          active={page}
          crumbs={route.detail !== null ? (crumbs[page] ?? []) : []}
          onOpenMenu={() => setMenuOpen(true)}
        />

        <main className="content">
          {/* Only the current page is mounted. The key remounts it on every page change, so
              each entry refetches its data (shown from the query cache meanwhile); list <-> detail
              stays within one mount. State that has to outlive a page (running jobs) lives in
              module-level stores (shell/store.ts) or the query cache (shell/queryClient.ts). */}
          {/* My Profile and Settings keep their heading and tabs mounted across their pages, so the tab underline slides. */}
          {group && <SettingsHeader key={group.id} group={group} active={page} onNavigate={navigate} />}
          {group ? (
            <section key={page} className="settings-panel" aria-label={item.title ?? item.label}>
              {item.description && <p className="settings-intro">{item.description}</p>}
              {pageContent}
            </section>
          ) : (
            <section key={page} aria-labelledby={`page-${page}`}>
              <div className="view">
                {/* An open detail (application, job) has its own title, so the page heading steps aside,
                    unless the detail names a heading to show in its place (a career entry's role). */}
                <header className={route.detail !== null && !detailHeading ? 'sr-only' : 'page-header'}>
                  <h1 id={`page-${page}`} className={detailHeading ? 'page-title-detail' : undefined} title={detailHeading}>
                    {detailHeading ?? item.title ?? item.label}
                  </h1>
                  {item.description && <p>{item.description}</p>}
                </header>
                {pageContent}
              </div>
            </section>
          )}
        </main>
      </div>
      <SupportDialog />
      <UpdateDialog />
    </div>
  )
}

export default App
