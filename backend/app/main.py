import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.config import get_settings
from app.db import init_db
from app.llm_calls import load_model_overrides
from app.observability import init_sentry
from app.services.openrouter import OpenRouterError
from app.spa import mount_spa


@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().run_migrations_on_start:  # on Lambda, the admin function migrates
        init_db()
    # Fail at startup, not on the first LLM call, when the model override file is invalid.
    load_model_overrides(get_settings().openrouter_models_file)
    yield
    # Shutdown: release resources.


async def _openrouter_error(request: Request, exc: Exception) -> JSONResponse:
    """An OpenRouter failure a route did not handle: 503 without a key, 429 once the AI
    allowance is used up, 502 otherwise (``OpenRouterError.http_status``)."""
    status_code = exc.http_status if isinstance(exc, OpenRouterError) else 502
    return JSONResponse({"detail": str(exc)}, status_code=status_code)


def _require_origin_header(app: FastAPI, secret: str, health_path: str) -> None:
    """Refuse requests that didn't come through CloudFront, which adds ``x-origin-verify``
    (the Lambda's own URL is public). The health checks stay open."""

    @app.middleware("http")
    async def origin_verify(request: Request, call_next):
        if not request.url.path.startswith(health_path) and not hmac.compare_digest(
            request.headers.get("x-origin-verify", ""), secret
        ):
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.multitenant and not logging.getLogger().handlers:
        # The app's own log lines, with their level like the worker's (``ERROR:app...``), so
        # the managed service's log alarms see them; uvicorn only configures its own loggers.
        logging.basicConfig(level=logging.INFO)
    init_sentry("api", settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
        docs_url=f"{settings.api_prefix}/docs",
        redoc_url=f"{settings.api_prefix}/redoc",
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    if settings.origin_verify:
        _require_origin_header(app, settings.origin_verify, f"{settings.api_prefix}/health")

    app.add_exception_handler(OpenRouterError, _openrouter_error)
    app.include_router(api_router, prefix=settings.api_prefix)
    if settings.lambda_role in ("worker", "admin"):
        from app.api.routes import lambda_events

        app.include_router(lambda_events.router)

    # Must be registered last so API routes take precedence.
    mount_spa(app, settings.frontend_dist, settings.api_prefix)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
