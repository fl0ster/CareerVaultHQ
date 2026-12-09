"""``openapi.json`` (checked in) is the feed contract the app's client is written against.
Regenerate it after an intended change: ``python -m careervault_job_repository.openapi``."""

import json
from pathlib import Path

from careervault_job_repository.openapi import contract

SNAPSHOT = Path(__file__).resolve().parents[1] / "openapi.json"


def test_contract_matches_snapshot():
    assert contract() == json.loads(SNAPSHOT.read_text()), "API changed: regenerate openapi.json if intended"
