"""``python -m careervault_job_repository.openapi`` writes the contract snapshot ``openapi.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SNAPSHOT = Path(__file__).resolve().parents[1] / "openapi.json"


def contract() -> dict[str, Any]:
    from careervault_job_repository.api import create_app

    spec = create_app().openapi()
    spec["info"].pop("version", None)  # the contract, not the release
    return spec


if __name__ == "__main__":
    SNAPSHOT.write_text(json.dumps(contract(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {SNAPSHOT}")
