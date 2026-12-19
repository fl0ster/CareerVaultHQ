"""Prep sheets for planned interview rounds, as a background (RQ) job.

Only a planned round whose kind (``ApplicationEvent.title``, "Technical", "HR screening", ...) is
set gets one. It is made by itself, once: :func:`enqueue_upcoming_prep` runs after every change that
can make a round the next one to be held, and the Prepare view asks for a round that has none when it
is opened (``POST /api/applications/{id}/events/{event_id}/prep-sheet?if_missing=true``). A sheet that
exists, whatever its state, is only ever replaced when the user asks (the same ``POST`` without
``if_missing``), however the round changed since. :func:`enqueue_prep_sheet` marks the round's
``prep_sheet`` ``queued`` and puts :func:`prepare_interview` on the queue. The task gives the chat
model:

* the round type, with the focus of its family (:func:`round_family`: an HR/culture screen, a
  technical round or a hiring-manager round each get other questions; any other kind is passed
  on as written);
* the CV sent for the job (:func:`cv_points`): its summary and the sentences of its main roles,
  numbered, so the sheet has one "they'll probe this line" question per point;
* the work history and the journal notes (:func:`journal_notes`), each note with its id;
* the job posting.

It answers with a brief (what the round will centre on), probes (one per CV point), gaps (what the
posting asks for that the record does not cover, and how to answer honestly without claiming it),
likely questions whose answers cite journal notes (or say ``[your example]`` where the notes have
nothing) and three questions to ask the interviewers. Each says what it is based on, and that is
checked: citations of notes or CV lines that were not given are dropped, and so are quotes that are
not in the posting (:func:`_quote`), so a sheet never points to something that does not exist.

A second, short call then reads the finished sheet against the posting and the record, and adds the one
thing most likely to cost the candidate this round ("Watch out for", :func:`add_watch_out`). It may fail
without failing the sheet. A sheet without it (that, or one made before sheets had it) gets only that
part, once, when its Prepare view is opened (``?if_missing=true``, :func:`lacks_watch_out`).

The sheet is stored as Markdown (:func:`render`), its citations linking to the note in its position's
journal (``#/employment/<position>/<note>``). The Prepare view reads that Markdown back into its
sections (``frontend/src/interviews/prepSheetModel.ts``), so change the two together, and keep sheets
made in earlier formats readable: they are never made again by themselves. Along with it goes a hash
of each record it was made from (``basis``), so :func:`prep_changes` can tell when one changed and
making the sheet again is worth offering.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job as RqJob
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import llm_calls
from app.config import Settings, get_settings
from app.db import session_factory
from app.models import Application, ApplicationEvent, GeneratedCV, WorkHistoryEntry, WorkJournalEntry
from app.queue import get_queue
from app.services.applications import FINAL_STATUSES, INTERVIEW_STATUS
from app.services.candidate_profile import _work_history_payload, started_positions, work_history_id
from app.services.llm_access import llm_available
from app.services.openrouter import OpenRouterError, OpenRouterService

log = logging.getLogger(__name__)

QUEUED = "queued"
DONE = "done"
FAILED = "failed"

PREP_TIMEOUT = 300
"""RQ ``job_timeout`` (seconds): two chat calls, the second a short one."""
MAX_DESCRIPTION_CHARS = 12_000
"""Longer job descriptions are cut: the requirements are almost always near the top."""
MAX_CV_POINTS = 10
MAX_POINTS_PER_ROLE = 3
MAX_NOTES_PER_ROLE = 30
MAX_NOTES = 120
MAX_NOTE_CHARS = 500
MAX_GAPS = 6
MAX_LIKELY = 8
ASK_THEM = 3
MAX_TEXT_CHARS = 600
"""One question or answer of the reply; longer ones are cut."""
MIN_QUOTE_CHARS = 3
"""Shorter "quotes" of the posting prove nothing (``_quote``)."""
YOUR_EXAMPLE = "[your example]"
"""Put where the candidate has to add a story of their own: the journal holds none."""

HR = "hr"
TECHNICAL = "technical"
MANAGER = "manager"

FAMILIES: dict[str, tuple[frozenset[str], str]] = {
    # Checked in this order: "Culture match with the team" is an HR round, "Tech lead" technical.
    HR: (
        frozenset(
            "hr recruiter recruitment screen screening culture cultural intro introductory phone values people "
            "talent".split()
        ),
        "This is an HR / culture screen: expect motivation (why this company, why this role, why now), the career "
        "story and reasons for moving, working style, values, collaboration and conflict, salary expectations, "
        "notice period and availability. Keep technical depth light and the answers short and personal.",
    ),
    TECHNICAL: (
        frozenset(
            "technical tech coding code design architecture assignment homework task pairing pair algorithm "
            "algorithms whiteboard engineering devops case practical skills".split()
        ),
        "This is a technical round on the professional skills of the role: expect depth on the skills, tools and "
        "methods on the CV, decisions and their trade-offs, problems and how they were solved, the quality of the "
        "work, and how the candidate would approach tasks from the posting. For a software role that includes system "
        "design, debugging and incidents, testing and code quality; ask about code only for such roles. "
        "Expect follow-up 'why' and 'what would you do differently' questions.",
    ),
    MANAGER: (
        frozenset(
            "manager management final team lead leader director cto ceo coo founder executive head vp behavioral "
            "behavioural onsite".split()
        ),
        "This is a hiring-manager round: expect scope and ownership, impact and measurable results, prioritisation, "
        "working with stakeholders, leading or mentoring, handling failure and disagreement, and how the candidate "
        "would approach their first months in the role.",
    ),
}


def round_family(round_type: str) -> str | None:
    """``hr`` / ``technical`` / ``manager`` for a round kind like "HR screening", "Live coding"
    or "Hiring manager"; ``None`` for one that fits none (passed to the model as written)."""
    words = set(re.findall(r"[a-z0-9]+", round_type.casefold()))
    return next((family for family, (keywords, _) in FAMILIES.items() if words & keywords), None)


def round_focus(round_type: str) -> str:
    family = round_family(round_type)
    if family is None:
        return f'This is a "{round_type}" round: pick the questions such a round usually asks.'
    return FAMILIES[family][1]


# --------------------------------------------------------------------------- inputs


@dataclass(frozen=True, slots=True)
class CvPoint:
    where: str
    """"Summary", or the role ("Backend developer at Acme")."""
    text: str


@dataclass(frozen=True, slots=True)
class Note:
    id: int
    work_history_id: int
    logged_on: date
    employer: str
    role: str
    body: str

    @property
    def label(self) -> str:
        return f"{self.logged_on.day} {self.logged_on:%b %Y} · {self.employer}"

    @property
    def href(self) -> str:
        return f"#/employment/{self.work_history_id}/{self.id}"


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")


def _sentences(text: str | None) -> list[str]:
    """The lines of a CV context, split into sentences (each one achievement, see
    ``cv.prompts.CONTEXT_SYSTEM_PROMPT``), bullets stripped, fragments left out."""
    out = []
    for line in (text or "").splitlines():
        for part in _SENTENCE_END.split(line.strip().lstrip("-•*· ").strip()):
            if len(part.strip()) >= 15:
                out.append(" ".join(part.split()))
    return out


def _main_entries(session: Session, cv: GeneratedCV) -> list[dict]:
    """The roles ``cv`` lists in full, as printed: the pipeline's, or for a CV made from the
    user's edits (``base_cv_id``) the base CV's with the edits applied (see
    ``app.tasks.cv.generate.apply_overrides``)."""
    if cv.pipeline:
        return list(cv.pipeline.get("main") or [])
    base = session.get(GeneratedCV, cv.base_cv_id) if cv.base_cv_id is not None else None
    if base is None or not base.pipeline:
        return []
    overrides = cv.overrides or {}
    placements = {str(k): v for k, v in (overrides.get("roles") or {}).items()}
    contexts = {str(k): v for k, v in (overrides.get("contexts") or {}).items() if v}
    tailored = {str(k): v or {} for k, v in (overrides.get("tailored") or {}).items()}
    main = []
    for was in ("main", "early"):
        for entry in base.pipeline.get(was) or []:
            role_id = str(entry["id"]) if entry.get("id") is not None else None
            if (placements.get(role_id, was) if role_id else was) != "main":
                continue
            entry = dict(entry)
            if role_id in contexts:
                entry["context"] = contexts[role_id]
            elif was != "main":
                made = tailored.get(role_id, {}).get("main") or {}
                done = made.get("status", "done") == "done"
                entry["context"] = (done and made.get("context")) or entry.get("original_context") or entry.get("context")
            main.append(entry)
    return main


def cv_points(session: Session, application: Application) -> list[CvPoint]:
    """The main points of the CV sent for ``application``: its summary, then up to
    ``MAX_POINTS_PER_ROLE`` sentences of each main role, newest first, ``MAX_CV_POINTS`` in all.
    Empty without a finished CV."""
    cv = application.generated_cv
    if cv is None or cv.status != GeneratedCV.STATUS_FINISHED:
        return []
    points = [CvPoint("Summary", " ".join(cv.summary.split()))] if (cv.summary or "").strip() else []
    for entry in _main_entries(session, cv):
        where = " at ".join(p for p in (entry.get("role"), entry.get("employer")) if p) or "A role"
        points += [CvPoint(where, s) for s in _sentences(entry.get("context"))[:MAX_POINTS_PER_ROLE]]
    return points[:MAX_CV_POINTS]


def journal_notes(session: Session) -> list[Note]:
    """The latest journal notes of every position that started, newest position first:
    ``MAX_NOTES_PER_ROLE`` each, ``MAX_NOTES`` in all, every note cut to ``MAX_NOTE_CHARS``."""
    positions = session.scalars(
        select(WorkHistoryEntry)
        .where(WorkHistoryEntry.kind == WorkHistoryEntry.KIND_JOB, WorkHistoryEntry.date_start <= date.today())
        .order_by(WorkHistoryEntry.date_start.desc(), WorkHistoryEntry.id.desc())
    ).all()
    notes: list[Note] = []
    for position in positions:
        rows = session.scalars(
            select(WorkJournalEntry)
            .where(WorkJournalEntry.work_history_id == position.id)
            .order_by(WorkJournalEntry.logged_on.desc(), WorkJournalEntry.id.desc())
            .limit(MAX_NOTES_PER_ROLE)
        ).all()
        for row in rows:
            body = " ".join(row.body.split())
            if body:
                notes.append(
                    Note(row.id, position.id, row.logged_on, position.employer, position.role, body[:MAX_NOTE_CHARS])
                )
    return notes[:MAX_NOTES]


# --------------------------------------------------------------------------- what a sheet was made from


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def journal_id(notes: list[Note]) -> str:
    """Hash of the journal notes a sheet is made from. Without their ids, which an import changes."""
    return _hash([[n.logged_on.isoformat(), n.role, n.employer, n.body] for n in notes])


def _cv_id(points: list[CvPoint]) -> str:
    return _hash([[p.where, p.text] for p in points])


def _posting_id(application: Application) -> str:
    return _hash([application.job_parse_result.title, posting_text(application)])


def prep_changes(
    session: Session,
    application: Application,
    event: ApplicationEvent,
    history_id: str | None,
    current_journal_id: Callable[[], str],
) -> list[str]:
    """What changed since the sheet of ``event`` was made: ``round`` (its type), ``cv``,
    ``posting``, ``history`` or ``journal``; ``unknown`` alone for a sheet made before that was
    recorded. Empty while the sheet is up to date, and whenever making it again is not an option
    (no sheet, a held round, a closed application). ``history_id`` is the current
    ``work_history_id``; the journal's hash is only asked for when needed."""
    sheet = event.prep_sheet or {}
    current = application.current_event
    if not sheet.get("text") or not event.planned or (current is not None and current.status.key in FINAL_STATUSES):
        return []
    round_type = (event.title or "").strip()
    changes = ["round"] if round_type and round_type != sheet.get("round_type") else []
    basis = sheet.get("basis")
    if not basis:
        return changes or ["unknown"]
    # A CV that is being made again (or failed) has no points: nothing to make a better sheet from.
    points = cv_points(session, application)
    if points and _cv_id(points) != basis["cv"]:
        changes.append("cv")
    if _posting_id(application) != basis["posting"]:
        changes.append("posting")
    if history_id != basis["history"]:
        changes.append("history")
    if current_journal_id() != basis["journal"]:
        changes.append("journal")
    return changes


