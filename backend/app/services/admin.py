"""The managed service's admin console (``app.api.routes.admin``): early-access requests, invite
codes, and the accounts with their LLM token allowances.

Accounts, invite codes and early-access requests are not tenant-scoped, so one session sees them
all. Every list is paged (``offset``/``limit``): early-access requests come from an open form,
and accounts grow with every sign-up.

What each account has used is tenant data (``openrouter_usage``), read for one page of accounts
at a time (``usage_by_tenant``). On SQLite that is one grouped query. On Postgres row-level
security shows a transaction only its own tenant's rows (``app.tenancy`` sets the tenant when a
transaction begins), so it is one short transaction per account of the page, bounded by
``MAX_ACCOUNTS_PAGE``.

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
from app.models import EarlyAccessRequest, GeneratedCV, InviteCode, OpenRouterUsage, Tenant, User, UserSession
from app.tenancy import tenant_context

# No 0/O, 1/I/L: codes are read out and typed by hand.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MAX_CODES_AT_ONCE = 50
MAX_PAGE = 200
MAX_ACCOUNTS_PAGE = 100
"""Smaller than the other lists: on Postgres each account costs a query of its own."""


class CannotDeleteSelf(Exception):
    """An administrator cannot delete their own account from the console."""


class InviteAlreadyUsed(Exception):
    """A used invite code stays, as the record of who signed up with it."""


@dataclass(frozen=True, slots=True)
class AccountUsage:
    tokens_used: int
    cost_usd: float


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: list[T]
    total: int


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


def list_invites(session: Session, *, offset: int = 0, limit: int = 50) -> Page[InviteCode]:
    """A page of codes: unused first, newest first within each."""
    items = session.scalars(
        select(InviteCode).order_by(InviteCode.used_at.is_not(None), InviteCode.id.desc()).offset(offset).limit(limit)
    ).all()
    return Page(list(items), session.scalar(select(func.count(InviteCode.id))) or 0)


def count_unused_invites(session: Session) -> int:
    return session.scalar(select(func.count(InviteCode.id)).where(InviteCode.used_at.is_(None))) or 0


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


def list_early_access(
    session: Session, *, offset: int = 0, limit: int = 50
) -> Page[tuple[EarlyAccessRequest, InviteCode | None]]:
    """A page of requests, newest first (by id, the primary key), with the code generated for each."""
    rows = session.execute(
        select(EarlyAccessRequest, InviteCode)
        .outerjoin(InviteCode, InviteCode.id == EarlyAccessRequest.invite_code_id)
        .order_by(EarlyAccessRequest.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    total = session.scalar(select(func.count(EarlyAccessRequest.id))) or 0
    return Page([(request, invite) for request, invite in rows], total)


def count_waiting_early_access(session: Session) -> int:
    """Requests no code has been generated for yet."""
    return session.scalar(select(func.count(EarlyAccessRequest.id)).where(EarlyAccessRequest.invite_code_id.is_(None))) or 0


def delete_early_access(session: Session, request_id: int) -> None:
    """Dismiss a request (committed)."""
    request = session.get(EarlyAccessRequest, request_id)
    if request is None:
        raise LookupError(f"no early-access request with id {request_id}")
    session.delete(request)
    session.commit()


# --------------------------------------------------------------------------- accounts


_USAGE = OpenRouterUsage.__table__
_USAGE_TOTALS = (func.coalesce(func.sum(_USAGE.c.total_tokens), 0), func.coalesce(func.sum(_USAGE.c.cost), 0.0))


def usage_by_tenant(session: Session, tenant_ids: list[str]) -> dict[str, AccountUsage]:
    """Every token and dollar each of ``tenant_ids`` has used (all time)."""
    if not tenant_ids:
        return {}
    usage = dict.fromkeys(tenant_ids, AccountUsage(0, 0.0))
    if session.get_bind().dialect.name != "postgresql":
        # No row-level security: one grouped query. Selected from the table, not the mapped class,
        # so the ORM's current-tenant filter (app.tenancy) does not narrow it to the admin's own.
        rows = session.execute(
            select(_USAGE.c.tenant_id, *_USAGE_TOTALS).where(_USAGE.c.tenant_id.in_(tenant_ids)).group_by(_USAGE.c.tenant_id)
        )
        for tenant_id, tokens, cost in rows:
            usage[tenant_id] = AccountUsage(int(tokens), float(cost))
        return usage
    # Row-level security shows a transaction only its own tenant's rows: one short transaction per
    # tenant, all in one session (the tenant is set when each transaction begins).
    with session_factory(session.get_bind())() as tenant_session:
        for tenant_id in tenant_ids:
            with tenant_context(tenant_id):
                tokens, cost = tenant_session.execute(select(*_USAGE_TOTALS)).one()
                tenant_session.rollback()
            usage[tenant_id] = AccountUsage(int(tokens), float(cost))
    return usage


def _last_seen(session: Session, user_ids: list[int]) -> dict[int, datetime]:
    if not user_ids:
        return {}
    rows = session.execute(
        select(UserSession.user_id, func.max(UserSession.created_at))
        .where(UserSession.user_id.in_(user_ids))
        .group_by(UserSession.user_id)
    )
    return {user_id: seen for user_id, seen in rows}


def _accounts(session: Session, users: list[User]) -> list[Account]:
    usage = usage_by_tenant(session, [user.tenant_id for user in users])
    seen = _last_seen(session, [user.id for user in users])
    return [Account(user, usage[user.tenant_id], seen.get(user.id)) for user in users]


def list_accounts(session: Session, *, offset: int = 0, limit: int = 50) -> Page[Account]:
    """A page of accounts, newest first (by id), with what each has used and when it last signed in."""
    limit = min(limit, MAX_ACCOUNTS_PAGE)
    users = list(session.scalars(select(User).order_by(User.id.desc()).offset(offset).limit(limit)).all())
    return Page(_accounts(session, users), session.scalar(select(func.count(User.id))) or 0)


def get_account(session: Session, user_id: int) -> Account:
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(f"no user with id {user_id}")
    return _accounts(session, [user])[0]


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
