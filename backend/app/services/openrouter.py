"""OpenRouter client shared by the API routes and the background tasks.

Two kinds of call are supported:

* :meth:`OpenRouterService.chat` - plain chat completion (``/v1/chat/completions``) that
  returns text.
* :meth:`OpenRouterService.decide` - Jev Decisions API (``/alpha/decisions``): a ``state``
  plus named typed questions (``noul``/``choice``/``score``/``box``) answered with
  probabilities instead of free text. See https://openrouter.ai/docs/guides/community/jev.

Every OpenRouter request, successful or not, is added to the hourly totals in ``openrouter_usage``
(one upsert per call, keyed by hour, the caller's ``source`` label, kind, model and status):
call count, tokens and the cost reported by the API (``usage.cost``; chat requests ask for
it via ``usage: {"include": true}``, the decisions endpoint always returns it). Prompts and
responses are not stored.

Usage from another route or task::

    from app import llm_calls
    from app.services.openrouter import get_openrouter  # FastAPI dependency
    from app.services.openrouter import OpenRouterService

    service = OpenRouterService(session)             # anywhere a Session is at hand
    text = service.chat("Summarise this", call=llm_calls.PARSE_TECHNOLOGIES).text

    decision = service.decide(
        state={"candidate_profile": profile, "job_description": description},
        questions={"is_match": {"type": "noul", "instructions": "Is this a good match?"}},
        call=llm_calls.JOB_EVALUATION,
    )
    probability = decision.noul("is_match")

Every call is registered in :mod:`app.llm_calls`, which sets its model (overridable per
deployment) and its ``openrouter_usage.source`` label.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated, Any

import httpx
from fastapi import Depends
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.llm_calls import CALLS_BY_KEY, ChatCall, DecisionCall, LlmCall, resolve_route
from app.llm_providers import Provider, Route
from app.models import OpenRouterUsage, utcnow
from app.services.llm_access import llm_status

Message = dict[str, Any]


class OpenRouterError(Exception):
    """Raised when OpenRouter cannot be called or returns an unusable response."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class LlmUnavailable(OpenRouterError):
    """No call can succeed now (``app.services.llm_access``): callers stop instead of
    retrying, and leave the work for when the LLM is back."""


class OpenRouterNotConfigured(LlmUnavailable):
    """``OPENROUTER_API_KEY`` is empty."""


class AllowanceExhausted(LlmUnavailable):
    """The user's LLM allowance (monthly, or managed their granted tokens) is used up."""


@dataclass(slots=True)
class Usage:
    cost: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None

    @classmethod
    def from_response(cls, body: dict[str, Any]) -> Usage:
        """Chat completions report ``prompt_tokens``/``completion_tokens``; the decisions
        endpoint reports ``input_tokens``/``output_tokens``. Both carry ``cost``."""
        usage = body.get("usage") or {}
        prompt = _as_int(usage.get("prompt_tokens", usage.get("input_tokens")))
        completion = _as_int(usage.get("completion_tokens", usage.get("output_tokens")))
        total = _as_int(usage.get("total_tokens"))
        if total is None and prompt is not None and completion is not None:
            total = prompt + completion
        return cls(
            cost=_as_float(usage.get("cost")),
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total,
        )


@dataclass(slots=True)
class ChatResult:
    text: str
    model: str
    usage: Usage
    raw: dict[str, Any] = field(repr=False)


@dataclass(slots=True)
class DecisionResult:
    answers: dict[str, dict[str, Any]]
    """Keyed by question name. ``noul`` answers carry ``noul`` (probability of "yes"),
    ``choice`` answers ``choice`` + ``probabilities``, ``score`` answers ``score`` +
    ``probabilities`` + ``legend``; a ``refusal`` answer has only ``type``."""
    model: str
    usage: Usage
    raw: dict[str, Any] = field(repr=False)

    def answer(self, name: str, expected_type: str | None = None) -> dict[str, Any]:
        try:
            answer = self.answers[name]
        except KeyError as exc:
            raise OpenRouterError(f"no answer for question {name!r}") from exc
        if expected_type is not None and answer.get("type") != expected_type:
            raise OpenRouterError(f"question {name!r}: expected a {expected_type!r} answer, got {answer.get('type')!r}")
        return answer

    def noul(self, name: str) -> float:
        """Probability of "yes" for a ``noul`` question."""
        return float(self.answer(name, "noul")["noul"])

    def choice(self, name: str) -> str:
        return str(self.answer(name, "choice")["choice"])

    def score(self, name: str) -> float:
        return float(self.answer(name, "score")["score"])