# --------------------------------------------------------------------------- prompt and reply


SYSTEM = (
    "You are an interview coach. You prepare a candidate for one specific interview round using only what their "
    "own records show: the CV they sent, their work history and their journal notes are the only source of truth "
    "about them. Never invent experience, skills, numbers, employers or stories that these do not contain, "
    "even when the job asks for them; where the records have nothing, say so instead of making it up. Answer with "
    "a single JSON object and nothing else."
)
PROMPT = """\
Prepare the candidate for their next interview round.

Round type: {round_type}
{focus}

Answer with a JSON object {{"brief": ..., "probes": [...], "gaps": [...], "likely": [...], "ask_them": [...]}} where
- "brief" is one or two sentences to the candidate ("you", under 35 words): what this round will centre on given
  this job and this CV.
- "probes" has one object {{"point": <number>, "question": ..., "key": ..., "answer": ..., "journal": [<note ids>]}}
  for every numbered line of the CV below: the question an interviewer in this round is most likely to ask to probe
  that line, and a short answer outline in the candidate's voice ("I ...") built from the work history and the
  journal notes that back the line (cite their ids in "journal"). An empty list when there is no CV.
- "gaps" has up to 5 objects {{"requirement": ..., "answer": ..., "posting": ...}}, one per important thing the job
  asks for that neither the work history nor the journal notes cover. "requirement" names it in a few words.
  "answer" is how to answer honestly when asked about it: never claim the experience; name the closest real
  experience, if there is any, and how the candidate would close the gap. An empty list when nothing important is
  missing.
- "likely" has 5 to 7 objects {{"question": ..., "key": ..., "answer": ..., "journal": [<note ids>], "posting": ...,
  "point": <number or null>}}: the questions most likely in this round for this job, other than the probes, each with
  a short answer outline in the candidate's voice. Cite in "journal" the ids of the notes the answer draws on. When
  no note gives a real example, cite none and write the literal text "{your_example}" where the candidate must add a
  story of their own. "point" is the number of the CV line the question or answer draws on, null when none does.
- "ask_them" has exactly 3 objects {{"question": ..., "posting": ...}}: questions the candidate should ask the
  interviewers in this round, specific to this job and company.
In all of them
- "key" is the one point the answer has to land, as a cue to the candidate in at most 12 words ("Lead with ...").
- "posting" is the passage of the job description that makes the item relevant: at most 20 words copied word for
  word, without changes or omissions. Use "" when no passage does; never write one yourself.
Cite only note ids and CV line numbers listed below. Keep every answer under 60 words. Plain text inside the
strings, no markdown.

CV the candidate sent for this job (numbered lines):
{cv}

Candidate's work history (newest first; an entry with a "kind" of "education" or "certificate" is a degree,
course or certificate, not a position: it shows knowledge, not work experience):
{work_history}

Journal notes (the candidate's own notes on what they did, newest first, as "[id] date, role at employer: note"):
{notes}

Job: {title}
Company: {company}
Skills: {technologies}
Job description:
{description}
"""


