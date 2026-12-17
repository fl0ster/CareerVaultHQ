"""Role category: our own coarse catalogue of jobs, the same for every job board.

Every posting gets exactly one of ``ROLE_CATEGORIES``. Boards categorise jobs their own way
(``"Grafika i animacja"``, ``"IT - Rozwój oprogramowania"``, ``"Backend"``, ...), so a
source never picks one of ours: its optional ``parse_board_category(html)`` hook returns
the board's own label, and ``role_category_for`` always translates it here:

1. the source's ``ROLE_CATEGORY_ALIASES`` (exact board label -> category), for labels whose
   wording would mislead the keyword rules,
2. the keyword rules on the board label,
3. the keyword rules on the job title (descriptions are too noisy to classify),
4. ``"other"``.

The rules are ordered so the more specific wins: "Data Engineer" is ``data``, "QA Engineer"
``qa``, "Sound Designer" ``creative``, "Marketing Manager" ``marketing``, "Graphics
Programmer" ``engineering``. Text is compared lowercased and without accents, so the
patterns below are plain ASCII (Polish and English).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

ENGINEERING = "engineering"
DATA = "data"
INFRASTRUCTURE = "infrastructure"
QA = "qa"
DESIGN = "design"
CREATIVE = "creative"
MANAGEMENT = "management"
MARKETING = "marketing"
SALES = "sales"
SUPPORT = "support"
HR = "hr"
FINANCE = "finance"
OPERATIONS = "operations"
OTHER = "other"

ROLE_CATEGORIES = (
    ENGINEERING,
    DATA,
    INFRASTRUCTURE,
    QA,
    DESIGN,
    CREATIVE,
    MANAGEMENT,
    MARKETING,
    SALES,
    SUPPORT,
    HR,
    FINANCE,
    OPERATIONS,
    OTHER,
)

LABELS = {
    ENGINEERING: "Software engineering",
    DATA: "Data & AI",
    INFRASTRUCTURE: "Infrastructure & security",
    QA: "Quality assurance & testing",
    DESIGN: "Design (UX/UI, product, game)",
    CREATIVE: "Art, animation & audio",
    MANAGEMENT: "Product & project management",
    MARKETING: "Marketing & content",
    SALES: "Sales & business development",
    SUPPORT: "Customer support",
    HR: "HR & recruitment",
    FINANCE: "Finance & accounting",
    OPERATIONS: "Operations, admin & legal",
    OTHER: "Other",
}


def _rule(category: str, *patterns: str) -> tuple[str, re.Pattern[str]]:
    return category, re.compile("|".join(f"(?:{p})" for p in patterns))


_RULES = (
    _rule(INFRASTRUCTURE, r"\bsecurity\b", r"\bcyber", r"pentest", r"penetration", r"\bsoc\b", r"bezpieczenstw"),
    _rule(QA, r"\bqa\b", r"\bqc\b", r"\btest", r"quality assurance", r"\bsdet\b"),
    _rule(
        DATA,
        r"\bdata\b",
        r"\bdanych\b",
        r"\bbi\b",
        r"business intelligence",
        r"machine learning",
        r"\bml\b",
        r"\bai (engineer|research|scien)",
        r"\betl\b",
        r"\bllm",
        r"deep learning",
        r"computer vision",
        r"\bnlp\b",
        r"statisti",
        r"statysty",
        r"\bdba\b",
        r"database",
        r"analytics",
    ),
    _rule(SALES, r"business develop", r"sales develop", r"\b[bs]dr\b"),
    _rule(
        ENGINEERING,
        r"programmer",
        r"programist",
        r"\bdeveloper",
        r"\bdeweloper",
        r"\bdev\b",
        r"software engineer",
        r"inzynier oprogramowania",
        r"\bcoder\b",
        r"tech(nical)? lead",
    ),
    _rule(
        INFRASTRUCTURE,
        r"devops",
        r"\bsre\b",
        r"site reliability",
        r"sysadmin",
        r"system(s)? admin",
        r"administrator (system|sieci|it\b)",
        r"network engineer",
        r"\bcloud\b",
        r"platform engineer",
        r"infrastruct",
        r"infrastruktur",
        r"kubernetes",
    ),
    _rule(
        CREATIVE,
        r"artist",
        r"\bart\b",
        r"grafik",
        r"graphic",
        r"illustrat",
        r"ilustrat",
        r"animat",
        r"animac",
        r"\b[23]d\b",
        r"\bvfx\b",
        r"cinematic",
        r"modell?er",
        r"textur",
        r"rigg",
        r"sound",
        r"audio",
        r"dzwiek",
        r"composer",
        r"kompozytor",
        r"music",
        r"muzy",
        r"video",
        r"\bfilm",
        r"montaz",
        r"photograph",
        r"fotograf",
        r"motion design",
    ),
    _rule(DESIGN, r"design", r"projektant", r"\bux\b", r"\bui\b", r"user experience"),
    _rule(
        MARKETING,
        r"marketing",
        r"\bseo\b",
        r"\bsem\b",
        r"\bppc\b",
        r"social media",
        r"content",
        r"copywrit",
        r"\bpr\b",
        r"public relations",
        r"\bbrand",
        r"\bgrowth\b",
        r"community manager",
        r"influencer",
    ),
    _rule(
        SALES,
        r"\bsales\b",
        r"sprzedaz",
        r"sprzedawc",
        r"handlow",
        r"account (manager|executive)",
        r"key account",
        r"e-?commerce",
        r"przedstawiciel",
    ),
    _rule(
        SUPPORT,
        r"support",
        r"help ?desk",
        r"customer (service|success|care)",
        r"obslug",
        r"call ?center",
        r"wsparci",
    ),
    _rule(HR, r"\bhr\b", r"human resources", r"recruit", r"rekrut", r"talent", r"people (partner|operations)", r"kadr"),
    _rule(
        FINANCE,
        r"financ",
        r"finans",
        r"accountant",
        r"accounting",
        r"ksiegow",
        r"controll",
        r"kontroling",
        r"\baudit",
        r"\baudyt",
        r"\btax\b",
        r"podatk",
        r"payroll",
        r"treasury",
    ),
    _rule(
        OPERATIONS,
        r"operations",
        r"administrac",
        r"office",
        r"\bbiur",
        r"asystent",
        r"assistant",
        r"logisty",
        r"logistic",
        r"supply chain",
        r"magazyn",
        r"warehouse",
        r"procurement",
        r"zakup",
        r"\blegal\b",
        r"prawn",
        r"lawyer",
        r"radca",
        r"adwokat",
        r"compliance",
        r"recepcj",
        r"reception",
    ),
    _rule(
        MANAGEMENT,
        r"manager",
        r"menedzer",
        r"menadzer",
        r"kierownik",
        r"zarzadz",
        r"product owner",
        r"producer",
        r"producent",
        r"scrum master",
        r"agile coach",
        r"director",
        r"dyrektor",
        r"head of",
        r"\bc[eft]o\b",
        r"koordynator",
        r"coordinator",
        r"business analy",
        r"analityk biznes",
        r"team lead",
    ),
    _rule(
        ENGINEERING,
        r"engineer",
        r"inzynier",
        r"programowan",
        r"software",
        r"oprogramowani",
        r"back-?end",
        r"front-?end",
        r"full-?stack",
        r"\bmobile\b",
        r"\bios\b",
        r"android",
        r"embedded",
        r"gameplay",
        r"\bunity\b",
        r"unreal",
        r"\bjava\b",
        r"python",
        r"\.net\b",
        r"c\+\+",
        r"c#",
        r"javascript",
        r"typescript",
        r"\breact\b",
        r"\bphp\b",
        r"golang",
        r"\brust\b",
        r"architect",
        r"\bit\b",
    ),
)


def normalize_label(text: str | None) -> str:
    """``text`` as compared by the rules and aliases: lowercased, accents (and ``ł``)
    stripped, whitespace collapsed."""
    text = (text or "").casefold().replace("ł", "l")
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip()


def role_category_from_text(text: str | None) -> str | None:
    """The category a board label or a job title names; ``None`` when no rule matches."""
    text = normalize_label(text)
    if not text:
        return None
    for category, pattern in _RULES:
        if pattern.search(text):
            return category
    return None


def role_category_for(
    board_label: str | None,
    title: str | None,
    aliases: Mapping[str, str] | None = None,
) -> str:
    """Translate a job into one of ``ROLE_CATEGORIES`` (never ``None``): the source's
    ``aliases`` for the board label, else the rules on the board label, else on the title,
    else ``"other"``. An alias to an unknown category is ignored."""
    label = normalize_label(board_label)
    if label and aliases:
        normalized = {normalize_label(key): value for key, value in aliases.items()}
        if normalized.get(label) in ROLE_CATEGORIES:
            return normalized[label]
    return role_category_from_text(label) or role_category_from_text(title) or OTHER


def board_category_from_jobposting(ld: dict | None) -> str:
    """The board's own category in a schema.org ``JobPosting`` (``occupationalCategory``,
    else ``industry``), as text; ``""`` when it states none. Not yet translated."""
    for key in ("occupationalCategory", "industry"):
        value = (ld or {}).get(key)
        values = value if isinstance(value, list) else [value]
        names = [v.get("name") if isinstance(v, dict) else v for v in values]
        text = ", ".join(n.strip() for n in names if isinstance(n, str) and n.strip())
        if text:
            return text
    return ""
