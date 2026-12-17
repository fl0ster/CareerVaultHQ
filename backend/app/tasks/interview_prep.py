"""Prep sheets for planned interview rounds, as a background (RQ) job.

The user asks for one on the interview card (``POST /api/applications/{id}/events/{event_id}/prep-sheet``),
only for a planned round whose kind (``ApplicationEvent.title``, "Technical", "HR screening", ...)
is set. :func:`enqueue_prep_sheet` marks the round's ``prep_sheet`` ``queued`` and puts
:func:`prepare_interview` on the queue. The task gives the chat model:

* the round type, with the focus of its family (:func:`round_family`: an HR/culture screen, a
  technical round or a hiring-manager round each get other questions; any other kind is passed
  on as written);
* the CV sent for the job (:func:`cv_points`): its summary and the sentences of its main roles,
  numbered, so the sheet has one "they'll probe this line" question per point;
* the work history and the journal notes (:func:`journal_notes`), each note with its id;
* the job posting.

It answers with probes (one per CV point), gaps (what the posting asks for that the record does
not cover, and how to answer honestly without claiming it), likely questions whose answers cite
journal notes (or say ``[your example]`` where the notes have nothing) and three questions to ask
the interviewers. Citations of notes that were not given are dropped, so a sheet never points to
a story that does not exist. The sheet is stored as Markdown (:func:`render`), its citations
linking to the note in its position's journal (``#/employment/<position>/<note>``); the user may
edit it afterwards (``edited``).
"""

from __future__ import annotations

import json
import logging
import re
import uuid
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
from app.services.candidate_profile import _work_history_payload
from app.services.openrouter import OpenRouterError, OpenRouterService

log = logging.getLogger(__name__)

QUEUED = "queued"
DONE = "done"
FAILED = "failed"

PREP_TIMEOUT = 300
"""RQ ``job_timeout`` (seconds): a single chat call."""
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
            "algorithms whiteboard engineering devops".split()
        ),
        "This is a technical round: expect depth on the technologies and systems on the CV, design decisions and "
        "their trade-offs, debugging and incidents, testing and code quality, and how the candidate would approach "
        "problems from the posting. Expect follow-up 'why' and 'what would you do differently' questions.",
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


# --------------------------------------------------------------------------- prompt and reply


