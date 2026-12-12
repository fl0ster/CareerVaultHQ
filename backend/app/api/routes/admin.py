"""``/api/admin``: the managed service's admin console (``app.services.admin``). Only for
administrators (``User.is_admin``, granted with ``python -m app.services.auth create-admin``):
``403`` for everyone else, and ``404`` on a self-hosted install, which has no console."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth import require_user
from app.config import Settings, get_settings
from app.db import get_session
from app.models import EarlyAccessRequest, InviteCode, User
from app.services import admin

MAX_TOKENS = 1_000_000_000


def require_admin(
    user: Annotated[User, Depends(require_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    if not settings.multitenant:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "administrators only")
    return user


router = APIRouter(dependencies=[Depends(require_admin)])

SessionDep = Annotated[Session, Depends(get_session)]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=admin.MAX_PAGE)]


class PageInfo(BaseModel):
    total: int
    offset: int
    limit: int
    has_more: bool


def _page_info(total: int, offset: int, limit: int, shown: int) -> dict:
    return {"total": total, "offset": offset, "limit": limit, "has_more": offset + shown < total}


def _not_found(exc: LookupError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))


# --------------------------------------------------------------------------- invite codes


class InviteOut(BaseModel):
    id: int
    code: str
    token_allowance: int
    note: str | None
    created_at: datetime
    created_by: str | None
    used_at: datetime | None
    used_by_username: str | None


class InviteIn(BaseModel):
    token_allowance: int = Field(ge=0, le=MAX_TOKENS)
    """LLM tokens the new account starts with."""
    count: int = Field(default=1, ge=1, le=admin.MAX_CODES_AT_ONCE)
    note: str | None = Field(default=None, max_length=256)
    early_access_id: int | None = None
    """Generate it for this early-access request (marked as invited; its e-mail is the default note)."""


def _invite_out(invite: InviteCode) -> InviteOut:
    return InviteOut(
        id=invite.id,
        code=invite.code,
        token_allowance=invite.token_allowance,
        note=invite.note,
        created_at=invite.created_at,
        created_by=invite.created_by,
        used_at=invite.used_at,
        used_by_username=invite.used_by_username,
    )


class InvitePage(PageInfo):
    items: list[InviteOut]
    unused: int
    """Unused codes in all, not only on this page."""


@router.get("/invites", response_model=InvitePage)
def list_invites(session: SessionDep, offset: Offset = 0, limit: Limit = 50) -> InvitePage:
    """A page of codes: unused first, newest first."""
    page = admin.list_invites(session, offset=offset, limit=limit)
    return InvitePage(
        items=[_invite_out(invite) for invite in page.items],
        unused=admin.count_unused_invites(session),
        **_page_info(page.total, offset, limit, len(page.items)),
    )


@router.post("/invites", response_model=list[InviteOut], status_code=status.HTTP_201_CREATED)
def create_invites(payload: InviteIn, session: SessionDep, user: Annotated[User, Depends(require_admin)]) -> list[InviteOut]:
    try:
        codes = admin.create_invites(
            session,
            token_allowance=payload.token_allowance,
            count=payload.count,
            note=payload.note,
            created_by=user.username,
            early_access_id=payload.early_access_id,
        )
    except LookupError as exc:
        raise _not_found(exc) from exc
    return [_invite_out(invite) for invite in codes]


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invite(invite_id: int, session: SessionDep) -> Response:
    """Revoke an unused code; ``409`` for a used one, which stays as the record of the sign-up."""
    try:
        admin.delete_invite(session, invite_id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except admin.InviteAlreadyUsed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "this code has been used: it stays on record") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- early access


class EarlyAccessOut(BaseModel):
    id: int
    email: str
    created_at: datetime
    invite: InviteOut | None
    """The code generated for this request, if any."""


def _request_out(request: EarlyAccessRequest, invite: InviteCode | None) -> EarlyAccessOut:
    return EarlyAccessOut(
        id=request.id,
        email=request.email,
        created_at=request.created_at,
        invite=_invite_out(invite) if invite else None,
    )


class EarlyAccessPage(PageInfo):
    items: list[EarlyAccessOut]
    waiting: int
    """Requests without a code yet, in all."""


@router.get("/early-access", response_model=EarlyAccessPage)
def list_early_access(session: SessionDep, offset: Offset = 0, limit: Limit = 50) -> EarlyAccessPage:
    """A page of requests, newest first."""
    page = admin.list_early_access(session, offset=offset, limit=limit)
    return EarlyAccessPage(
        items=[_request_out(request, invite) for request, invite in page.items],
        waiting=admin.count_waiting_early_access(session),
        **_page_info(page.total, offset, limit, len(page.items)),
    )


@router.delete("/early-access/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_early_access(request_id: int, session: SessionDep) -> Response:
    try:
        admin.delete_early_access(session, request_id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- accounts


class AccountOut(BaseModel):
    id: int
    username: str
    created_at: datetime
    last_seen_at: datetime | None
    """When the account last signed in."""
    onboarded: bool
    is_admin: bool
    tokens_granted: int
    """Every LLM token the account may use; it never renews."""
    tokens_used: int
    cost_usd: float
    """What those tokens cost (OpenRouter), all time."""


class GrantIn(BaseModel):
    tokens: int = Field(gt=0, le=MAX_TOKENS)


def _account_out(account: admin.Account) -> AccountOut:
    user = account.user
    return AccountOut(
        id=user.id,
        username=user.username,
        created_at=user.created_at,
        last_seen_at=account.last_seen_at,
        onboarded=user.onboarded_at is not None,
        is_admin=user.is_admin,
        tokens_granted=user.llm_tokens_granted,
        tokens_used=account.usage.tokens_used,
        cost_usd=account.usage.cost_usd,
    )


class AccountPage(PageInfo):
    items: list[AccountOut]


@router.get("/users", response_model=AccountPage)
def list_users(
    session: SessionDep,
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=admin.MAX_ACCOUNTS_PAGE)] = 50,
) -> AccountPage:
    """A page of accounts, newest first, with each one's token allowance and what it has used."""
    page = admin.list_accounts(session, offset=offset, limit=limit)
    return AccountPage(
        items=[_account_out(account) for account in page.items], **_page_info(page.total, offset, limit, len(page.items))
    )


@router.post("/users/{user_id}/grant", response_model=AccountOut)
def grant_tokens(user_id: int, payload: GrantIn, session: SessionDep) -> AccountOut:
    """Add tokens to the account's allowance."""
    try:
        admin.grant_tokens(session, user_id, payload.tokens)
        return _account_out(admin.get_account(session, user_id))
    except LookupError as exc:
        raise _not_found(exc) from exc


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[User, Depends(require_admin)],
) -> Response:
    """Delete the account and all its data; ``409`` for your own account."""
    try:
        admin.delete_account(session, settings, user_id, acting_user_id=user.id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except admin.CannotDeleteSelf as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "you cannot delete your own account here") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
