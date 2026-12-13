"""Accounts and sign-in sessions.

Self-hosted (``Settings.multitenant`` off) there is a single account. The first visit
creates it (``register``) for the ``default`` tenant, which holds all the data; after that
nobody else can register. In the managed service every sign-up creates an account with a
tenant of its own; while the service is invite only (``Settings.invite_only``) a sign-up needs
an unused invite code (``InviteCode``), which sets the account's LLM token allowance. Without
one, people can leave their e-mail for early access (``request_early_access``).

Passwords are hashed with scrypt from the standard library (no dependency, armv7
included). A session is a random token in an HttpOnly cookie; the database keeps only its
SHA-256, so there is no signing secret to generate, store or configure.

Locked out? From the API container:
``python -m app.services.auth reset-password <username>`` prints a new password and signs
every browser out. ``python -m app.services.auth create-admin <username>`` makes an account an
administrator of the managed service (creating it, with a printed password, if it is new).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sys
from datetime import timedelta

from sqlalchemy import delete, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import EarlyAccessRequest, InviteCode, Tenant, User, UserSession, utcnow
from app.tenancy import DEFAULT_TENANT

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
"""16 MiB per hash: well within a Raspberry Pi 2."""

_DUMMY_HASH: str | None = None


class RegistrationClosed(Exception):
    """Self-hosted, and the one account already exists."""


class UsernameTaken(Exception):
    pass


class InvalidInvite(Exception):
    """The managed service is invite only, and the code is missing, unknown or already used."""


def normalise_invite_code(code: str) -> str:
    """As stored: upper case, without the spaces people paste around it."""
    return re.sub(r"\s+", "", code).upper()


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def request_early_access(session: Session, email: str) -> None:
    """Keep ``email`` for the administrator (committed). Asking twice changes nothing."""
    email = email.strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise ValueError("enter a valid e-mail address")
    if session.scalar(select(EarlyAccessRequest.id).where(EarlyAccessRequest.email == email)) is not None:
        return
    session.add(EarlyAccessRequest(email=email))
    try:
        session.commit()
    except IntegrityError:  # the same address, at the same moment
        session.rollback()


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


def register(
    session: Session,
    username: str,
    password: str,
    *,
    multitenant: bool,
    invite_only: bool = False,
    invite_code: str | None = None,
) -> User:
    """Create an account (committed). Self-hosted: only the first one, for the ``default``
    tenant. Managed: any number, each with a new tenant; with ``invite_only``, each uses up an
    invite code, whose token allowance the account starts with."""
    if not multitenant and has_users(session):
        raise RegistrationClosed
    invite: InviteCode | None = None
    if multitenant and invite_only:
        code = normalise_invite_code(invite_code or "")
        invite = session.scalar(select(InviteCode).where(InviteCode.code == code, InviteCode.used_at.is_(None)))
        if not code or invite is None:
            raise InvalidInvite
    tenant_id = secrets.token_hex(8) if multitenant else DEFAULT_TENANT
    if session.get(Tenant, tenant_id) is None:
        session.add(Tenant(id=tenant_id))
    user = User(
        username=username,
        password_hash=hash_password(password),
        tenant_id=tenant_id,
        llm_tokens_granted=invite.token_allowance if invite else 0,
    )
    session.add(user)
    try:
        session.flush()
        if invite is not None:
            # Claimed only if still unused: two sign-ups racing for one code get one account.
            claimed = session.execute(
                update(InviteCode)
                .where(InviteCode.id == invite.id, InviteCode.used_at.is_(None))
                .values(used_at=utcnow(), used_by_user_id=user.id, used_by_username=username)
                .execution_options(synchronize_session=False)
            ).rowcount
            if claimed != 1:
                session.rollback()
                raise InvalidInvite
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


def mark_onboarded(session: Session, user_id: int) -> User:
    """Record that the user finished the first-run setup wizard (committed). The first time
    counts: finishing again keeps the original timestamp."""
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(f"no user with id {user_id}")
    if user.onboarded_at is None:
        user.onboarded_at = utcnow()
        session.commit()
    return user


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


def create_admin(session: Session, username: str) -> str | None:
    """Make ``username`` an administrator of the managed service (committed). An account that
    does not exist yet is created, with a tenant of its own and a random password, which is
    returned (``None`` for an existing account, whose password stays)."""
    username = username.strip().lower()
    if not username:
        raise ValueError("the username is empty")
    user = session.scalar(select(User).where(User.username == username))
    if user is not None:
        user.is_admin = True
        session.commit()
        return None
    password = secrets.token_urlsafe(12)
    tenant_id = secrets.token_hex(8)
    session.add(Tenant(id=tenant_id))
    session.add(User(username=username, password_hash=hash_password(password), tenant_id=tenant_id, is_admin=True))
    session.commit()
    return password


USAGE = "usage: python -m app.services.auth {reset-password,create-admin} <username>"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("reset-password", "create-admin"):
        print(USAGE, file=sys.stderr)
        return 2
    from app.db import init_db, session_factory

    init_db()
    command, username = argv
    with session_factory()() as session:
        if command == "create-admin":
            password = create_admin(session, username)
            print(f"{username.strip().lower()} is an administrator", end="")
            print(f"; sign in with the password {password}" if password else "")
            return 0
        try:
            print(f"New password for {username}: {reset_password(session, username)}")
        except LookupError as exc:
            print(exc, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
