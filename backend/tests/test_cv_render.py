import base64
import io
import re
import shutil
import struct
import subprocess
import zlib

import pytest
from pypdf import PdfReader

from app.tasks.cv.render import (
    PLACEHOLDERS,
    collect_technologies,
    fill_template,
    load_template,
    photo_image,
    render_consent,
    render_contacts,
    render_cv,
    render_early_history,
    render_education,
    render_headline,
    render_role,
    render_roles,
    split_sentences,
    tex_escape,
)
from app.tasks.cv.themes import DEFAULT_THEME, THEMES, load_theme, resolve_theme
from app.tasks.latex import compile_latex

THEME_KEYS = [theme.key for theme in THEMES]

DETAILS = {
    "first_name": "Jane",
    "last_name": "Doe & Co",
    "email": "jane@example.com",
    "phone": "+48 600 000 000",
    "website": "https://www.janedoe.dev/",
    "github": "github.com/jane_doe",
    "linkedin": "",
    "location": "Kraków",
    "education": [
        {
            "degree": "B.Sc. Computer Science",
            "institution": "Some University",
            "date_start": "Oct 2012",
            "date_end": "May 2015",
            "note": "",
        }
    ],
    "certifications": ["AWS Cloud Technical Essentials", " "],
    "languages": [{"language": "Polish", "level": "Native"}, {"language": "", "level": "x"}],
    "consent_text": "I consent to 100% of the processing.\n\nDrugi akapit.",
}

MAIN = [
    {
        "date_start": "Jul 2024",
        "date_end": "Present",
        "employer": "VGW",
        "role": "Senior Mobile Engineer",
        "location": "Remote",
        "tech": "React Native, TypeScript",
        "context": "Built CI/CD pipelines. Reduced ANR rate from 4% to 0.45%.",
    }
]
EARLY = [
    {
        "date_start": "Jan 2015",
        "date_end": "Dec 2016",
        "employer": "Old_Corp",
        "role": "Junior Dev",
        "location": None,
        "tech": "PHP",
        "context": "Maintained a legacy shop.",
    }
]


PROMOTED = [
    {
        "date_start": "Mar 2022",
        "date_end": "Jun 2024",
        "employer": "Acme",
        "role": "Lead Engineer",
        "location": "Warsaw",
        "tech": "Kotlin",
        "context": "Led a team of five.",
        "transition": "promotion",
        "tenure": 7,
    },
    {
        "date_start": "Jan 2019",
        "date_end": "Feb 2022",
        "employer": "Acme",
        "role": "Engineer",
        "location": "Warsaw",
        "tech": "Java",
        "context": "Built the checkout.",
        "tenure": 7,
    },
]


def test_tex_escape():
    assert tex_escape("A & B 100% #1 $x$ a_b {c} ~ ^ \\") == (
        r"A \& B 100\% \#1 \$x\$ a\_b \{c\} \textasciitilde{} \textasciicircum{} "
        r"\textbackslash{}"
    )
    assert tex_escape(None) == ""


def test_split_sentences():
    assert split_sentences("One. Two! Three? four. 5th sentence.") == [
        "One.",
        "Two!",
        "Three? four.",
        "5th sentence.",
    ]
    assert split_sentences(None) == []


def test_render_role_and_early_history():
    tex = render_role(MAIN[0])
    assert tex.startswith("\\begin{cvrole}{Senior Mobile Engineer}{VGW}{Jul 2024 -- Present}{Remote}")
    assert "\\item Built CI/CD pipelines." in tex
    assert "\\item Reduced ANR rate from 4\\% to 0.45\\%." in tex
    assert "\\cvtech{React Native, TypeScript}" in tex

    early = render_early_history(EARLY)
    assert "{Additional Experience}{Various Companies}{Jan 2015 -- Dec 2016}" in early
    assert "\\textbf{Junior Dev}" in early and "Old\\_Corp" in early
    assert "Maintained a legacy shop}" in early  # trailing period stripped
    assert render_early_history([]) == ""


