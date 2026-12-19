import httpx
import pytest

from pica_job_repository.embedding import allows_embedding

CSP = "content-security-policy"
XFO = "x-frame-options"


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ([], True),
        ([(XFO, "SAMEORIGIN")], False),
        ([(CSP, "default-src 'self'")], True),
        ([(CSP, "default-src 'self'"), (XFO, "DENY")], False),
        ([(CSP, "default-src 'self'; frame-ancestors 'self'")], False),
        ([(CSP, "frame-ancestors")], False),
        ([(CSP, "frame-ancestors https://*.jobs.example")], False),
        ([(CSP, "frame-ancestors https:")], False),
        ([(CSP, "Frame-Ancestors http: https:")], True),
        ([(CSP, "frame-ancestors *"), (XFO, "DENY")], True),
        ([(CSP, "frame-ancestors *"), (CSP, "frame-ancestors 'self'")], False),
        ([(CSP, "frame-ancestors *, frame-ancestors 'none'")], False),
        ([(CSP + "-report-only", "frame-ancestors 'none'")], True),
    ],
)
def test_allows_embedding(headers, expected):
    assert allows_embedding(httpx.URL("https://jobs.example/1"), httpx.Headers(headers)) is expected


def test_plain_http_pages_are_not_embedded():
    assert not allows_embedding(httpx.URL("http://jobs.example/1"), httpx.Headers())