def build_prompt(
    application: Application, round_type: str, points: list[CvPoint], work_history: list[dict], notes: list[Note]
) -> str:
    parsed = application.job_parse_result
    technologies = ", ".join(t.get("name", "") for t in parsed.technologies or [] if t.get("name"))
    cv = "\n".join(f"{i}. ({p.where}) {p.text}" for i, p in enumerate(points, 1))
    note_lines = "\n".join(f"[{n.id}] {n.logged_on.isoformat()}, {n.role} at {n.employer}: {n.body}" for n in notes)
    return PROMPT.format(
        round_type=round_type,
        focus=round_focus(round_type),
        your_example=YOUR_EXAMPLE,
        cv=cv or "(no CV was generated for this application)",
        work_history=json.dumps(work_history, indent=2, ensure_ascii=False),
        notes=note_lines or "(no journal notes)",
        title=parsed.title or "(unknown)",
        company=parsed.company.name if parsed.company is not None else "(unknown)",
        technologies=technologies or "(not listed)",
        description=posting_text(application) or "(no description)",
    )


def _strip_fences(text: str) -> str:
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())


def _text(value: Any) -> str:
    """A reply string on one line, cut to ``MAX_TEXT_CHARS``; ``""`` for anything else."""
    return " ".join(value.split())[:MAX_TEXT_CHARS] if isinstance(value, str) else ""


