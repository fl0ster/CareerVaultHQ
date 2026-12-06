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

    app.add_exception_handler(OpenRouterError, _openrouter_error)
    app.include_router(api_router, prefix=settings.api_prefix)

    # Must be registered last so API routes take precedence.
    mount_spa(app, settings.frontend_dist, settings.api_prefix)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
