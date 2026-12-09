"""Minimal OpenRouter client implementing ``careervault_jobparse.enrich.LlmClient``.

Every call is recorded in ``llm_calls`` (call name, model, status, cost, latency). Prompts
and replies are not stored: the repository only sends public job descriptions, but there is no
need to keep them. Chat calls use ``openrouter_chat_model``, decisions (Jev Decisions API)
``openrouter_decision_model``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.orm import Session

from careervault_job_repository.config import Settings, get_settings
from careervault_job_repository.store import LlmCall


class LlmError(RuntimeError):
    pass


class LlmNotConfigured(LlmError):
    """``OPENROUTER_API_KEY`` is not set."""


@dataclass(frozen=True)
class Decision:
    answers: dict[str, Any]

    def noul(self, name: str) -> float:
        answer = self.answers.get(name)
        value = answer.get("noul") if isinstance(answer, dict) else None
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise LlmError(f"answer {name!r} has no noul probability")
        return float(value)


class OpenRouterClient:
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

    @property
    def configured(self) -> bool:
        return bool(self.settings.openrouter_api_key)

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
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body: dict[str, Any] = {
            "model": self.settings.openrouter_chat_model,
            "messages": messages,
            "usage": {"include": True},
        }
        if temperature is not None:
            body["temperature"] = temperature
        raw = self._post(f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions", body, call, source, "choices")
        try:
            content = raw["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError("response has no choices[0].message.content") from exc
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        return content if isinstance(content, str) else str(content)

    def decide(
        self,
        *,
        state: str | dict[str, Any] | list[Any],
        questions: dict[str, dict[str, Any]],
        call: str,
        source: str | None = None,
        private: bool = False,
    ) -> Decision:
        body = {"model": self.settings.openrouter_decision_model, "state": state, "questions": questions}
        raw = self._post(self.settings.openrouter_decisions_url, body, call, source, "answers")
        answers = raw.get("answers")
        if not isinstance(answers, dict):
            raise LlmError("response has no answers object")
        return Decision(answers)

    def _post(self, url: str, body: dict[str, Any], call: str, source: str | None, result_key: str) -> dict[str, Any]:
        if not self.configured:
            raise LlmNotConfigured("OPENROUTER_API_KEY is not set")
        record = LlmCall(call=call, source=source, model=body["model"])
        self.session.add(record)
        self.session.commit()
        started = time.perf_counter()
        headers = {"Authorization": f"Bearer {self.settings.openrouter_api_key}", "X-Title": "CareerVaultHQ job repository"}
        try:
            with httpx.Client(timeout=self.settings.openrouter_timeout, transport=self._transport) as client:
                response = client.post(url, json=body, headers=headers)
            raw = response.json() if response.content else None
        except (httpx.HTTPError, ValueError) as exc:
            self._finish(record, started, error=f"request failed: {exc}")
            raise LlmError(f"OpenRouter request failed: {exc}") from exc
        if response.status_code >= 400 or not isinstance(raw, dict) or result_key not in raw:
            detail = raw.get("error") if isinstance(raw, dict) else None
            error = f"HTTP {response.status_code}: {detail or response.text[:500]}"
            self._finish(record, started, error=error)
            raise LlmError(f"OpenRouter error: {error}")
        usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else {}
        record.cost = usage.get("cost")
        record.total_tokens = usage.get("total_tokens")
        record.generation_id = raw.get("id")
        record.model = raw.get("model") or record.model
        self._finish(record, started)
        return raw

    def _finish(self, record: LlmCall, started: float, *, error: str | None = None) -> None:
        record.status = LlmCall.STATUS_FAILED if error else LlmCall.STATUS_OK
        record.error = error
        record.latency_ms = int((time.perf_counter() - started) * 1000)
        self.session.commit()