def test_render_role_with_list_context_and_no_tech():
    tex = render_role({**MAIN[0], "context": ["a", "b"], "tech": []})
    assert "\\item a\n  \\item b" in tex
    assert "\\cvtech" not in tex


def test_collect_technologies_dedupes_case_insensitively():
    entries = [{"tech": "React, TypeScript, react"}, {"tech": ["Jest", " typescript "]}]
    assert collect_technologies(entries) == ["React", "TypeScript", "Jest"]


def test_render_contacts_and_headline():
    contacts = render_contacts(DETAILS)
    assert "\\href{mailto:jane@example.com}{jane@example.com}" in contacts
    assert "\\href{https://www.janedoe.dev/}{janedoe.dev}" in contacts
    assert "\\href{https://github.com/jane\\_doe}{github.com/jane\\_doe}" in contacts
    assert "linkedin" not in contacts
    assert contacts.endswith("Kraków")
    assert render_contacts({}) == ""

    assert render_headline("Senior Engineer", ["React Native", "TypeScript"]) == (
        "Senior Engineer\\ \\textperiodcentered\\ \\ React Native\\ \\textperiodcentered\\ \\ TypeScript"
    )
    assert render_headline("", []) == ""


def test_render_education_variants():
    both = render_education(DETAILS["education"], DETAILS["certifications"])
    assert both.startswith("\\begin{cvsectionblock}{Education \\& Certifications}")
    assert "\\textbf{B.Sc. Computer Science} \\hfill" in both
    assert "Oct 2012 -- May 2015" in both
    assert "\\item AWS Cloud Technical Essentials" in both
    assert render_education(DETAILS["education"], []).startswith("\\begin{cvsectionblock}{Education}")
    assert render_education([], ["X"]).startswith("\\begin{cvsectionblock}{Certifications}")
    assert render_education([], []) == ""
    assert render_education([{"degree": "", "institution": ""}], []) == ""


def test_render_consent_keeps_paragraphs():
    tex = render_consent(DETAILS["consent_text"])
    assert "100\\% of the processing.\\par\\vspace{4pt}Drugi akapit." in tex
    assert render_consent("  \n ") == ""


def test_fill_template_requires_every_placeholder():
    values = {p: "" for p in PLACEHOLDERS}
    assert fill_template(" ".join(PLACEHOLDERS), values) == " " * (len(PLACEHOLDERS) - 1)
    values["__NAME__"] = "x"
    filled = fill_template(" ".join(PLACEHOLDERS) + " __NAME__", values)
    assert filled.count("x") == 2 and "__" not in filled
    with pytest.raises(ValueError, match="does not contain"):
        fill_template("__NAME__", values)
    with pytest.raises(ValueError, match="no value"):
        fill_template(" ".join(PLACEHOLDERS), {})


def _render(theme=None, main=None, photo=""):
    return render_cv(
        template=load_template(theme),
        details=DETAILS,
        headline_role="Senior React Native Engineer",
        core_technologies=["React Native", "TypeScript"],
        summary="Senior mobile engineer with 10+ years & measurable impact.",
        main=MAIN + PROMOTED if main is None else main,
        early=EARLY,
        categories=[("Mobile", ["React Native"]), ("Languages", ["TypeScript"])],
        photo=photo,
    )


def test_render_cv_fills_everything():
    tex = _render()
    assert all(p not in tex for p in PLACEHOLDERS)
    # Placeholders are only ever replaced inside the document, never in comments.
    assert "Built CI/CD pipelines" not in tex.split("\\begin{document}")[0]
    assert "\\bfseries Jane Doe \\& Co\\par" in tex
    assert "pdfauthor={Jane Doe \\& Co}" in tex
    assert "pdfsubject={Senior React Native Engineer}" in tex
    assert "10+ years \\& measurable impact." in tex
    assert "\\cvitem{Mobile}{{\\color{muted}React Native}}" in tex
    assert "\\cvitem{Polish}{{\\color{muted}Native}}" in tex
    assert "Drugi akapit." in tex


