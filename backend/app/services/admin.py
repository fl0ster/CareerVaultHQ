"""The managed service's admin console (``app.api.routes.admin``): early-access requests, invite
codes, and the accounts with their LLM token allowances.

Accounts, invite codes and early-access requests are not tenant-scoped, so one session sees them
all. What each account has used is tenant data (``openrouter_usage``), protected on Postgres
by row-level security, so it is read one tenant at a time, each in a session of its own
(``app.tenancy``: the tenant is set when a transaction begins).

Tokens never renew: an account starts with its invite code's allowance and only grows when an
administrator grants more (``grant_tokens``); ``app.services.llm_access`` stops its LLM
features once it has used them all.
"""

from __future__ import annotations

import secrets
import shutil
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Base, session_factory
from app.models import EarlyAccessRequest, GeneratedCV, InviteCode, Tenant, User, UserSession
from app.services import llm_access
from app.tenancy import tenant_context

# No 0/O, 1/I/L: codes are read out and typed by hand.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MAX_CODES_AT_ONCE = 50


class CannotDeleteSelf(Exception):
    """An administrator cannot delete their own account from the console."""


class InviteAlreadyUsed(Exception):
    """A used invite code stays, as the record of who signed up with it."""


@dataclass(frozen=True, slots=True)
class AccountUsage:
    tokens_used: int
    cost_usd: float


@dataclass(frozen=True, slots=True)
class Account:
    user: User
    usage: AccountUsage
    last_seen_at: datetime | None
    """When the account last signed in."""


def new_code() -> str:
    """``XXXX-XXXX-XXXX``: 60 random bits, unambiguous characters."""
    chars = "".join(secrets.choice(CODE_ALPHABET) for _ in range(12))
    return f"{chars[:4]}-{chars[4:8]}-{chars[8:]}"


# --------------------------------------------------------------------------- invite codes


def list_invites(session: Session) -> list[InviteCode]:
    """Unused codes first, newest first within each."""
    return list(session.scalars(select(InviteCode).order_by(InviteCode.used_at.is_not(None), InviteCode.id.desc())).all())


def create_invites(
    session: Session,
    *,
    token_allowance: int,
    count: int = 1,
    note: str | None = None,
    created_by: str | None = None,
    early_access_id: int | None = None,
) -> list[InviteCode]:
    """``count`` new single-use codes, each starting its account with ``token_allowance``
    tokens (committed). With ``early_access_id``, the request is marked as invited with the
    (first) code, and its e-mail is the note unless one is given."""
    if token_allowance < 0:
        raise ValueError("the token allowance cannot be negative")
    if not 1 <= count <= MAX_CODES_AT_ONCE:
        raise ValueError(f"generate between 1 and {MAX_CODES_AT_ONCE} codes at once")
    request = session.get(EarlyAccessRequest, early_access_id) if early_access_id is not None else None
    if early_access_id is not None and request is None:
        raise LookupError(f"no early-access request with id {early_access_id}")
    note = (note or "").strip() or (request.email if request else None)
    for _ in range(5):  # a clash among 2**60 codes is all but impossible; retry anyway
        codes = [
            InviteCode(code=new_code(), token_allowance=token_allowance, note=note, created_by=created_by)
            for _ in range(count)
        ]
        session.add_all(codes)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            continue
        if request is not None:
            request.invite_code_id = codes[0].id
        session.commit()
        return codes
    raise RuntimeError("could not generate unique invite codes")


def delete_invite(session: Session, invite_id: int) -> None:
    """Revoke an unused code (committed)."""
    invite = session.get(InviteCode, invite_id)
    if invite is None:
        raise LookupError(f"no invite code with id {invite_id}")
    if invite.used_at is not None:
        raise InviteAlreadyUsed
    session.delete(invite)
    session.commit()


# --------------------------------------------------------------------------- early access


def list_early_access(session: Session) -> list[tuple[EarlyAccessRequest, InviteCode | None]]:
    """Every request, newest first, with the code generated for it (if any)."""
    rows = session.execute(
        select(EarlyAccessRequest, InviteCode)
        .outerjoin(InviteCode, InviteCode.id == EarlyAccessRequest.invite_code_id)
        .order_by(EarlyAccessRequest.created_at.desc(), EarlyAccessRequest.id.desc())
    ).all()
    return [(request, invite) for request, invite in rows]


def delete_early_access(session: Session, request_id: int) -> None:
    """Dismiss a request (committed)."""
    request = session.get(EarlyAccessRequest, request_id)
    if request is None:
        raise LookupError(f"no early-access request with id {request_id}")
    session.delete(request)
    session.commit()


# --------------------------------------------------------------------------- accounts


def account_usage(session: Session, tenant_id: str) -> AccountUsage:
    """Every token and dollar ``tenant_id`` has used, read as that tenant."""
    with tenant_context(tenant_id), session_factory(session.get_bind())() as tenant_session:
        return AccountUsage(llm_access.tokens_used(tenant_session), llm_access.total_cost(tenant_session))


def list_accounts(session: Session) -> list[Account]:
    """Every account, newest first, with what it has used and when it last signed in."""
    users = session.scalars(select(User).order_by(User.created_at.desc(), User.id.desc())).all()
    last_seen = dict(
        session.execute(select(UserSession.user_id, func.max(UserSession.created_at)).group_by(UserSession.user_id)).all()
    )
    return [Account(user, account_usage(session, user.tenant_id), last_seen.get(user.id)) for user in users]


def get_account(session: Session, user_id: int) -> Account:
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(f"no user with id {user_id}")
    last_seen = session.scalar(select(func.max(UserSession.created_at)).where(UserSession.user_id == user_id))
    return Account(user, account_usage(session, user.tenant_id), last_seen)


def grant_tokens(session: Session, user_id: int, tokens: int) -> User:
    """Add ``tokens`` to the account's allowance (committed). Nothing else ever adds to it."""
    if tokens <= 0:
        raise ValueError("grant a positive number of tokens")
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(f"no user with id {user_id}")
    user.llm_tokens_granted += tokens
    session.commit()
    return user


def delete_account(session: Session, settings: Settings, user_id: int, *, acting_user_id: int) -> None:
    """Delete an account and everything in its tenant (committed): every tenant table's rows,
    its generated CV files, its sessions, the account and the tenant. Codes it signed up with
    keep its username."""
    if user_id == acting_user_id:
        raise CannotDeleteSelf
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(f"no user with id {user_id}")
    tenant_id = user.tenant_id

    with tenant_context(tenant_id), session_factory(session.get_bind())() as tenant_session:
        cv_ids = list(tenant_session.scalars(select(GeneratedCV.id)).all())
        # Children before parents, so no foreign key is left dangling.
        for table in reversed(Base.metadata.sorted_tables):
            if "tenant_id" in table.c and table.name not in ("users",):
                tenant_session.execute(delete(table).where(table.c.tenant_id == tenant_id))
        tenant_session.commit()

    session.execute(delete(UserSession).where(UserSession.user_id == user_id))
    session.delete(user)
    session.flush()
    tenant = session.get(Tenant, tenant_id)
    if tenant is not None:
        session.delete(tenant)
    session.commit()

    from app.tasks.cv.generate import cv_dir

    for cv_id in cv_ids:
        shutil.rmtree(cv_dir(settings, cv_id), ignore_errors=True)