def _items(data: dict, key: str) -> list[dict]:
    value = data.get(key)
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _citations(value: Any, known: set[int]) -> list[int]:
    """The ids of ``value`` that are notes the model was given, once each, in order."""
    out: list[int] = []
    for item in value if isinstance(value, list) else []:
        try:
            note_id = int(str(item).strip().strip("[]"))
        except ValueError:
            continue
        if note_id in known and note_id not in out:
            out.append(note_id)
    return out


def _point(value: Any, count: int) -> int | None:
    """``value`` as the number of one of the ``count`` CV lines the model was given."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= count else None


def _words(text: str) -> str:
    """``text`` as lower-case words only, for comparing a quote whatever its punctuation."""
    return " ".join(re.findall(r"\w+", text.casefold()))


def _quote(value: Any, posting: str) -> str:
    """``value`` when it really is a passage of ``posting`` (its :func:`_words`), else ``""``."""
    quote = _text(value).strip("\"'“”„‘’ ")
    words = _words(quote)
    return quote if len(words) >= MIN_QUOTE_CHARS and f" {words} " in f" {posting} " else ""


def posting_text(application: Application) -> str:
    """The job description as the model is given it."""
    return (application.job_parse_result.description or "").strip()[:MAX_DESCRIPTION_CHARS]


def parse_reply(reply: str, *, point_count: int, note_ids: set[int], posting: str = "") -> dict[str, Any] | None:
    """The sheet read from the model's reply: ``brief``, ``probes`` (one per known CV point,
    first wins), ``gaps``, ``likely`` and ``ask_them`` (the first ``ASK_THEM``), with citations
    of unknown notes and CV points and quotes that are not in ``posting`` dropped, and
    ``[your example]`` added to a likely answer left without any note. ``None`` when the reply
    is not a JSON object, has no likely question or fewer than ``ASK_THEM`` questions to ask."""
    posting = _words(posting)
    try:
        data = json.loads(_strip_fences(reply))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    probes: dict[int, dict] = {}
    for item in _items(data, "probes"):
        point = _point(item.get("point"), point_count)
        question, answer = _text(item.get("question")), _text(item.get("answer"))
        if point is not None and question and answer:
            probe = {"point": point, "question": question, "key": _text(item.get("key")), "answer": answer}
            probes.setdefault(point, {**probe, "journal": _citations(item.get("journal"), note_ids)})
    gaps = [
        {"requirement": requirement, "answer": answer, "posting": _quote(item.get("posting"), posting)}
        for item in _items(data, "gaps")
        if (requirement := _text(item.get("requirement"))) and (answer := _text(item.get("answer")))
    ][:MAX_GAPS]
    likely = []
    for item in _items(data, "likely"):
        question, answer = _text(item.get("question")), _text(item.get("answer"))
        if not (question and answer):
            continue
        journal = _citations(item.get("journal"), note_ids)
        if not journal and YOUR_EXAMPLE not in answer:
            answer = f"{answer} {YOUR_EXAMPLE}"
        likely.append(
            {
                "question": question,
                "key": _text(item.get("key")),
                "answer": answer,
                "journal": journal,
                "posting": _quote(item.get("posting"), posting),
                "point": _point(item.get("point"), point_count),
            }
        )
    raw_ask = data.get("ask_them")
    # A bare string is a question without a passage.
    asked = [q if isinstance(q, dict) else {"question": q} for q in (raw_ask if isinstance(raw_ask, list) else [])]
    ask_them = [
        {"question": question, "posting": _quote(q.get("posting"), posting)}
        for q in asked
        if (question := _text(q.get("question")))
    ]
    if not likely or len(ask_them) < ASK_THEM:
        return None
    return {
        "brief": _text(data.get("brief")),
        "probes": [probes[p] for p in sorted(probes)],
        "gaps": gaps,
        "likely": likely[:MAX_LIKELY],
        "ask_them": ask_them[:ASK_THEM],
    }


# --------------------------------------------------------------------------- the sheet as Markdown


def _escape(text: str) -> str:
    """Keeps the model's text from forming Markdown links or bold (the sheet's own markup)."""
    return text.replace("**", "").replace("](", "] (")


def _sources(ids: list[int], notes: dict[int, Note]) -> str:
    links = [f"[{notes[i].label}]({notes[i].href})" for i in ids if i in notes]
    return f" _Your notes:_ {', '.join(links)}" if links else ""


def _passage(quote: str) -> str:
    return f"_Posting:_ “{_escape(quote)}”" if quote else ""


def render(sheet: dict[str, Any], points: list[CvPoint], notes: dict[int, Note]) -> str:
    """The sheet as the Markdown the Prepare view reads back: ``###``
    sections, ``**bold**``, ``_italic_``, ``- `` and ``1. `` lists and links to journal notes."""
    out: list[str] = []
    if sheet["brief"]:
        out += ["### The round in short", "", _escape(sheet["brief"]), ""]
    if sheet["probes"]:
        out.append("### They'll probe these lines")
        for probe in sheet["probes"]:
            point = points[probe["point"] - 1]
            out += [
                "",
                f"**“{_escape(point.text)}”** _({_escape(point.where)})_",
                f"- **Q:** {_escape(probe['question'])}",
                *([f"- **In short:** {_escape(probe['key'])}"] if probe["key"] else []),
                f"- **A:** {_escape(probe['answer'])}{_sources(probe['journal'], notes)}",
            ]
        out.append("")
    out.append("### Gaps: what they ask for that your record doesn't cover")
    out.append("")
    if sheet["gaps"]:
        out += [
            f"- **{_escape(g['requirement'])}:** {_escape(g['answer'])} {_passage(g['posting'])}".rstrip()
            for g in sheet["gaps"]
        ]
    else:
        out.append("Nothing important: your record covers what the posting asks for.")
    out += ["", "### Likely questions"]
    for item in sheet["likely"]:
        out += [
            "",
            f"**Q: {_escape(item['question'])}**",
            *([f"_In short:_ {_escape(item['key'])}"] if item["key"] else []),
            f"{_escape(item['answer'])}{_sources(item['journal'], notes)}",
            *([_passage(item["posting"])] if item["posting"] else []),
        ]
        if item["point"] is not None:
            point = points[item["point"] - 1]
            out.append(f"_Your CV:_ “{_escape(point.text)}” _({_escape(point.where)})_")
    out += ["", "### Questions to ask them", ""]
    out += [f"{i}. {_escape(q['question'])} {_passage(q['posting'])}".rstrip() for i, q in enumerate(sheet["ask_them"], 1)]
    return "\n".join(out) + "\n"


_NOTE_LINK = re.compile(r"\[([^\]]*)\]\(#/employment/(\d+)/(\d+)\)")


def remap_note_links(text: str, positions: dict[int, int], notes: dict[int, int]) -> str:
    """``text`` with its journal links pointing at the new ids of a restored archive
    (``positions``/``notes``: old id -> new id); a link to a note that is gone keeps its text."""

    def one(match: re.Match) -> str:
        position, note = positions.get(int(match[2])), notes.get(int(match[3]))
        if position is None or note is None:
            return match[1]
        return f"[{match[1]}](#/employment/{position}/{note})"

    return _NOTE_LINK.sub(one, text)


# --------------------------------------------------------------------------- what to watch out for


WATCH_OUT_SYSTEM = (
    "You are a blunt, experienced interview coach. The candidate's records are the only source of truth about them: "
    "never invent experience, numbers or employers. Answer with a single JSON object and nothing else."
)
WATCH_OUT_PROMPT = """\
Tell the candidate the one thing most likely to cost them their next interview round.

