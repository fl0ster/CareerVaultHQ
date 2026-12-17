"""Where an LLM call is sent: OpenRouter (the default) or a self-hosted, OpenAI-compatible
server such as Ollama, vLLM, LM Studio, llama.cpp or a LiteLLM proxy.

Providers other than OpenRouter are declared in the ``[providers]`` table of the model
overrides file (``OPENROUTER_MODELS_FILE``, see ``llm_models.example.toml``)::

    [providers.local]
    base_url = "http://ollama:11434/v1"
    api_key_env = "LOCAL_LLM_API_KEY"   # optional: env var holding the key
    default_model = "qwen3:14b"         # used when LLM_DEFAULT_PROVIDER = "local"

A model reference is ``"<provider>:<model>"`` (``"local:qwen3:14b"``) or a bare id, which
goes to ``LLM_DEFAULT_PROVIDER``. Only the first colon is read, and only when what comes
before it is a declared provider, so OpenRouter ids such as ``"x/y:free"`` are unaffected.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.config import Settings

OPENROUTER = "openrouter"


@dataclass(frozen=True, slots=True)
class Provider:
    name: str
    base_url: str
    api_key_env: str | None = None
    default_model: str | None = None

    @property
    def is_openrouter(self) -> bool:
        return self.name == OPENROUTER

    def api_key(self, settings: Settings) -> str:
        if self.is_openrouter:
            return settings.openrouter_api_key
        return os.environ.get(self.api_key_env, "") if self.api_key_env else ""


@dataclass(frozen=True, slots=True)
class Route:
    provider: Provider
    model: str


@lru_cache
def load_providers(path: Path) -> dict[str, Provider]:
    """Declared providers from ``[providers]`` of the TOML file at ``path`` (none when the file
    does not exist). Raises ``ValueError`` on a malformed entry."""
    if not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path}: invalid TOML: {exc}") from exc
    table = data.get("providers", {})
    if not isinstance(table, dict):
        raise ValueError(f"{path}: [providers] must be a table")
    providers: dict[str, Provider] = {}
    for name, entry in table.items():
        if name == OPENROUTER:
            raise ValueError(f"{path}: provider {OPENROUTER!r} is built in; set OPENROUTER_* instead")
        if not isinstance(entry, dict) or not isinstance(entry.get("base_url"), str) or not entry["base_url"].strip():
            raise ValueError(f"{path}: [providers.{name}] needs a base_url string")
        unknown = sorted(set(entry) - {"base_url", "api_key_env", "default_model"})
        if unknown:
            raise ValueError(f"{path}: [providers.{name}] has unknown key(s) {unknown}")
        providers[name] = Provider(
            name=name,
            base_url=entry["base_url"].strip().rstrip("/"),
            api_key_env=entry.get("api_key_env") or None,
            default_model=entry.get("default_model") or None,
        )
    return providers


def providers(settings: Settings) -> dict[str, Provider]:
    builtin = Provider(name=OPENROUTER, base_url=settings.openrouter_base_url.rstrip("/"))
    return {OPENROUTER: builtin, **load_providers(settings.openrouter_models_file)}


def default_provider(settings: Settings) -> Provider:
    known = providers(settings)
    try:
        return known[settings.llm_default_provider]
    except KeyError as exc:
        raise ValueError(
            f"LLM_DEFAULT_PROVIDER={settings.llm_default_provider!r} is not declared; known: {sorted(known)}"
        ) from exc


def route(model: str, settings: Settings, *, overridden: bool = True) -> Route:
    """Split ``model`` into its provider and the provider's model id. ``overridden`` is false
    for a call's built-in default (an OpenRouter id), which a self-hosted default provider
    replaces with its ``default_model``."""
    known = providers(settings)
    prefix, sep, rest = model.partition(":")
    if sep and prefix in known and rest:
        return Route(known[prefix], rest)
    provider = default_provider(settings)
    if not provider.is_openrouter and not overridden:
        if not provider.default_model:
            raise ValueError(f"provider {provider.name!r} is the default, so it needs a default_model")
        return Route(provider, provider.default_model)
    return Route(provider, model)
