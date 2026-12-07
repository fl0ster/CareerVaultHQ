"""The config page's admin accounts. They are the scraper's own and have nothing to do with
the app's accounts.

* An account is created, or its password reset, only from outside the web: the CLI
  ``python -m careervault_scraper admin reset-password <username>``, or on AWS the tick
  Lambda's ``{"action": "admin-reset-password", "username": ...}`` event. Either one prints a
  new random password once. A password is never sent in.
* ``POST /admin/login`` sets an HttpOnly, SameSite=Strict session cookie for 12 hours (Secure
  over HTTPS). The database keeps only the SHA-256 of its token.
* 10 failed sign-ins for a username within 10 minutes lock it for 10 minutes.
* Requests signed in by the cookie that change something must carry the page's own
  ``Origin``.

``require_admin`` (``careervault_scraper.api``) accepts, in this order: a session; the
bearer ``SCRAPER_ADMIN_TOKEN`` (scripts); and, while no account exists and off Lambda, the
older token rule (``SCRAPER_ADMIN_TOKEN``, else ``SCRAPER_TOKEN``, open when both are empty).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from careervault_scraper.config import Settings, get_settings
from careervault_scraper.store import Admin, AdminSession, LoginFailure, aware, utcnow

COOKIE = "scraper_admin"
SESSION_LIFETIME = timedelta(hours=12)
MAX_FAILURES = 10
FAILURE_WINDOW = timedelta(minutes=10)
"""Failures are counted per window; reaching the maximum locks the username this long."""
USERNAME = re.compile(r"[A-Za-z0-9_.@-]{1,64}")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    except ValueError:
        return False
    return hmac.compare_digest(candidate.hex(), digest)


@lru_cache
def _decoy_hash() -> str:
    """Checked for unknown usernames, so they take as long as known ones."""
    return hash_password(secrets.token_urlsafe(16))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def reset_password(session: Session, username: str) -> str:
    """Create ``username`` or give it a new password, end its sessions, and return the
    password (shown once)."""
    if not USERNAME.fullmatch(username or ""):
        raise ValueError("a username is 1-64 letters, digits or _ . @ -")
    password = secrets.token_urlsafe(18)
    admin = session.scalar(select(Admin).where(Admin.username == username))
    if admin is None:
        admin = Admin(username=username, password_hash=hash_password(password))
        session.add(admin)
        session.flush()
    else:
        admin.password_hash = hash_password(password)
        session.execute(delete(AdminSession).where(AdminSession.admin_id == admin.id))
    session.execute(delete(LoginFailure).where(LoginFailure.username == username))
    session.commit()
    return password


def has_accounts(session: Session) -> bool:
    return bool(session.scalar(select(exists().where(Admin.id.is_not(None)))))


def signed_in(session: Session, request: Request) -> Admin | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    row = session.get(AdminSession, _token_hash(token))
    if row is None or aware(row.expires_at) <= utcnow():
        return None
    return session.get(Admin, row.admin_id)


def _is_https(request: Request) -> bool:
    return (request.headers.get("x-forwarded-proto") or request.url.scheme) == "https"


def same_origin(request: Request) -> bool:
    """Whether the request's ``Origin`` is this service (as the browser reached it)."""
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if not origin or not host:
        return False
    scheme = "https" if _is_https(request) else "http"
    return hmac.compare_digest(origin.rstrip("/"), f"{scheme}://{host}")


def check_origin(request: Request) -> None:
    if request.method not in SAFE_METHODS and not same_origin(request):
        raise HTTPException(403, "cross-site request refused")


def _failure(session: Session, username: str, now: datetime) -> LoginFailure | None:
    row = session.get(LoginFailure, username)
    if row is not None and aware(row.window_ends_at) <= now and not (row.locked_until and aware(row.locked_until) > now):
        session.delete(row)
        return None
    return row


def _count_failure(session: Session, username: str, row: LoginFailure | None, now: datetime) -> None:
    if row is None:
        row = LoginFailure(username=username, count=0, window_ends_at=now + FAILURE_WINDOW)
        session.add(row)
    row.count += 1
    if row.count >= MAX_FAILURES:
        row.locked_until = now + FAILURE_WINDOW
        row.window_ends_at = row.locked_until


# --- routes -------------------------------------------------------------------------------


def _session() -> Session:
    from careervault_scraper.db import session_factory

    with session_factory()() as session:
        yield session


SessionDep = Annotated[Session, Depends(_session)]
router = APIRouter(include_in_schema=False)


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class Me(BaseModel):
    signed_in: bool
    username: str | None
    mode: str
    """How to sign in: ``account`` (username and password) or ``token`` (no account yet)."""


@router.post("/admin/login", status_code=204)
def login(body: LoginIn, request: Request, response: Response, session: SessionDep) -> None:
    if not same_origin(request):
        raise HTTPException(403, "cross-site request refused")
    now = utcnow()
    username = body.username.strip()[:64]
    failure = _failure(session, username, now)
    if failure is not None and failure.locked_until and aware(failure.locked_until) > now:
        retry = int((aware(failure.locked_until) - now).total_seconds()) + 1
        session.commit()
        raise HTTPException(429, "too many failed sign-ins: try again later", headers={"Retry-After": str(retry)})
    admin = session.scalar(select(Admin).where(Admin.username == username))
    if not verify_password(body.password, admin.password_hash if admin else _decoy_hash()) or admin is None:
        _count_failure(session, username, failure, now)
        session.commit()
        raise HTTPException(401, "wrong username or password")
    if failure is not None:
        session.delete(failure)
    token = secrets.token_urlsafe(32)
    session.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
    session.add(AdminSession(token_hash=_token_hash(token), admin_id=admin.id, expires_at=now + SESSION_LIFETIME))
    session.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=_is_https(request),
        samesite="strict",
        path="/",
    )


@router.post("/admin/logout", status_code=204)
def logout(request: Request, response: Response, session: SessionDep) -> None:
    check_origin(request)
    if token := request.cookies.get(COOKIE):
        session.execute(delete(AdminSession).where(AdminSession.token_hash == _token_hash(token)))
        session.commit()
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict", secure=_is_https(request))


@router.get("/admin/me", response_model=Me)
def me(request: Request, session: SessionDep, settings: Annotated[Settings, Depends(get_settings)]) -> Me:
    admin = signed_in(session, request)
    mode = "account" if settings.lambda_role or has_accounts(session) else "token"
    return Me(signed_in=admin is not None, username=admin.username if admin else None, mode=mode)