Round type: {round_type}
{focus}

Answer with {{"theirs": ..., "yours": ..., "watch_out": ...}} where
- "theirs" is the one fact about the job that matters most in this round and that the records match worst (its
  scale, seniority, domain, way of working, expected commitment).
- "yours" is the fact in the records it clashes with, with its employer, dates or numbers.
- "watch_out" is one sentence of at most 30 words to the candidate ("you") that sets the two against each other,
  says what the interviewers will conclude, and what to bring up first to counter it, using only facts from the
  records.
Examples of the tone, from other people's interviews:
- "They run 80 restaurants and you have run one kitchen, so they will doubt you can delegate: open with how you
  trained your two sous-chefs at Brasserie Nord."
- "You left your last two schools within a year and they want someone for the whole exam cycle: explain both moves
  before they ask."
The candidate already sees the prep sheet below, its gaps right under your sentence, so do not list or repeat them.
Never write "emphasize", "highlight", "showcase", "be prepared" or "be honest".

Today: {today}

Prep sheet:
{sheet}

CV the candidate sent for this job:
{cv}

Candidate's work history (newest first):
{work_history}

Job: {title}
Company: {company}
Job description:
{description}
"""
WATCH_OUT_HEADING = "### Watch out for"
_WATCH_OUT_LINE = re.compile(rf"^{WATCH_OUT_HEADING}$", re.MULTILINE)
WATCH_OUT = "watch_out"
"""``prep_sheet["part"]`` when only this part is (or was last) asked for; ``None`` for the whole sheet."""


def lacks_watch_out(event: ApplicationEvent) -> bool:
    """Whether the finished sheet of the planned round ``event`` has no "Watch out for" part and it
    was not asked for separately yet: every attempt costs money, so there is only one."""
    sheet = event.prep_sheet or {}
    return (
        event.planned
        and sheet.get("status") == DONE
        and bool(sheet.get("text"))
        and sheet.get("part") != WATCH_OUT
        and _WATCH_OUT_LINE.search(sheet["text"]) is None
    )


def add_watch_out(
    service: OpenRouterService,
    application: Application,
    round_type: str,
    text: str,
    points: list[CvPoint],
    work_history: list[dict],
) -> str:
    """The sheet ``text`` with the one thing to watch out for in the round put after its brief;
    unchanged when the model fails to name it."""
    parsed = application.job_parse_result
    prompt = WATCH_OUT_PROMPT.format(
        round_type=round_type,
        focus=round_focus(round_type),
        today=date.today().isoformat(),
        sheet=text,
        cv="\n".join(f"- ({p.where}) {p.text}" for p in points) or "(no CV was generated for this application)",
        work_history=json.dumps(work_history, indent=2, ensure_ascii=False),
        title=parsed.title or "(unknown)",
        company=parsed.company.name if parsed.company is not None else "(unknown)",
        description=posting_text(application) or "(no description)",
    )
    try:
        reply = service.chat(prompt, system=WATCH_OUT_SYSTEM, max_tokens=4000, call=llm_calls.INTERVIEW_PREP_WATCH_OUT).text
        data = json.loads(_strip_fences(reply))
    except (OpenRouterError, ValueError) as exc:
        log.warning("Could not name what to watch out for in application %d: %s", application.id, exc)
        return text
    remark = _escape(_text(data.get("watch_out"))) if isinstance(data, dict) else ""
    if not remark:
        return text
    part = f"{WATCH_OUT_HEADING}\n\n{remark}\n\n"
    # Before the section that follows the brief, or on top of a sheet without one.
    at = text.find("\n### ") + 1 if text.startswith("### The round in short") else 0
    return text[:at] + part + text[at:]


# --------------------------------------------------------------------------- the task


def _round_of(session: Session, rq_job_id: str) -> ApplicationEvent | None:
    """The round whose sheet ``rq_job_id`` makes. Looked up by the job rather than by the round's
    id, as reordering the rounds moves their sheets between rows (``reorder_plan``)."""
    return session.scalar(
        select(ApplicationEvent).where(ApplicationEvent.prep_sheet["rq_job_id"].as_string() == rq_job_id).limit(1)
    )


def prepare(session: Session, service: OpenRouterService, rq_job_id: str) -> ApplicationEvent | None:
    """Make the prep sheet ``rq_job_id`` was queued for (see the module docstring) and store it,
    unless it was superseded (another one queued meanwhile) or the round was deleted; ``None``
    then. A failure keeps the previous sheet's text. Commits."""
    event = _round_of(session, rq_job_id)
    if event is None:
        return None
    event_id = event.id
    application = event.application
    round_type = (event.title or "").strip()
    result: dict[str, Any]
    if event.prep_sheet.get("part") == WATCH_OUT:
        made = event.prep_sheet
        text = add_watch_out(
            service,
            application,
            made.get("round_type") or round_type,
            made["text"],
            cv_points(session, application),
            _work_history_payload(session),
        )
        result = {"status": DONE, "text": text}
    elif not round_type:
        result = {"status": FAILED, "error": "set the round type first"}
    else:
        points = cv_points(session, application)
        notes = journal_notes(session)
        by_id = {n.id: n for n in notes}
        work_history = _work_history_payload(session)
        # Taken before the call, as a record may change while the model is answering.
        basis = {
            "cv": _cv_id(points),
            "posting": _posting_id(application),
            "history": work_history_id(work_history),
            "journal": journal_id(notes),
        }
        prompt = build_prompt(application, round_type, points, work_history, notes)
        try:
            reply = service.chat(prompt, system=SYSTEM, temperature=0.3, max_tokens=5000, call=llm_calls.INTERVIEW_PREP).text
        except OpenRouterError as exc:
            log.warning("Could not make the prep sheet of round %d: %s", event_id, exc)
            result = {"status": FAILED, "error": f"the model could not be reached: {exc}"}
        else:
            posting = posting_text(application)
            sheet = parse_reply(reply, point_count=len(points), note_ids=set(by_id), posting=posting)
            if sheet is None:
                log.warning("Invalid prep-sheet reply for round %d: %r", event_id, reply[:500])
                result = {"status": FAILED, "error": "the model returned an invalid prep sheet"}
            else:
                text = render(sheet, points, by_id)
                result = {
                    "status": DONE,
                    "round_type": round_type,
                    "text": add_watch_out(service, application, round_type, text, points, work_history),
                    "edited": False,
                    # The user's edits were to the previous sheet.
                    "answers": {},
                    "questions": {},
                    "own_questions": [],
                    "sources": {"cv_lines": len(points), "posting": bool(posting), "journal_notes": len(notes)},
                    "basis": basis,
                    "generated_at": datetime.now(UTC).isoformat(),
                    "error": None,
                }
    # Look the round up again: it may have been moved or deleted, or a newer sheet queued.
    session.expire_all()
    event = _round_of(session, rq_job_id)
    if event is None:
        return None
    event.prep_sheet = {**event.prep_sheet, **result}
    session.commit()
    return event


