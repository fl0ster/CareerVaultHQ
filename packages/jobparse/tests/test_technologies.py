"""``extract_technologies`` (grounding, dedupe) and ``technology_key``."""

import pytest

from pica_jobparse.enrich import llm as calls
from pica_jobparse.enrich.technologies import extract_technologies
from pica_jobparse.text.technologies import dedupe_technologies, technology_key

TEXT = (
    "We are looking for a Backend Developer. Requirements: Python 3.11, Django, "
    "PostgreSQL (Postgres 15), Docker, k8s. Nice to have: React.js, AWS. "
    "Experience with Google products is a plus. Agile/Scrum."
)


def _t(name, evidence):
    return {"name": name, "evidence": evidence}


def test_grounded_technologies_are_kept_and_deduplicated(llm):
    llm.reply = {
        "skills": [
            _t("Python", "Python 3.11"),
            _t("Django", "Django,"),
            _t("PostgreSQL", "PostgreSQL"),
            _t("PostgreSQL", "Postgres 15"),  # duplicate -> dropped
            _t("Docker", "Docker"),
            _t("k8s", "Docker, k8s."),
            _t("React.js", "React.js"),
            _t("ReactJS", "React.js"),  # same key -> dropped
            _t("AWS", "AWS"),
        ]
    }
    result = extract_technologies(llm, TEXT)
    assert [t["key"] for t in result] == ["python", "django", "postgresql", "docker", "k8s", "react", "aws"]
    assert result[0] == {"name": "Python", "key": "python"}
    assert llm.calls == [("chat", calls.PARSE_TECHNOLOGIES, False)]


def test_hallucinated_technologies_are_dropped(llm):
    llm.reply = {
        "skills": [
            _t("JavaScript", "React.js"),  # inferred, not named in evidence
            _t("Redis", "Redis"),  # evidence not in text
            _t("Go", "Google products"),  # not a whole word
            _t("Kubernetes", "k8s"),  # renamed: not literally in the evidence
            _t("Flask", "Django"),  # evidence names another technology
            {"name": "Docker"},  # no evidence
            "Docker",
        ]
    }
    assert extract_technologies(llm, TEXT) == []


def test_skills_outside_tech(llm):
    text = (
        "Accountant. You know IFRS/GAAP, month-end closing, ISO 9001 and ISO 27001, and "
        "preparation of consolidated annual financial statements in Excel."
    )
    llm.reply = {
        "skills": [
            _t("GAAP", "IFRS/GAAP"),
            _t("month-end closing", "month-end closing"),
            _t("ISO 9001", "ISO 9001 and ISO 27001"),
            _t("ISO 27001", "ISO 9001 and ISO 27001"),
            _t("consolidated annual financial statements in Excel", "consolidated annual financial statements in Excel"),
            _t("bookkeeping", "Accountant"),  # inferred, not named
            _t("SAP", "SAP"),  # not in the text
        ]
    }
    assert [t["name"] for t in extract_technologies(llm, text)] == [
        "GAAP",
        "month-end closing",
        "ISO 9001",
        "ISO 27001",
        "consolidated annual financial statements in Excel",
    ]


def test_fenced_and_broken_replies(llm):
    llm.reply = '```json\n{"skills": [{"name": "AWS", "evidence": "AWS"}]}\n```'
    assert extract_technologies(llm, TEXT) == [{"name": "AWS", "key": "aws"}]
    llm.reply = "not json"
    assert extract_technologies(llm, TEXT) == []


def test_empty_text_skips_the_call(llm):
    assert extract_technologies(llm, "  ") == []
    assert extract_technologies(llm, None) == []
    assert llm.calls == []


@pytest.mark.parametrize(
    ("spelling", "key"),
    [
        ("ReactJS", "react"),
        ("React.js", "react"),
        ("react-js", "react"),
        ("Postgres", "postgres"),
        ("PostgreSQL 15", "postgresql"),
        ("Java 17", "java"),
        ("Python 3.11", "python"),
        ("K8s", "k8s"),
        ("C++", "c++"),
        ("S3", "s3"),
        ("EC2", "ec2"),
        ("C#", "c#"),
        (".NET", "net"),
        ("Next.js", "next"),
        (" Node JS ", "node"),
        ("ISO 9001", "iso9001"),
        ("ISO/IEC 27001", "isoiec27001"),
        ("Isotope 4", "isotope"),
    ],
)
def test_technology_key(spelling, key):
    assert technology_key(spelling) == key


def test_dedupe_technologies_keeps_first_spelling():
    assert dedupe_technologies(["React.js", " ReactJS ", "Go", "", "go"]) == [
        {"name": "React.js", "key": "react"},
        {"name": "Go", "key": "go"},
    ]
