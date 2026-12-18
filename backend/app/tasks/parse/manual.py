"""Jobs added by hand through ``POST /api/jobs/manual``.

The entered fields are stored as a JSON document in ``jobs.html`` (on the ``manual``
source row) and read back by ``app.tasks.parse.parse_job``, which turns them into the job's
``JobParseResult`` like the feed does for scraped jobs.
"""

from __future__ import annotations

import json


def to_html(title: str, company: str, description: str) -> str:
    return json.dumps({"title": title, "company": company, "description": description})


def fields(html: str | None) -> dict[str, str]:
    """``{"title", "company", "description"}`` from a stored manual job (``""`` for a
    missing field); raises ``ValueError`` when ``html`` is not such a document."""
    data = json.loads(html or "")
    if not isinstance(data, dict):
        raise ValueError("not a manual job document")
    return {
        name: value.strip() if isinstance(value := data.get(name), str) else ""
        for name in ("title", "company", "description")
    }
