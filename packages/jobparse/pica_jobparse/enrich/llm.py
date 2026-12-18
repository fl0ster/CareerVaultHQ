"""The LLM seam of the extractions: each host (the app, the scraper) passes its own
``LlmClient``, which maps the call names below to its models and records the calls.

``call`` is one of the ``*`` constants of this module. ``source`` is an optional label
the host may record instead of its default for the call. ``private`` marks the input as
personal data (e.g. an e-mail) that the host must not store.
"""

from __future__ import annotations

from typing import Any, Protocol

INTERVIEW_STEPS_PRESENCE = "interview_steps_presence"
"""Decision: does the text describe the recruitment process at all?"""
INTERVIEW_STEPS_EXTRACT = "interview_steps_extract"
"""Chat: extract the ordered interview stages as JSON."""
INTERVIEW_STEPS_FAITHFUL = "interview_steps_faithful"
"""Decision: are the extracted stages faithful to the text?"""
PARSE_TECHNOLOGIES = "parse_technologies"
"""Chat: list the technologies named in a job description, each with a quote."""

CALLS = (INTERVIEW_STEPS_PRESENCE, INTERVIEW_STEPS_EXTRACT, INTERVIEW_STEPS_FAITHFUL, PARSE_TECHNOLOGIES)


class Decision(Protocol):
    def noul(self, name: str) -> float:
        """Probability (0-1) that the answer to the ``noul`` question ``name`` is true."""
        ...


class LlmClient(Protocol):
    def chat(
        self,
        prompt: str,
        *,
        call: str,
        system: str | None = None,
        temperature: float | None = None,
        source: str | None = None,
        private: bool = False,
    ) -> str:
        """Chat completion; returns the reply text."""
        ...

    def decide(
        self,
        *,
        state: str | dict[str, Any] | list[Any],
        questions: dict[str, dict[str, Any]],
        call: str,
        source: str | None = None,
        private: bool = False,
    ) -> Decision:
        """Typed-answer decision (Jev Decisions API shape)."""
        ...
