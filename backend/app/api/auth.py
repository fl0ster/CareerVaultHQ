"""Sign-in (``app.services.auth``): the ``/api/auth`` routes, and ``require_user``, which every
other API route but the health check runs behind.

The session cookie is HttpOnly and SameSite=Strict: a page on another site (or a DNS
rebinding trick) can neither read it nor make the browser send it with its requests.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import Settings, get_settings
from app.db import get_session, session_factory
from app.models import User
from app.services import auth
from app.tenancy import current_tenant

COOKIE = "careervault_session"

router = APIRouter()


async def require_user(request: Request) -> User:
    """Router dependency: the signed-in user, whose tenant the request then runs as; 401
    otherwise. Async on purpose: a sync dependency runs in a worker thread on a copy of the
    context, so the tenant it set would never reach the endpoint."""
    token = request.cookies.get(COOKIE)
    user = await run_in_threadpool(_user_for_token, token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "sign in first")
    current_tenant.set(user.tenant_id)
    return user


def _user_for_token(token: str) -> User | None:
    with session_factory()() as session:
        return auth.user_for_token(session, token)


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("username")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return value.strip().lower()


class NewAccount(Credentials):
    password: str = Field(min_length=8, max_length=256)
    invite_code: str | None = Field(default=None, max_length=64)
    """Required while the managed service is invite only (``AuthState.invite_only``)."""


class EarlyAccess(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class AuthState(BaseModel):
    username: str | None
    """The signed-in user, or ``None``."""
    setup: bool
    """Self-hosted and no account yet: the first visitor creates it."""
    signup: bool
    """Anyone can create an account (the managed service)."""
    onboarded: bool = False
    """The signed-in user finished the first-run setup wizard; ``False`` when signed out."""
    invite_only: bool = False
    """Signing up needs an invite code; without one, people can ask for early access."""
    admin: bool = False
    """The signed-in user may open the admin console (managed service only)."""


def _invite_only(settings: Settings) -> bool:
    return settings.multitenant and settings.invite_only


def _signed_in(user: User, settings: Settings) -> AuthState:
    return AuthState(
        username=user.username,
        setup=False,
        signup=settings.multitenant,
        onboarded=user.onboarded_at is not None,
        invite_only=_invite_only(settings),
        admin=settings.multitenant and user.is_admin,
    )


@router.get("/state", response_model=AuthState)
def state(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthState:
    token = request.cookies.get(COOKIE)
    user = auth.user_for_token(session, token) if token else None
    if user is not None:
        return _signed_in(user, settings)
    return AuthState(
        username=None,
        setup=not settings.multitenant and not auth.has_users(session),
        signup=settings.multitenant,
        invite_only=_invite_only(settings),
    )


@router.post("/register", response_model=AuthState, status_code=status.HTTP_201_CREATED)
def register(
    payload: NewAccount,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthState:
    """Create an account and sign it in: self-hosted only the first one, managed anyone (with an
    unused invite code while the service is invite only, else ``403``)."""
    try:
        user = auth.register(
            session,
            payload.username,
            payload.password,
            multitenant=settings.multitenant,
            invite_only=settings.invite_only,
            invite_code=payload.invite_code,
        )
    except auth.RegistrationClosed as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "this install already has its account: sign in") from exc
    except auth.InvalidInvite as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "that invite code is not valid or has already been used") from exc
    except auth.UsernameTaken as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "that username is taken") from exc
    _sign_in(session, user, request, response, settings)
    return _signed_in(user, settings)


@router.post("/early-access", status_code=status.HTTP_202_ACCEPTED)
def early_access(
    payload: EarlyAccess,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    """Leave an e-mail address for an invite (managed service only, else ``404``). The answer is
    the same whether the address was new or already on the list."""
    if not settings.multitenant:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    try:
        auth.request_early_access(session, payload.email)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return {"ok": True}


@router.post("/login", response_model=AuthState)
def login(
    payload: Credentials,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthState:
    user = auth.authenticate(session, payload.username, payload.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong username or password")
    _sign_in(session, user, request, response, settings)
    return _signed_in(user, settings)


@router.post("/onboarded", response_model=AuthState)
def onboarded(
    user: Annotated[User, Depends(require_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthState:
    """The user finished the first-run setup wizard: from now on the app opens on the dashboard."""
    return _signed_in(auth.mark_onboarded(session, user.id), settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, session: Annotated[Session, Depends(get_session)]) -> Response:
    if token := request.cookies.get(COOKIE):
        auth.end_session(session, token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE, path="/")
    return response


def _sign_in(session: Session, user: User, request: Request, response: Response, settings: Settings) -> None:
    token = auth.start_session(session, user, settings.session_days)
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_days * 24 * 3600,
        path="/",
        httponly=True,
        samesite="strict",
        # The Pi is reached over plain http on the LAN; behind HTTPS (the managed service) the
        # cookie is never sent unencrypted.
        secure=request.url.scheme == "https" or settings.multitenant,
    )
