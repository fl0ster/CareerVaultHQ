from fastapi import APIRouter

from app.api.routes import (
    applications,
    candidate_details,
    candidate_profile,
    cleanup,
    companies,
    cv,
    cv_import,
    cv_settings,
    dashboard,
    gmail_monitor,
    health,
    jobs,
    latex,
    nav,
    openrouter,
    queue_status,
    scrape,
    sources,
    support,
    work_history,
    work_journal,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(latex.router, prefix="/latex", tags=["latex"])
api_router.include_router(scrape.router, prefix="/scrape", tags=["scrape"])
api_router.include_router(sources.router, prefix="/sources", tags=["sources"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(companies.router, prefix="/companies", tags=["companies"])
api_router.include_router(work_history.router, prefix="/work-history", tags=["work-history"])
api_router.include_router(work_journal.router, prefix="/work-history", tags=["work-journal"])
api_router.include_router(candidate_profile.router, prefix="/candidate-profile", tags=["candidate-profile"])
api_router.include_router(candidate_details.router, prefix="/candidate-details", tags=["candidate-details"])
api_router.include_router(cv.router, prefix="/cv", tags=["cv"])
api_router.include_router(cv_settings.router, prefix="/cv-settings", tags=["cv-settings"])
api_router.include_router(cv_import.router, prefix="/cv-import", tags=["cv-import"])
api_router.include_router(openrouter.router, prefix="/openrouter", tags=["openrouter"])
api_router.include_router(queue_status.router, prefix="/queue", tags=["queue"])
api_router.include_router(cleanup.router, prefix="/cleanup", tags=["cleanup"])
api_router.include_router(applications.router, prefix="/applications", tags=["applications"])
api_router.include_router(gmail_monitor.router, prefix="/gmail-monitor", tags=["gmail-monitor"])
api_router.include_router(nav.router, prefix="/nav", tags=["nav"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(support.router, prefix="/support", tags=["support"])
