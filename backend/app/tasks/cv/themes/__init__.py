"""CV themes: one LaTeX template per look, filled by ``app.tasks.cv.render.render_cv``.

``classic.tex`` is the base theme. Every other theme takes the same placeholders and defines
the same macros (``cvrole``, ``cvsubrole``, ``cvsectionblock``, ``cvblock``, ``\\cvtech``,
``\\cvitem``, ``cvheader``, the ``muted`` colour) with the same unbreakable-role page logic, so whatever the
renderer writes typesets in any of them; only the look differs.

The theme in effect is the one picked in CV settings (``CVSettings.theme``), unless the
application's CV edits pick another (``Application.cv_overrides["theme"]``); the generated CV
records the one it was rendered with (``GeneratedCV.theme``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

THEMES_DIR = Path(__file__).parent


@dataclass(frozen=True)
class Theme:
    key: str
    """File name (without ``.tex``) and the value stored in the settings."""
    label: str
    description: str


THEMES: tuple[Theme, ...] = (
    Theme("classic", "Classic", "Navy headings and hairlines between roles; the original layout."),
    Theme("modern", "Modern", "Teal accents, a bar before each heading, employers and dates in colour."),
    Theme("elegant", "Elegant", "A serif face, a centred header and headings between fine rules, in burgundy."),
    Theme("minimal", "Minimal", "Black and grey only, spaced-out small headings, no rules."),
    Theme("compact", "Compact", "Smaller type, narrower margins and one-line role headers: fits more on a page."),
    Theme("banner", "Banner", "The name on a deep indigo band, dates in tinted tags."),
)

DEFAULT_THEME = "classic"

THEME_KEYS = frozenset(theme.key for theme in THEMES)


def check_theme(key: str | None) -> str | None:
    """``key`` when it names a theme (or is ``None``); ``ValueError`` otherwise, for the
    validators of the API's models."""
    if key is not None and key not in THEME_KEYS:
        raise ValueError(f"unknown theme {key!r}; one of: {', '.join(theme.key for theme in THEMES)}")
    return key


def resolve_theme(key: str | None) -> str:
    """``key`` when it names a theme, else the default (a theme that was removed, or none)."""
    return key if key in THEME_KEYS else DEFAULT_THEME


def load_theme(key: str | None = None) -> str:
    """The template of theme ``key`` (see :func:`resolve_theme`)."""
    return (THEMES_DIR / f"{resolve_theme(key)}.tex").read_text(encoding="utf-8")