def prepare_interview(event_id: int, rq_job_id: str) -> dict[str, Any]:
    """RQ entry point: :func:`prepare` the prep sheet queued for the round ``event_id`` (the
    round that had it then, see :func:`_round_of`)."""
    with session_factory()() as session:
        event = prepare(session, OpenRouterService(session), rq_job_id)
        if event is None:
            log.info("Prep sheet %s of round %d is gone or superseded", rq_job_id, event_id)
            return {"event_id": event_id, "status": None}
        return {"event_id": event.id, "status": event.prep_sheet["status"]}


# --------------------------------------------------------------------------- queueing


def _failed(sheet: dict, error: str) -> dict:
    """``sheet`` once its job failed. One that only lacked its "Watch out for" is still good."""
    if sheet.get("part") == WATCH_OUT:
        return {**sheet, "status": DONE}
    return {**sheet, "status": FAILED, "error": error}


def enqueue_prep_sheet(
    session: Session,
    queue: Queue,
    application: Application,
    event: ApplicationEvent,
    settings: Settings | None = None,
    *,
    part: str | None = None,
) -> bool:
    """Queue :func:`prepare_interview` for ``event`` unless its sheet is already queued (the
    caller checks that the round is planned, has a type and the LLM is available). The previous
    sheet stays visible meanwhile. When the queue is unreachable the sheet is marked ``failed``
    instead of raising. ``part=WATCH_OUT`` adds only that to the sheet there is. Commits; returns
    whether a job was queued."""
    settings = settings or get_settings()
    current = event.prep_sheet or {}
    if current.get("status") == QUEUED:
        return False
    rq_job_id = uuid.uuid4().hex
    event.prep_sheet = {**current, "status": QUEUED, "rq_job_id": rq_job_id, "error": None, "part": part}
    session.commit()
    parsed = application.job_parse_result
    try:
        queue.enqueue(
            prepare_interview,
            event.id,
            rq_job_id,
            job_id=rq_job_id,
            job_timeout=PREP_TIMEOUT,
            result_ttl=settings.job_result_ttl,
            failure_ttl=settings.job_result_ttl,
            meta={
                "application_id": application.id,
                "event_id": event.id,
                "title": parsed.title or "",
                "company": parsed.company.name if parsed.company is not None else "",
            },
            description=f"prepare interview round {event.id} of application {application.id}",
        )
    except Exception:
        log.exception("Could not enqueue the prep sheet of round %d", event.id)
        event.prep_sheet = _failed(event.prep_sheet, "the queue is unreachable")
        session.commit()
        return False
    return True


