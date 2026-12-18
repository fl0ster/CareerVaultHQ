import json
from dataclasses import dataclass, field
from typing import Any

import pytest


@dataclass
class FakeDecision:
    p: float

    def noul(self, name: str) -> float:
        return self.p


@dataclass
class FakeLlm:
    """``LlmClient`` double: ``decisions[question name]`` is the Jev probability, ``reply``
    the chat reply (a dict is sent as JSON). ``calls`` records ``(kind, call, name)``."""

    reply: Any = None
    decisions: dict[str, float] = field(default_factory=dict)
    calls: list[tuple[str, str, Any]] = field(default_factory=list)

    def chat(self, prompt, *, call, system=None, temperature=None, source=None, private=False):
        self.calls.append(("chat", call, private))
        return self.reply if isinstance(self.reply, str) else json.dumps(self.reply)

    def decide(self, *, state, questions, call, source=None, private=False):
        (name,) = questions
        self.calls.append(("decide", call, name))
        return FakeDecision(self.decisions[name])


@pytest.fixture
def llm() -> FakeLlm:
    return FakeLlm()