SYSTEM = (
    "You are an interview coach. You prepare a candidate for one specific interview round using only what their "
    "own records show: the CV they sent, their work history and their journal notes are the only source of truth "
    "about them. Never invent experience, technologies, numbers, employers or stories that these do not contain, "
    "even when the job asks for them; where the records have nothing, say so instead of making it up. Answer with "
    "a single JSON object and nothing else."
)
PROMPT = """\
Prepare the candidate for their next interview round.

Round type: {round_type}
{focus}

Answer with a JSON object {{"probes": [...], "gaps": [...], "likely": [...], "ask_them": [...]}} where
- "probes" has one object {{"point": <number>, "question": ..., "answer": ..., "journal": [<note ids>]}} for
  every numbered line of the CV below: the question an interviewer in this round is most likely to ask to probe
  that line, and a short answer outline in the candidate's voice ("I ...") built from the work history and the
  journal notes that back the line (cite their ids in "journal"). An empty list when there is no CV.
- "gaps" has up to 5 objects {{"requirement": ..., "answer": ...}}, one per important thing the job asks for
  that neither the work history nor the journal notes cover. "answer" is how to answer honestly when asked about
  it: never claim the experience; name the closest real experience, if there is any, and how the candidate would
  close the gap. An empty list when nothing important is missing.
- "likely" has 5 to 7 objects {{"question": ..., "answer": ..., "journal": [<note ids>]}}: the questions most
  likely in this round for this job, other than the probes, each with a short answer outline in the candidate's
  voice. Cite in "journal" the ids of the notes the answer draws on. When no note gives a real example, cite none
  and write the literal text "{your_example}" where the candidate must add a story of their own.
- "ask_them" has exactly 3 questions the candidate should ask the interviewers in this round, specific to this
  job and company.
Cite only note ids listed below. Keep every answer under 70 words. Plain text inside the strings, no markdown.

CV the candidate sent for this job (numbered lines):
{cv}

Candidate's work history (newest first; an entry with a "kind" of "education" or "certificate" is a degree,
course or certificate, not a position: it shows knowledge, not work experience):
{work_history}

Journal notes (the candidate's own notes on what they did, newest first, as "[id] date, role at employer: note"):
{notes}

Job: {title}
Company: {company}
Technologies: {technologies}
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
        description=(parsed.description or "(no description)")[:MAX_DESCRIPTION_CHARS],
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


def parse_reply(reply: str, *, point_count: int, note_ids: set[int]) -> dict[str, Any] | None:
    """The sheet read from the model's reply: ``probes`` (one per known CV point, first wins),
    ``gaps``, ``likely`` and ``ask_them`` (the first ``ASK_THEM``), with citations of unknown
    notes dropped and ``[your example]`` added to a likely answer left without any. ``None``
    when the reply is not a JSON object, has no likely question or fewer than ``ASK_THEM``
    questions to ask."""
    try:
        data = json.loads(_strip_fences(reply))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    probes: dict[int, dict] = {}
    for item in _items(data, "probes"):
        point = item.get("point")
        if isinstance(point, float) and point.is_integer():
            point = int(point)
        question, answer = _text(item.get("question")), _text(item.get("answer"))
        if isinstance(point, int) and not isinstance(point, bool) and 1 <= point <= point_count and question and answer:
            journal = _citations(item.get("journal"), note_ids)
            probes.setdefault(point, {"point": point, "question": question, "answer": answer, "journal": journal})
    gaps = [
        {"requirement": requirement, "answer": answer}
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
        likely.append({"question": question, "answer": answer, "journal": journal})
    raw_ask = data.get("ask_them")
    ask_them = [text for q in raw_ask if (text := _text(q))] if isinstance(raw_ask, list) else []
    if not likely or len(ask_them) < ASK_THEM:
        return None
    return {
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


def render(sheet: dict[str, Any], points: list[CvPoint], notes: dict[int, Note]) -> str:
    """The sheet as the Markdown the interview card shows and the user edits: ``###``
    sections, ``**bold**``, ``_italic_``, ``- `` and ``1. `` lists and links to journal notes."""
    out: list[str] = []
    if sheet["probes"]:
        out.append("### They'll probe these lines")
        for probe in sheet["probes"]:
            point = points[probe["point"] - 1]
            out += [
                "",
                f"**“{_escape(point.text)}”** _({_escape(point.where)})_",
                f"- **Q:** {_escape(probe['question'])}",
                f"- **A:** {_escape(probe['answer'])}{_sources(probe['journal'], notes)}",
            ]
        out.append("")
    out.append("### Gaps: what they ask for that your record doesn't cover")
    out.append("")
    if sheet["gaps"]:
        out += [f"- **{_escape(g['requirement'])}:** {_escape(g['answer'])}" for g in sheet["gaps"]]
    else:
        out.append("Nothing important: your record covers what the posting asks for.")
    out += ["", "### Likely questions"]
    for item in sheet["likely"]:
        out += [
            "",
            f"**Q: {_escape(item['question'])}**",
            f"{_escape(item['answer'])}{_sources(item['journal'], notes)}",
        ]
    out += ["", "### Questions to ask them", ""]
    out += [f"{i}. {_escape(q)}" for i, q in enumerate(sheet["ask_them"], 1)]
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


# --------------------------------------------------------------------------- the task


def prepare(
    session: Session, event: ApplicationEvent, service: OpenRouterService, rq_job_id: str
) -> ApplicationEvent | None:
    """Make the prep sheet of ``event`` (see the module docstring) and store it, unless it was
    superseded (another ``rq_job_id`` queued meanwhile) or the round was deleted; ``None`` then.
    A failure keeps the previous sheet's text. Commits."""
    event_id = event.id
    application = event.application
    round_type = (event.title or "").strip()
    result: dict[str, Any]
    if not round_type:
        result = {"status": FAILED, "error": "set the round type first"}
    else:
        points = cv_points(session, application)
        notes = journal_notes(session)
        by_id = {n.id: n for n in notes}
        prompt = build_prompt(application, round_type, points, _work_history_payload(session), notes)
        try:
            reply = service.chat(prompt, system=SYSTEM, temperature=0.3, max_tokens=3000, call=llm_calls.INTERVIEW_PREP).text
        except OpenRouterError as exc:
            log.warning("Could not make the prep sheet of round %d: %s", event_id, exc)
            result = {"status": FAILED, "error": f"the model could not be reached: {exc}"}
        else:
            sheet = parse_reply(reply, point_count=len(points), note_ids=set(by_id))
            if sheet is None:
                log.warning("Invalid prep-sheet reply for round %d: %r", event_id, reply[:500])
                result = {"status": FAILED, "error": "the model returned an invalid prep sheet"}
            else:
                result = {
                    "status": DONE,
                    "round_type": round_type,
                    "text": render(sheet, points, by_id),
                    "edited": False,
                    "generated_at": datetime.now(UTC).isoformat(),
                    "error": None,
                }
    # Re-read the round: it may have been deleted, or a newer sheet queued.
    session.expire_all()
    event = session.get(ApplicationEvent, event_id)
    current = (event.prep_sheet or {}) if event is not None else {}
    if event is None or current.get("rq_job_id") != rq_job_id:
        return None
    event.prep_sheet = {**current, **result, "rq_job_id": rq_job_id}
    session.commit()
    return event


def prepare_interview(event_id: int, rq_job_id: str) -> dict[str, Any]:
    """RQ entry point: :func:`prepare` the prep sheet of the round ``event_id``."""
    with session_factory()() as session:
        event = session.get(ApplicationEvent, event_id)
        if event is not None:
            event = prepare(session, event, OpenRouterService(session), rq_job_id)
        if event is None:
            log.info("Prep sheet %s of round %d is gone or superseded", rq_job_id, event_id)
            return {"event_id": event_id, "status": None}
        return {"event_id": event_id, "status": event.prep_sheet["status"]}


# --------------------------------------------------------------------------- queueing


def enqueue_prep_sheet(
    session: Session, queue: Queue, application: Application, event: ApplicationEvent, settings: Settings | None = None
) -> bool:
    """Queue :func:`prepare_interview` for ``event`` unless its sheet is already queued (the
    caller checks that the round is planned, has a type and the LLM is available). The previous
    sheet stays visible meanwhile. When the queue is unreachable the sheet is marked ``failed``
    instead of raising. Commits; returns whether a job was queued."""
    settings = settings or get_settings()
    current = event.prep_sheet or {}
    if current.get("status") == QUEUED:
        return False
    rq_job_id = uuid.uuid4().hex
    event.prep_sheet = {**current, "status": QUEUED, "rq_job_id": rq_job_id, "error": None}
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
        event.prep_sheet = {**event.prep_sheet, "status": FAILED, "error": "the queue is unreachable"}
        session.commit()
        return False
    return True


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
            event.prep_sheet = {**sheet, "status": FAILED, "error": error}
            session.commit()
