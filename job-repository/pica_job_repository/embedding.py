"""Whether a page's response headers let another site show it in an iframe."""

from __future__ import annotations

import httpx


def allows_embedding(url: httpx.URL, headers: httpx.Headers) -> bool:
    """Judged for an app on any origin, plain-http ``localhost`` included, so a
    ``frame-ancestors`` list must allow everyone: ``*`` or ``http:`` (which covers https too;
    ``https:`` alone would refuse an http app). As in browsers, ``frame-ancestors`` overrides
    ``X-Frame-Options`` and every policy sent has to agree."""
    if url.scheme != "https":  # mixed content when the app itself is on https
        return False
    ancestors = []
    for policy in headers.get_list("content-security-policy", split_commas=True):
        for directive in policy.split(";"):
            name, *sources = directive.lower().split() or [""]
            if name == "frame-ancestors":
                ancestors.append(sources)
                break  # a repeated directive is ignored
    if ancestors:
        return all("*" in sources or "http:" in sources for sources in ancestors)
    return "x-frame-options" not in headers
