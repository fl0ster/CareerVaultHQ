"""``python -m careervault_scraper.openapi`` writes the contract snapshot ``openapi.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SNAPSHOT = Path(__file__).resolve().parents[1] / "openapi.json"


def contract() -> dict[str, Any]:
    from careervault_scraper.api import create_app
    from careervault_scraper.config import Settings

    spec = create_app(Settings(scheduler_enabled=False)).openapi()
    spec["info"].pop("version", None)  # the contract, not the release
    return spec


if __name__ == "__main__":
    SNAPSHOT.write_text(json.dumps(contract(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {SNAPSHOT}")
