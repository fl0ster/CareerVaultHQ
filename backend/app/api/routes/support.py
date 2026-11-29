"""The voluntary "Buy me a coffee" prompt (``support_prompt``, a single row).

``GET /api/support`` tells the menu whether to offer it: only after the first accepted offer.
``POST /api/support/offer-accepted`` is sent by the frontend after each acceptance; it answers
``show: true`` only the first time, when it also records that moment. Kept in the database so
the prompt shows once per install, not once per browser.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import SupportPrompt

router = APIRouter()

PROMPT_ID = 1


class SupportState(BaseModel):
    unlocked: bool
    """An offer has been accepted: the menu offers "Buy me a coffee"."""


class OfferAccepted(BaseModel):
    show: bool
    """This was the first accepted offer: show the popup now."""


@router.get("", response_model=SupportState)
def support_state(session: Annotated[Session, Depends(get_session)]) -> SupportState:
    return SupportState(unlocked=session.get(SupportPrompt, PROMPT_ID) is not None)


@router.post("/offer-accepted", response_model=OfferAccepted)
def offer_accepted(session: Annotated[Session, Depends(get_session)]) -> OfferAccepted:
    if session.get(SupportPrompt, PROMPT_ID) is not None:
        return OfferAccepted(show=False)
    session.add(SupportPrompt(id=PROMPT_ID))
    try:
        session.commit()
    except IntegrityError:  # a concurrent request claimed it first
        session.rollback()
        return OfferAccepted(show=False)
    return OfferAccepted(show=True)