def enqueue_upcoming_prep(
    session: Session, application: Application, settings: Settings | None = None, queue: Queue | None = None
) -> bool:
    """Queue the prep sheet of the next round of ``application`` by itself: while it is in
    ``INTERVIEW``, for the first planned round, once its type is set and only if it never had a
    sheet (one that failed or was made for another type is the user's to make again). Not
    without the LLM or a work history, nor while the CV the questions are about is still being
    generated (the Prepare view asks for the sheet then). Commits; returns whether a job was
    queued."""
    settings = settings or get_settings()
    current, plan = application.current_event, application.plan
    if current is None or current.status.key != INTERVIEW_STATUS or not plan:
        return False
    event = plan[0]
    if event.prep_sheet or not (event.title or "").strip():
        return False
    cv = application.generated_cv
    if cv is not None and cv.status in (GeneratedCV.STATUS_QUEUED, GeneratedCV.STATUS_RUNNING):
        return False
    if not started_positions(session) or not llm_available(session, settings):
        return False
    return enqueue_prep_sheet(session, queue if queue is not None else get_queue(), application, event, settings)


def reconcile_prep_sheets(session: Session, queue: Queue, application: Application) -> None:
    """A sheet the worker lost (killed by the RQ timeout, worker crashed) stays ``queued`` in
    the database; pick the failure up from RQ when it is visible there."""
    for event in application.events:
        sheet = event.prep_sheet or {}
        if sheet.get("status") != QUEUED or not sheet.get("rq_job_id"):
            continue
        try:
            rq_job = RqJob.fetch(sheet["rq_job_id"], connection=queue.connection)
        except NoSuchJobError:
            continue
        except Exception:  # Redis unreachable: show what the database knows
            log.debug("Could not fetch RQ job %s", sheet["rq_job_id"], exc_info=True)
            return
        if rq_job.get_status(refresh=False) == "failed":
            latest = rq_job.latest_result()
            trace = (latest.exc_string if latest is not None else None) or ""
            error = (trace.strip().splitlines() or ["worker failed"])[-1]
            event.prep_sheet = _failed(sheet, error)
            session.commit()
