from fastapi import APIRouter, Depends

from app.api.auth import require_user
from app.api.auth import router as auth_router
from app.api.routes import (
    account,
    admin,
    applications,
    candidate_details,
    candidate_profile,
    companies,
    cv,
    cv_import,
    cv_settings,
    dashboard,
    feed,
    gmail_monitor,
    health,
    job_categories,
    jobs,
    latex,
    nav,
    openrouter,
    queue_status,
    support,
    version,
    work_history,
    work_journal,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])

# Everything else needs a signed-in user, and runs as their tenant.
tenant_router = APIRouter(dependencies=[Depends(require_user)])
tenant_router.include_router(latex.router, prefix="/latex", tags=["latex"])
tenant_router.include_router(feed.router, prefix="/feed", tags=["feed"])
tenant_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
tenant_router.include_router(job_categories.router, prefix="/job-categories", tags=["job-categories"])
tenant_router.include_router(companies.router, prefix="/companies", tags=["companies"])
tenant_router.include_router(work_history.router, prefix="/work-history", tags=["work-history"])
tenant_router.include_router(work_journal.router, prefix="/work-history", tags=["work-journal"])
tenant_router.include_router(candidate_profile.router, prefix="/candidate-profile", tags=["candidate-profile"])
tenant_router.include_router(candidate_details.router, prefix="/candidate-details", tags=["candidate-details"])
tenant_router.include_router(cv.router, prefix="/cv", tags=["cv"])
tenant_router.include_router(cv_settings.router, prefix="/cv-settings", tags=["cv-settings"])
tenant_router.include_router(cv_import.router, prefix="/cv-import", tags=["cv-import"])
tenant_router.include_router(openrouter.router, prefix="/openrouter", tags=["openrouter"])
tenant_router.include_router(queue_status.router, prefix="/queue", tags=["queue"])
tenant_router.include_router(applications.router, prefix="/applications", tags=["applications"])
tenant_router.include_router(gmail_monitor.router, prefix="/gmail-monitor", tags=["gmail-monitor"])
tenant_router.include_router(nav.router, prefix="/nav", tags=["nav"])
tenant_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
tenant_router.include_router(support.router, prefix="/support", tags=["support"])
tenant_router.include_router(version.router, prefix="/version", tags=["version"])
tenant_router.include_router(account.router, prefix="/account", tags=["account"])
api_router.include_router(tenant_router)
# The managed service's admin console: administrators only (it checks the sign-in itself).
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
