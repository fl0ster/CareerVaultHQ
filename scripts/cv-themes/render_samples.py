"""Render the sample CV in every theme (``backend/app/tasks/cv/themes``) and compile it.

    cd backend && uv run python ../scripts/cv-themes/render_samples.py OUT_DIR [--previews]

Writes ``OUT_DIR/<theme>/cv.tex`` and ``cv.pdf`` per theme. With ``--previews`` it also
regenerates the first-page thumbnails the CV settings page shows
(``frontend/src/cv-settings/themes/<theme>.jpg``; needs macOS ``sips``).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from app.tasks.cv.render import render_cv
from app.tasks.cv.themes import THEMES, load_theme
from app.tasks.latex import compile_latex

REPO = Path(__file__).resolve().parents[2]
PREVIEWS = REPO / "frontend/src/cv-settings/themes"
PREVIEW_WIDTH = 480

DETAILS = {
    "first_name": "Alex",
    "last_name": "Morgan",
    "email": "alex.morgan@example.com",
    "phone": "+44 7700 900123",
    "website": "alexmorgan.dev",
    "github": "github.com/alexmorgan",
    "linkedin": "linkedin.com/in/alexmorgan",
    "location": "Manchester, UK",
    "education": [
        {
            "degree": "M.Sc. Computer Science",
            "institution": "University of Leeds",
            "date_start": "2010",
            "date_end": "2012",
            "note": "Thesis: event sourcing for distributed ledgers",
        }
    ],
    "certifications": ["AWS Certified Solutions Architect -- Associate"],
    "languages": [{"language": "English", "level": "Native"}, {"language": "Spanish", "level": "B2"}],
    "consent_text": (
        "I consent to the processing of my personal data for recruitment purposes in accordance with GDPR "
        "(Regulation (EU) 2016/679)."
    ),
}

MAIN = [
    {
        "date_start": "Mar 2022",
        "date_end": "Present",
        "employer": "Northwind Payments",
        "role": "Staff Backend Engineer",
        "location": "Remote",
        "tech": "Python, FastAPI, PostgreSQL, Kafka, AWS",
        "context": (
            "Led the redesign of the settlement platform that moves 2B GBP a month, cutting reconciliation "
            "time from hours to minutes. Introduced contract testing across 14 services. Mentored six engineers."
        ),
        "tenure": 1,
    },
    {
        "date_start": "Jan 2020",
        "date_end": "Feb 2022",
        "employer": "Northwind Payments",
        "role": "Senior Backend Engineer",
        "location": "Remote",
        "tech": "Python, Django, Redis",
        "context": "Built the fraud scoring API serving 3k requests per second. Halved p99 latency.",
        "tenure": 1,
    },
    {
        "date_start": "Jun 2016",
        "date_end": "Dec 2019",
        "employer": "Contoso Health",
        "role": "Backend Engineer",
        "location": "Leeds, UK",
        "tech": "Java, Spring Boot, MySQL, Docker",
        "context": (
            "Shipped the patient-booking service used by 120 clinics. Migrated batch jobs to Kubernetes. "
            "Owned the on-call rotation for the scheduling domain."
        ),
    },
]
EARLY = [
    {
        "date_start": "Sep 2012",
        "date_end": "May 2016",
        "employer": "Fabrikam",
        "role": "Software Developer",
        "location": None,
        "tech": "PHP",
        "context": "Maintained the e-commerce storefront and its payment integrations.",
    }
]
CATEGORIES = [
    ("Languages", ["Python", "Java", "SQL"]),
    ("Frameworks", ["FastAPI", "Django", "Spring Boot"]),
    ("Data & infra", ["PostgreSQL", "Kafka", "Redis", "AWS", "Docker", "Kubernetes"]),
]


def render(theme: str) -> str:
    return render_cv(
        template=load_theme(theme),
        details=DETAILS,
        headline_role="Staff Backend Engineer",
        core_technologies=["Python", "PostgreSQL"],
        summary=(
            "Backend engineer with 12 years of building payment and healthcare platforms. Turns slow, fragile "
            "systems into fast, observable ones and grows the engineers around them."
        ),
        main=MAIN,
        early=EARLY,
        categories=CATEGORIES,
    )


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    previews = "--previews" in sys.argv[2:]
    for theme in THEMES:
        folder = out / theme.key
        folder.mkdir(parents=True, exist_ok=True)
        tex = folder / "cv.tex"
        tex.write_text(render(theme.key), encoding="utf-8")
        result = compile_latex(str(tex), passes=1)
        print(f"{theme.key}: {result['pdf']}")
        if previews:
            PREVIEWS.mkdir(parents=True, exist_ok=True)
            png = folder / "preview.png"
            jpg = PREVIEWS / f"{theme.key}.jpg"
            for args in (
                ["-s", "format", "png", result["pdf"], "--out", str(png)],
                ["--resampleWidth", str(PREVIEW_WIDTH), str(png)],
                ["-s", "format", "jpeg", "-s", "formatOptions", "80", str(png), "--out", str(jpg)],
            ):
                subprocess.run(["sips", *args], check=True, capture_output=True)


if __name__ == "__main__":
    main()
