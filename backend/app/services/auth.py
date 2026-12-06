"""Accounts and sign-in sessions.

Self-hosted (``Settings.multitenant`` off) there is a single account. The first visit
creates it (``register``) for the ``default`` tenant, which holds all the data; after that
nobody else can register. In the managed service every sign-up creates an account with a
tenant of its own, up to ``max_tenants`` accounts and, when ``signup_invite_code`` is set,
only with that code.

Passwords are hashed with scrypt from the standard library (no dependency, armv7
included). A session is a random token in an HttpOnly cookie; the database keeps only its
SHA-256, so there is no signing secret to generate, store or configure.

Locked out? From the API container:
``python -m app.services.auth reset-password <username>`` prints a new password and signs
every browser out.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sys
from datetime import timedelta

from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Tenant, User, UserSession, utcnow
from app.tenancy import DEFAULT_TENANT

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
"""16 MiB per hash: well within a Raspberry Pi 2."""

_DUMMY_HASH: str | None = None


class RegistrationClosed(Exception):
    """Self-hosted, and the one account already exists."""


class UsernameTaken(Exception):
    pass


class SignupFull(Exception):
    """Managed: the service already has as many accounts as ``max_tenants`` allows."""


class InvalidInvite(Exception):
    """Managed: sign-up needs the invite code, and this is not it."""


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    except ValueError:
        return False
    return hmac.compare_digest(actual.hex(), digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def has_users(session: Session) -> bool:
    return bool(session.scalar(select(exists().where(User.id.is_not(None)))))


def signup_open(session: Session, max_tenants: int | None) -> bool:
    """Managed: whether there is room for one more account."""
    return max_tenants is None or (session.scalar(select(func.count(User.id))) or 0) < max_tenants


def register(
    session: Session,
    username: str,
    password: str,
    *,
    multitenant: bool,
    max_tenants: int | None = None,
    invite_code: str = "",
    invite: str = "",
) -> User:
    """Create an account (committed). Self-hosted: only the first one, for the ``default``
    tenant. Managed: each with a new tenant, while there are fewer than ``max_tenants``, and
    only with ``invite`` equal to ``invite_code`` when that is set. Two sign-ups racing for the
    last place can both get in."""
    if multitenant:
        if invite_code and not hmac.compare_digest(invite.encode(), invite_code.encode()):
            raise InvalidInvite
        if not signup_open(session, max_tenants):
            raise SignupFull
    elif has_users(session):
        raise RegistrationClosed
    tenant_id = secrets.token_hex(8) if multitenant else DEFAULT_TENANT
    if session.get(Tenant, tenant_id) is None:
        session.add(Tenant(id=tenant_id))
    user = User(username=username, password_hash=hash_password(password), tenant_id=tenant_id)
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:  # the username, or (self-hosted) a concurrent first sign-up
        session.rollback()
        raise (UsernameTaken if multitenant else RegistrationClosed) from exc
    return user


def authenticate(session: Session, username: str, password: str) -> User | None:
    """The account, when the password is right."""
    global _DUMMY_HASH
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        # Hash anyway, so the response time does not tell which usernames exist.
        _DUMMY_HASH = _DUMMY_HASH or hash_password("")
        verify_password(password, _DUMMY_HASH)
        return None
    return user if verify_password(password, user.password_hash) else None


def start_session(session: Session, user: User, days: int) -> str:
    """A new session for ``user`` (committed); returns the token for the cookie. Expired
    sessions are cleared out on the way."""
    now = utcnow()
    session.execute(delete(UserSession).where(UserSession.expires_at < now))
    token = secrets.token_urlsafe(32)
    session.add(UserSession(token_hash=_token_hash(token), user_id=user.id, expires_at=now + timedelta(days=days)))
    session.commit()
    return token


def user_for_token(session: Session, token: str) -> User | None:
    """The account signed in with ``token``, unless the session is unknown or expired."""
    row = session.scalar(select(UserSession).where(UserSession.token_hash == _token_hash(token)))
    if row is None:
        return None
    expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=utcnow().tzinfo)
    return row.user if expires_at > utcnow() else None


def end_session(session: Session, token: str) -> None:
    session.execute(delete(UserSession).where(UserSession.token_hash == _token_hash(token)))
    session.commit()


def reset_password(session: Session, username: str) -> str:
    """Give ``username`` a new random password (returned) and sign out all its sessions.
    ``username`` is matched as sign-in matches it: stripped and lower-cased."""
    username = username.strip().lower()
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        raise LookupError(f"no user named {username!r}")
    password = secrets.token_urlsafe(12)
    user.password_hash = hash_password(password)
    session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    session.commit()
    return password


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "reset-password":
        print("usage: python -m app.services.auth reset-password <username>", file=sys.stderr)
        return 2
    from app.db import init_db, session_factory

    init_db()
    with session_factory()() as session:
        try:
            print(f"New password for {argv[1]}: {reset_password(session, argv[1])}")
        except LookupError as exc:
            print(exc, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