def _as_float(value: object) -> float | None:
    try:
        return None if value is None else float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _as_int(value: object) -> int | None:
    try:
        return None if value is None else int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _check_kind(call: LlmCall, expected: type[LlmCall]) -> None:
    """Guards against untyped callers; type checkers already reject the wrong class."""
    if not isinstance(call, expected):
        raise TypeError(f"OpenRouter call {call.key!r} is a {call.kind!r} call, not {expected.kind!r}")


def build_messages(prompt: str, system: str | None = None) -> list[Message]:
    messages: list[Message] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    return messages


class OpenRouterService:
    """Thin synchronous wrapper around the OpenRouter chat completions endpoint.

    ``session`` is used only to record usage; the caller owns its lifecycle. ``transport``
    lets tests inject an ``httpx.MockTransport``.
    """

    def __init__(
        self,
        session: Session,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self._transport = transport

    # --- public API -------------------------------------------------------------------

    def chat(
        self,
        prompt: str | None = None,
        *,
        call: ChatCall,
        source: str | None = None,
        messages: list[Message] | None = None,
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> ChatResult:
        """Free-text chat completion. Pass either ``prompt`` (+ optional ``system``) or a
        full ``messages`` list. ``call`` sets the model and ``source`` label;
        ``source``/``model`` override them (API playground, label reuse)."""
        _check_kind(call, ChatCall)
        route = resolve_route(call, self.settings, model)
        body = self._body(
            route,
            self._messages(prompt, messages, system),
            temperature=temperature,
            max_tokens=max_tokens,
            extra=extra,
        )
        raw, usage = self._call(
            route,
            f"{route.provider.base_url}/chat/completions",
            body,
            source=source or call.source,
            kind=OpenRouterUsage.KIND_CHAT,
            result_key="choices",
            result_type=list,
        )
        return ChatResult(
            text=self._content(raw),
            model=self._model_label(route, raw),
            usage=usage,
            raw=raw,
        )

    def decide(
        self,
        *,
        state: str | dict[str, Any] | list[Any],
        questions: dict[str, dict[str, Any]],
        call: DecisionCall,
        source: str | None = None,
        model: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> DecisionResult:
        """Jev Decisions API call. ``state`` is the content to judge (string, object or
        array); ``questions`` maps a name of your choice to a question such as
        ``{"type": "noul", "instructions": "...", "criteria": {"true": "...", "false": "..."}}``.
        ``extra`` is merged into the request body (``assets``, ``provider``, ``trace``, ...).
        ``call`` sets the model and ``source`` label; ``source``/``model`` override them.
        """
        _check_kind(call, DecisionCall)
        if not questions:
            raise ValueError("at least one question is required")
        route = resolve_route(call, self.settings, model)
        if not route.provider.is_openrouter:
            return self._emulated_decision(route, state, questions, source=source or call.source)
        body: dict[str, Any] = {"model": route.model, "state": state, "questions": questions}
        if extra:
            body.update(extra)
        self._apply_privacy(body)
        raw, usage = self._call(
            route,
            self.settings.openrouter_decisions_url,
            body,
            source=source or call.source,
            kind=OpenRouterUsage.KIND_DECISION,
            result_key="answers",
            result_type=dict,
        )
        return DecisionResult(
            answers=raw["answers"],
            model=self._model_label(route, raw),
            usage=usage,
            raw=raw,
        )

    # --- internals --------------------------------------------------------------------

    @staticmethod
    def _messages(prompt: str | None, messages: list[Message] | None, system: str | None) -> list[Message]:
        if messages:
            return list(messages)
        if prompt is None:
            raise ValueError("either prompt or messages is required")
        return build_messages(prompt, system)

    def _body(
        self,
        route: Route,
        messages: list[Message],
        *,
        temperature: float | None,
        max_tokens: int | None,
        extra: dict[str, Any] | None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"model": route.model, "messages": messages}
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if extra:
            body.update(extra)
        if route.provider.is_openrouter:
            # Ask OpenRouter to include the cost of the call in the response.
            body["usage"] = {"include": True}
            self._apply_privacy(body)
        return body

    def _apply_privacy(self, body: dict[str, Any]) -> None:
        """Restrict OpenRouter's routing to providers that keep the prompt private
        (``LLM_PRIVACY``). Applied last, so a caller's ``provider`` options cannot loosen it."""
        privacy = self.settings.llm_privacy
        if privacy == "off":
            return
        rules: dict[str, Any] = {"data_collection": "deny"}
        if privacy == "zdr":
            rules["zdr"] = True
        body["provider"] = {**(body.get("provider") or {}), **rules}

    @staticmethod
    def _model_label(route: Route, raw: dict[str, Any] | None = None) -> str:
        """Model as reported and stored in usage; self-hosted ones keep their provider prefix."""
        model = (raw or {}).get("model") or route.model
        return model if route.provider.is_openrouter else f"{route.provider.name}:{model}"

    @staticmethod
    def _content(raw: dict[str, Any]) -> str:
        try:
            content = raw["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise OpenRouterError("response has no choices[0].message.content") from exc
        if isinstance(content, list):  # multi-part content; keep the text parts
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        return content if isinstance(content, str) else str(content)

    def _headers(self, provider: Provider) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = provider.api_key(self.settings)
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if not provider.is_openrouter:
            return headers
        if self.settings.openrouter_site_url:
            headers["HTTP-Referer"] = self.settings.openrouter_site_url
        if self.settings.openrouter_site_name:
            headers["X-Title"] = self.settings.openrouter_site_name
        return headers

    def _call(
        self,
        route: Route,
        url: str,
        body: dict[str, Any],
        *,
        source: str,
        kind: str,
        result_key: str,
        result_type: type,
    ) -> tuple[dict[str, Any], Usage]:
        """POST ``body`` to ``url``, record its usage and return the parsed JSON response.
        A successful response must carry ``result_key`` of type ``result_type``; anything
        else is recorded as a failed call and raised as :class:`OpenRouterError`."""
        access = llm_status(self.session, self.settings)
        if access.reason == "no_key" or (route.provider.is_openrouter and not self.settings.openrouter_api_key):
            raise OpenRouterNotConfigured(access.message or "OPENROUTER_API_KEY is not set")
        if access.reason == "allowance_exhausted":
            raise AllowanceExhausted(access.message or "")

        def record(status: str, raw: object = None) -> Usage:
            usage = Usage.from_response(raw) if isinstance(raw, dict) else Usage()
            if not route.provider.is_openrouter:  # self-hosted: nothing to bill or track
                return usage
            model = self._model_label(route, raw if isinstance(raw, dict) else None)
            record_usage(self.session, source=source, kind=kind, model=model, status=status, usage=usage)
            return usage

        # Commit the caller's pending work now, so no write lock is held during the request.
        self.session.commit()
        try:
            with httpx.Client(timeout=self.settings.openrouter_timeout, transport=self._transport) as client:
                response = client.post(url, json=body, headers=self._headers(route.provider))
        except httpx.HTTPError as exc:
            record(OpenRouterUsage.STATUS_FAILED)
            raise OpenRouterError(f"{route.provider.name} request failed: {exc}") from exc

        try:
            raw = response.json()
        except ValueError:
            raw = None
        if response.status_code >= 400 or not isinstance(raw, dict):
            record(OpenRouterUsage.STATUS_FAILED, raw)
            detail = self._error_detail(raw, response.text)
            raise OpenRouterError(
                f"{route.provider.name} returned HTTP {response.status_code}: {detail}",
                status_code=response.status_code,
            )
        if not isinstance(raw.get(result_key), result_type):
            record(OpenRouterUsage.STATUS_FAILED, raw)
            # OpenRouter may answer 200 with an ``error`` object (e.g. provider failure).
            if "error" in raw:
                raise OpenRouterError(f"OpenRouter error: {self._error_detail(raw, response.text)}")
            raise OpenRouterError(f"response has no {result_key} {result_type.__name__}")

        return raw, record(OpenRouterUsage.STATUS_OK, raw)

    def _emulated_decision(
        self,
        route: Route,
        state: str | dict[str, Any] | list[Any],
        questions: dict[str, dict[str, Any]],
        *,
        source: str,
    ) -> DecisionResult:
        """The Decisions API exists only on OpenRouter: on a self-hosted model, ask the same
        questions through chat for a JSON object and shape the reply like its ``answers``."""
        body = self._body(
            route,
            build_messages(_decision_prompt(state, questions), DECISION_SYSTEM),
            temperature=0,
            max_tokens=None,
            extra={"response_format": {"type": "json_object"}},
        )
        raw, usage = self._call(
            route,
            f"{route.provider.base_url}/chat/completions",
            body,
            source=source,
            kind=OpenRouterUsage.KIND_DECISION,
            result_key="choices",
            result_type=list,
        )
        return DecisionResult(
            answers=_parse_decision(self._content(raw), questions),
            model=self._model_label(route, raw),
            usage=usage,
            raw=raw,
        )

    @staticmethod
    def _error_detail(raw: object, text: str) -> str:
        if isinstance(raw, dict):
            error = raw.get("error")
            if isinstance(error, dict) and error.get("message"):
                return str(error["message"])
            if error:
                return str(error)
        return text[:500]


DECISION_SYSTEM = (
    "You judge the content in STATE and answer each question in QUESTIONS. Reply with one JSON "
    'object only, keyed by question name. noul: {"probability": <0..1 that the answer is yes/true>}. '
    'choice: {"choice": <one of the options>}. score: {"score": <number in the given range>}.'
)


def _decision_prompt(state: object, questions: dict[str, dict[str, Any]]) -> str:
    state_text = state if isinstance(state, str) else json.dumps(state, ensure_ascii=False, indent=2)
    return f"STATE:\n{state_text}\n\nQUESTIONS:\n{json.dumps(questions, ensure_ascii=False, indent=2)}"


def _parse_decision(text: str, questions: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map the model's JSON reply onto Decisions API answers; raise on anything unusable."""
    start, end = text.find("{"), text.rfind("}")
    try:
        reply = json.loads(text[start : end + 1]) if start != -1 else None
    except ValueError:
        reply = None
    if not isinstance(reply, dict):
        raise OpenRouterError("decision reply is not a JSON object")
    answers: dict[str, dict[str, Any]] = {}
    for name, question in questions.items():
        kind = question.get("type")
        item = reply.get(name)
        value = item if not isinstance(item, dict) else next(iter(item.values()), None)
        if kind == "noul":
            if isinstance(value, bool):
                value = 1.0 if value else 0.0
            probability = _as_float(value)
            if probability is None or not 0.0 <= probability <= 1.0:
                raise OpenRouterError(f"question {name!r}: no probability in the decision reply")
            answers[name] = {"type": "noul", "noul": probability}
        elif kind == "choice" and isinstance(value, str):
            answers[name] = {"type": "choice", "choice": value, "probabilities": {value: 1.0}}
        elif kind == "score" and _as_float(value) is not None:
            answers[name] = {"type": "score", "score": _as_float(value), "probabilities": {}, "legend": {}}
        else:
            raise OpenRouterError(f"question {name!r}: unsupported or missing {kind!r} answer")
    return answers


_COUNTERS = ("calls", "cost", "prompt_tokens", "completion_tokens", "total_tokens")


def record_usage(session: Session, *, source: str, kind: str, model: str, status: str, usage: Usage) -> None:
    """Add one call to its ``openrouter_usage`` row (current UTC hour, ``source``, ``kind``,
    ``model``, ``status``) with a single atomic upsert, and commit."""
    dialect = session.get_bind().dialect.name
    insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
    table = OpenRouterUsage.__table__
    stmt = insert(table).values(
        hour=utcnow().replace(minute=0, second=0, microsecond=0),
        source=source,
        kind=kind,
        model=model,
        status=status,
        calls=1,
        cost=usage.cost or 0.0,
        prompt_tokens=usage.prompt_tokens or 0,
        completion_tokens=usage.completion_tokens or 0,
        total_tokens=usage.total_tokens or 0,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["tenant_id", "hour", "source", "kind", "model", "status"],
        set_={name: table.c[name] + stmt.excluded[name] for name in _COUNTERS},
    )
    session.execute(stmt)
    session.commit()


def get_openrouter(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[OpenRouterService]:
    """FastAPI dependency: ``service: Annotated[OpenRouterService, Depends(get_openrouter)]``."""
    yield OpenRouterService(session, settings)


class OpenRouterLlm:
    """``careervault_jobparse.enrich.LlmClient`` over an ``OpenRouterService``: the shared
    extractions name their calls by key (``careervault_jobparse.enrich.llm``), which maps to
    the ``app.llm_calls`` constant of the same key, so the app's models and usage totals
    apply. ``private`` is part of that protocol; nothing is stored, so it changes nothing."""

    def __init__(self, service: OpenRouterService) -> None:
        self.service = service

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
        chat_call = CALLS_BY_KEY[call]
        assert isinstance(chat_call, ChatCall), call
        return self.service.chat(prompt, call=chat_call, system=system, temperature=temperature, source=source).text

    def decide(
        self,
        *,
        state: str | dict[str, Any] | list[Any],
        questions: dict[str, dict[str, Any]],
        call: str,
        source: str | None = None,
        private: bool = False,
    ) -> DecisionResult:
        decision_call = CALLS_BY_KEY[call]
        assert isinstance(decision_call, DecisionCall), call
        return self.service.decide(state=state, questions=questions, call=decision_call, source=source)
