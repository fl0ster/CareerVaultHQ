"""Request shape of the candidate details, shared by ``api.routes.candidate_details`` and
``tasks.cv_import``; kept outside ``app.api`` for the same reason as ``schemas.work_history``."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_PHOTO_LENGTH = 1_000_000
"""The browser scales the picture down before saving; this only rejects runaway payloads."""
PHOTO_PATTERN = r"^(data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/]+=*)?$"


class LanguageEntry(BaseModel):
    language: str = Field(default="", max_length=64)
    level: str = Field(default="", max_length=128)


class CandidateDetailsIn(BaseModel):
    first_name: str = Field(default="", max_length=128)
    last_name: str = Field(default="", max_length=128)
    email: str = Field(default="", max_length=256)
    phone: str = Field(default="", max_length=64)
    website: str = Field(default="", max_length=512)
    github: str = Field(default="", max_length=512)
    linkedin: str = Field(default="", max_length=512)
    location: str = Field(default="", max_length=256)
    country: str = Field(default="", max_length=128)
    """Country the candidate lives in; jobs that only hire elsewhere are scored 0."""
    growth_reach: int = Field(default=2, ge=0, le=4)
    """Career-growth slider for job scoring: 0 = roles matching the current skillset exactly,
    4 = roles where experience transfers or is quickly gained."""
    work_modes: list[Literal["remote", "hybrid", "office"]] = Field(default_factory=lambda: ["remote", "hybrid", "office"])
    """Work modes the candidate accepts; jobs with another known work mode are scored 0."""
    photo: str = Field(default="", max_length=MAX_PHOTO_LENGTH, pattern=PHOTO_PATTERN)
    """Profile picture as a base64 image ``data:`` URL; blank = none."""
    languages: list[LanguageEntry] = Field(default_factory=list)
    # The consent clause is a CV setting (``/api/cv-settings``), not a personal detail.

    @field_validator("work_modes")
    @classmethod
    def _unique_modes(cls, modes: list[str]) -> list[str]:
        return list(dict.fromkeys(modes))

    def cleaned(self) -> dict:
        """Trimmed values; blank language rows are dropped."""
        data = self.model_dump()
        for key, value in data.items():
            if isinstance(value, str):
                data[key] = value.strip()
        data["languages"] = [
            {k: v.strip() for k, v in lang.items()} for lang in data["languages"] if lang["language"].strip()
        ]
        return data