def test_render_cv_omits_empty_sections():
    tex = render_cv(
        template=load_template(),
        details={"first_name": "A", "last_name": "B"},
        headline_role="",
        core_technologies=[],
        summary="",
        main=MAIN,
        early=[],
        categories=[],
    )
    body = tex.split("\\begin{document}")[1]
    assert "cvsectionblock" not in body
    assert "cvblock}" not in body


def test_load_template_falls_back_to_the_default_theme():
    assert load_template() == load_theme(DEFAULT_THEME) == load_template("removed-theme")
    assert resolve_theme(None) == resolve_theme("nope") == DEFAULT_THEME == THEME_KEYS[0]


# What the renderer writes into a template: every theme must define all of it.
CONTRACT = (
    r"\newenvironment{cvrole}[4]",
    r"\newenvironment{cvsubrole}[2]",
    r"\newenvironment{cvsectionblock}[1]",
    r"\newenvironment{cvblock}",
    r"\newcommand{\cvsection}[1]",
    r"\newcommand{\cvtech}[1]",
    r"\newcommand{\cvitem}[2]",
    r"\definecolor{muted}",
    r"\usepackage{scrextend}",  # addmargin
    r"\usepackage[hidelinks]{hyperref}",  # \href
    r"\newenvironment{cvheader}",
    r"\usepackage{graphicx}",  # the photo
)


@pytest.mark.parametrize("theme", THEME_KEYS)
def test_every_theme_takes_the_placeholders_and_defines_the_macros(theme):
    template = load_theme(theme)
    preamble, body = template.split("\\begin{document}")
    for placeholder in PLACEHOLDERS:
        assert placeholder in (preamble if placeholder == "__PDF_SUBJECT__" else body), placeholder
    # Outside the body only the PDF metadata may hold one; never a comment.
    assert set(re.findall(r"__[A-Z_]+__", preamble)) <= {"__NAME__", "__PDF_SUBJECT__"}
    assert not any(re.search(r"__[A-Z_]+__", line) for line in template.splitlines() if line.lstrip().startswith("%"))
    for definition in CONTRACT:
        assert definition in preamble, definition
    # A role never splits across pages: typeset into a box, moved whole to the next page.
    assert preamble.count("\\ifdim\\cvroleneed>\\cvroleavail") == 2


@pytest.mark.parametrize("theme", THEME_KEYS)
def test_render_cv_fills_every_theme(theme):
    tex = _render(theme)
    assert all(p not in tex for p in PLACEHOLDERS)
    assert "Built CI/CD pipelines" not in tex.split("\\begin{document}")[0]
    assert "Jane Doe \\& Co" in tex.split("\\begin{document}")[1]


