import json

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings
from app.llm_calls import ChatCall, DecisionCall
from app.llm_providers import load_providers, route
from app.models import OpenRouterUsage
from app.services.openrouter import OpenRouterError, OpenRouterService

CHAT = ChatCall(key="p_chat", source="tests.chat", model="openai/gpt-4o-mini", purpose="t", used_in="t")
DECIDE = DecisionCall(key="p_decide", source="tests.decide", model="typesafe/jev-1.14", purpose="t", used_in="t")


@pytest.fixture
def models_file(tmp_path, monkeypatch):
    path = tmp_path / "llm_models.toml"
    path.write_text(
        '[providers.local]\nbase_url = "http://ollama:11434/v1/"\napi_key_env = "LOCAL_KEY"\ndefault_model = "qwen3:14b"\n'
    )
    monkeypatch.setenv("LOCAL_KEY", "local-secret")
    load_providers.cache_clear()
    yield path
    load_providers.cache_clear()


def _settings(models_file, **kw):
    return Settings(openrouter_api_key="sk-test", cors_origins=[], openrouter_models_file=models_file, **kw)


def _reply(content, model="qwen3:14b"):
    return {
        "model": model,
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3},
    }


def _service(db_session, settings, seen, content):
    def handle(request):
        seen.append(request)
        return httpx.Response(200, json=_reply(content))

    return OpenRouterService(db_session, settings, transport=httpx.MockTransport(handle))


def test_route_prefix_and_default(models_file):
    settings = _settings(models_file)
    assert route("local:qwen3:14b", settings).provider.name == "local"
    assert route("local:qwen3:14b", settings).model == "qwen3:14b"
    # OpenRouter variant suffixes are not provider prefixes.
    assert route("meta/llama:free", settings).provider.name == "openrouter"
    local_default = _settings(models_file, llm_default_provider="local")
    assert route("openai/gpt-4o-mini", local_default, overridden=False).model == "qwen3:14b"


def test_invalid_provider_entry(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_text("[providers.x]\nbase = 1\n")
    with pytest.raises(ValueError):
        load_providers(path)


def test_self_hosted_chat_skips_openrouter_extras(db_session, models_file):
    seen = []
    settings = _settings(models_file, openrouter_site_url="http://x")
    result = _service(db_session, settings, seen, "hi").chat("hello", call=CHAT, model="local:qwen3:14b")

    req = seen[0]
    assert str(req.url) == "http://ollama:11434/v1/chat/completions"
    assert req.headers["Authorization"] == "Bearer local-secret"
    assert "HTTP-Referer" not in req.headers
    body = json.loads(req.content)
    assert "provider" not in body and "usage" not in body
    assert result.model == "local:qwen3:14b"
    db_session.expire_all()
    [row] = db_session.scalars(select(OpenRouterUsage))
    assert row.model == "local:qwen3:14b" and row.cost == 0 and row.total_tokens == 10


def test_self_hosted_works_without_openrouter_key(db_session, models_file):
    settings = Settings(cors_origins=[], openrouter_models_file=models_file, llm_default_provider="local")
    assert _service(db_session, settings, [], "ok").chat("x", call=CHAT).text == "ok"


@pytest.mark.parametrize(
    ("privacy", "expected"),
    [("zdr", {"data_collection": "deny", "zdr": True}), ("deny_collection", {"data_collection": "deny"}), ("off", None)],
)
def test_privacy_on_openrouter(db_session, models_file, privacy, expected):
    seen = []
    settings = _settings(models_file, llm_privacy=privacy)
    _service(db_session, settings, seen, "x").chat("x", call=CHAT, extra={"provider": {"data_collection": "allow"}})
    provider = json.loads(seen[0].content).get("provider")
    assert provider == (expected or {"data_collection": "allow"})


def test_decision_emulated_on_self_hosted(db_session, models_file):
    seen = []
    settings = _settings(models_file, llm_default_provider="local")
    questions = {"is_match": {"type": "noul", "instructions": "Match?"}}
    result = _service(db_session, settings, seen, '```json\n{"is_match": {"probability": 0.7}}\n```').decide(
        state={"job": "x"}, questions=questions, call=DECIDE
    )
    assert result.noul("is_match") == pytest.approx(0.7)
    body = json.loads(seen[0].content)
    assert body["model"] == "qwen3:14b" and body["response_format"] == {"type": "json_object"}
    db_session.expire_all()
    [row] = db_session.scalars(select(OpenRouterUsage))
    assert row.kind == OpenRouterUsage.KIND_DECISION


def test_decision_emulation_rejects_bad_reply(db_session, models_file):
    settings = _settings(models_file, llm_default_provider="local")
    service = _service(db_session, settings, [], '{"is_match": "maybe"}')
    with pytest.raises(OpenRouterError):
        service.decide(state="x", questions={"is_match": {"type": "noul"}}, call=DECIDE)