def _png(width: int = 40, height: int = 40) -> bytes:
    """A small solid-colour PNG (no image library needed)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"\x4a\x6f\xa5" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def test_photo_image_decodes_png_and_jpeg_data_urls():
    png = _png()
    assert photo_image("data:image/png;base64," + base64.b64encode(png).decode()) == ("photo.png", png)
    assert photo_image("data:image/jpeg;base64," + base64.b64encode(b"jpeg").decode()) == ("photo.jpg", b"jpeg")
    # none, a type pdflatex cannot include, or not base64
    for url in ("", None, "data:image/webp;base64,AAAA", "data:image/png;base64,***", "https://x/photo.png"):
        assert photo_image(url) is None


def test_render_cv_photo_is_a_plain_file_name_or_nothing():
    assert "\\def\\cvphotofile{photo.jpg}" in _render(photo="photo.jpg")
    assert "\\def\\cvphotofile{}" in _render()
    assert "\\def\\cvphotofile{}" in _render(photo="../x}{.jpg")


pdflatex_missing = shutil.which("pdflatex") is None


def _font_missing(theme: str) -> str | None:
    """The font package ``theme`` loads, when this TeX installation lacks it (the image ships
    every one: see the Dockerfile)."""
    package = re.search(r"\\usepackage(?:\[[^]]*\])?\{(carlito|caladea)\}", load_theme(theme)).group(1)
    found = subprocess.run(["kpsewhich", f"{package}.sty"], capture_output=True, text=True).stdout.strip()
    return None if found else package


def _compile(tmp_path, theme, tex_source):
    if pdflatex_missing:
        pytest.skip("pdflatex not installed")
    if missing := _font_missing(theme):
        pytest.skip(f"the {missing} font package is not installed")
    tex = tmp_path / "cv.tex"
    tex.write_text(tex_source, encoding="utf-8")
    result = compile_latex(str(tex), passes=1, timeout=180)
    assert "Output written" in result["log_tail"]
    log = (tmp_path / "cv.log").read_text(encoding="utf-8", errors="replace")
    assert "Overfull \\hbox" not in log
    return PdfReader(io.BytesIO((tmp_path / "cv.pdf").read_bytes()))


def _text(pdf: PdfReader) -> str:
    return " ".join(" ".join((page.extract_text() or "").split()) for page in pdf.pages)


@pytest.mark.parametrize("theme", THEME_KEYS)
def test_rendered_cv_compiles(tmp_path, theme):
    pdf = _compile(tmp_path, theme, _render(theme))
    text = _text(pdf)
    # Selectable text in reading order, as an applicant tracking system reads it.
    for expected in (
        "Jane Doe & Co",
        "Senior React Native Engineer",
        "jane@example.com",
        "Lead Engineer",
        "Additional Experience",
        "Reduced ANR rate from 4% to 0.45%.",
        "AWS Cloud Technical Essentials",
        "Drugi akapit.",
    ):
        assert expected in text, expected
    assert text.index("Senior Mobile Engineer") < text.index("Lead Engineer") < text.index("Junior Dev")
    assert pdf.metadata.author == "Jane Doe & Co"


@pytest.mark.parametrize("theme", THEME_KEYS)
def test_rendered_cv_with_photo_compiles(tmp_path, theme):
    (tmp_path / "photo.png").write_bytes(_png())
    pdf = _compile(tmp_path, theme, _render(theme, photo="photo.png"))
    assert len(pdf.pages[0].images) == 1
    text = _text(pdf)
    assert text.index("Jane Doe & Co") < text.index("Senior React Native Engineer") < text.index("jane@example.com")


@pytest.mark.parametrize("theme", THEME_KEYS)
def test_long_cv_breaks_pages_between_roles(tmp_path, theme):
    roles = [
        {
            **MAIN[0],
            "role": f"Engineer {i:02d}",
            "context": " ".join(f"Delivered outcome {i}.{n} for the team." for n in range(5)),
        }
        for i in range(14)
    ]
    pdf = _compile(tmp_path, theme, _render(theme, main=roles))
    assert len(pdf.pages) > 1
    for page in pdf.pages:
        text = " ".join((page.extract_text() or "").split())
        # every role on a page is there whole: its header with all of its bullets
        for i in {int(n) for n in re.findall(r"Engineer (\d\d)\b", text)}:
            assert all(f"Delivered outcome {i}.{n} " in text for n in range(5)), (theme, i)


def test_roles_of_one_tenure_share_an_employer_block():
    tex = render_roles(MAIN + PROMOTED, [])
    assert tex.count("\\begin{cvrole}") == 2
    assert "\\begin{cvrole}{Lead Engineer}{Acme}{Mar 2022 -- Jun 2024}{Warsaw}" in tex
    assert "\\begin{cvsubrole}{Engineer}{Jan 2019 -- Feb 2022}\n  \\item Built the checkout.\n  \\cvtech{Java}" in tex
    # the sub-role follows its employer block directly
    assert tex.index("\\end{cvrole}\n\\begin{cvsubrole}") > tex.index("Lead Engineer")


def test_early_roles_of_one_tenure_share_a_line():
    early = [{**e, "context": "Did things."} for e in PROMOTED] + EARLY
    tex = render_early_history(early)
    assert "\\textbf{Engineer $\\rightarrow$ Lead Engineer}, {\\small {\\color{muted}Acme (Jan 2019 -- Jun 2024)}" in tex
    assert "Did things; Did things}" in tex
    assert tex.count("\\item") == 2
