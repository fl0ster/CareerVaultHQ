import importlib
import json
from datetime import date

import httpx
import pytest
from sqlalchemy import select

from app import models
from app.config import Settings
from app.db import session_factory
from app.services.openrouter import OpenRouterService
from tests.conftest import ensure_source

generate_task = importlib.import_module("app.tasks.cv.generate")

RELEVANCE = {"Zartis": 0.96, "VGW": 0.95, "Old Corp": 0.05}


def _chat_reply(system: str, user: str) -> str:
    """Answer the chat prompts of every pipeline step based on their system prompt."""
    if "Group the technologies" in system:
        return json.dumps(
            [
                {"category": "Mobile", "technologies": ["React Native"]},
                {"category": "Languages", "technologies": ["TypeScript", "Invented"]},
            ]
        )
    if "professional summary" in system:
        return '"Senior mobile engineer with React Native experience."'
    if "core technologies" in system:
        return '["TypeScript", "React Native", "Jest"]'
    if "headline job title" in system:
        return "Senior React Native Engineer"
    if "Rewrite the list of technologies" in system:
        return "TypeScript, React Native"
    if "Condense the context" in system:
        return "Maintained a legacy PHP shop."
    if "Rewrite the context" in system:
        return "Shipped tailored features. Improved performance."
    raise AssertionError(f"unexpected system prompt: {system[:60]}")


def _handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    if request.url.path.endswith("/decisions"):
        employer = body["state"]["past_role"]["employer"]
        return httpx.Response(
            200,
            json={
                "id": "dec",
                "model": "typesafe/jev-1.14",
                "answers": {"is_relevant": {"type": "noul", "noul": RELEVANCE[employer]}},
                "usage": {"input_tokens": 10, "output_tokens": 0, "cost": 0.0001},
            },
        )
    system = next(m["content"] for m in body["messages"] if m["role"] == "system")
    user = next(m["content"] for m in body["messages"] if m["role"] == "user")
    return httpx.Response(
        200,
        json={
            "id": "gen",
            "model": body["model"],
            "choices": [{"message": {"role": "assistant", "content": _chat_reply(system, user)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0002},
        },
    )


@pytest.fixture
def requests_seen():
    return []


@pytest.fixture
def task_engine(engine, monkeypatch, tmp_path, requests_seen):
    """Temporary database, mocked OpenRouter, fake pdflatex, CV root under tmp_path."""
    settings = Settings(
        openrouter_api_key="sk-test",
        cors_origins=[],
        cv_root=tmp_path / "cv",
        cv_max_workers=3,
        # Three fixture roles, one irrelevant: keep it condensed rather than backfilled.
        cv_min_entries=2,
    )
    state = {"handler": _handler}

    def handle(request):
        requests_seen.append(request)
        return state["handler"](request)

    monkeypatch.setattr(generate_task, "session_factory", lambda: session_factory(engine))
    monkeypatch.setattr(generate_task, "get_settings", lambda: settings)
    monkeypatch.setattr(
        generate_task,
        "OpenRouterService",
        lambda session, *_a, **_k: OpenRouterService(session, settings, transport=httpx.MockTransport(handle)),
    )

    def fake_compile(tex_path, *, out_dir=None, **_kwargs):
        pdf = tmp_path / "cv" / tex_path.split("/")[-2] / "cv.pdf"
        pdf.write_bytes(b"%PDF-1.4 fake")
        return {"pdf": str(pdf), "log": "", "log_tail": "Output written", "passes": 2}

    state["compile"] = fake_compile
    monkeypatch.setattr(generate_task, "compile_latex", lambda *a, **k: state["compile"](*a, **k))
    engine.set_handler = lambda handler: state.__setitem__("handler", handler)
    engine.set_compile = lambda fn: state.__setitem__("compile", fn)
    engine.cv_root = tmp_path / "cv"
    return engine


def _seed(engine, *, details=True, history=True) -> int:
    """A parsed job, three work history rows and the candidate's details; returns the id
    of a queued ``GeneratedCV`` for the job."""
    with session_factory(engine)() as session:
        job = models.Job(link="https://example.com/jobs/1", source=ensure_source(session))
        parsed = models.JobParseResult(
            job=job,
            title="React Native Developer",
            company=models.Company(name="ACME", id="acme"),
            description="We need React Native and TypeScript.",
        )
        session.add_all([job, parsed])
        if history:
            session.add_all(
                [
                    models.WorkHistoryEntry(
                        date_start=date(2024, 7, 1),
                        employer="VGW",
                        role="Senior Mobile Engineer",
                        tech=["React Native", "TypeScript", "Jest"],
                        context="Built pipelines. Led the app.",
                    ),
                    models.WorkHistoryEntry(
                        date_start=date(2025, 5, 1),
                        date_end=date(2026, 5, 1),
                        employer="Zartis",
                        role="Senior Mobile Engineer",
                        tech=["React Native", "RTK Query"],
                        context="Gym app work.",
                    ),
                    models.WorkHistoryEntry(
                        date_start=date(2012, 1, 1),
                        date_end=date(2013, 12, 1),
                        employer="Old Corp",
                        role="PHP Developer",
                        tech=["PHP"],
                        context="Legacy shop. Nothing relevant, left because of complaints.",
                    ),
                    models.WorkHistoryEntry(
                        kind="education",
                        date_start=date(2008, 10, 1),
                        date_end=date(2011, 6, 1),
                        employer="Warsaw University",
                        role="BSc Computer Science",
                        context="Thesis on compilers",
                    ),
                    models.WorkHistoryEntry(
                        kind="certificate",
                        date_start=date(2023, 3, 1),
                        employer="Amazon",
                        role="AWS Developer",
                    ),
                ]
            )
        if details:
            session.add(
                models.CandidateDetails(
                    first_name="Jane",
                    last_name="Doe",
                    email="jane@example.com",
                    languages=[{"language": "English", "level": "C1"}],
                )
            )
        session.flush()
        cv = models.GeneratedCV(job_parse_result_id=parsed.id, rq_job_id="rq-1")
        session.add(cv)
        session.commit()
        return cv.id


def test_generate_cv_runs_the_whole_pipeline(task_engine, requests_seen):
    cv_id = _seed(task_engine)

    result = generate_task.generate_cv(cv_id)

    assert result["status"] == "finished"
    assert result["warnings"] == []
    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.status == "finished"
        assert cv.started_at is not None and cv.finished_at is not None
        assert cv.headline_role == "Senior React Native Engineer"
        assert cv.core_technologies == ["TypeScript", "React Native"]  # max 2, only known ones
        assert cv.summary == "Senior mobile engineer with React Native experience."
        assert cv.pdf_path == str(task_engine.cv_root / str(cv_id) / "cv.pdf")
        tex = open(cv.tex_path, encoding="utf-8").read()
        pipeline = cv.pipeline

        # 1. every role scored, the irrelevant one condensed into "Additional Experience".
        assert {r["employer"]: r["relevance"] for r in pipeline["relevance"]} == RELEVANCE
        assert [e["employer"] for e in pipeline["main"]] == ["Zartis", "VGW"]
        assert [e["employer"] for e in pipeline["early"]] == ["Old Corp"]
        assert pipeline["early"][0]["context"] == "Maintained a legacy PHP shop."
        # Zartis (shorter, more relevant) wins the overlap; VGW keeps its larger piece.
        assert pipeline["main"][1]["date_end"] == "Apr 2025"
        assert pipeline["main"][0]["date_end"] == "May 2026"
        assert any(line.startswith("trimmed") for line in pipeline["timeline_log"])

        # 3. contexts and technologies tailored.
        assert all(e["context"] == "Shipped tailored features. Improved performance." for e in pipeline["main"])
        assert all(e["tech"] == "TypeScript, React Native" for e in pipeline["main"])

        # 4. categories keep only the candidate's technologies and drop invented ones.
        assert pipeline["categories"] == [
            ["Mobile", ["React Native"]],
            ["Languages", ["TypeScript"]],
        ]

        # 5. the document.
        assert "\\bfseries Jane Doe\\par" in tex
        assert "{Senior Mobile Engineer}{Zartis}{May 2025 -- May 2026}" in tex
        assert "{Additional Experience}{Various Companies}{Jan 2012 -- Dec 2013}" in tex
        assert "\\cvitem{English}{{\\color{muted}C1}}" in tex
        # education and certificates come from the career timeline, never as roles
        assert "\\begin{cvsectionblock}{Education \\& Certifications}" in tex
        assert "\\textbf{BSc Computer Science} \\hfill {\\color{muted}\\small Oct 2008 -- Jun 2011}" in tex
        assert "Warsaw University" in tex and "Thesis on compilers" in tex
        assert "\\item AWS Developer — Amazon (Mar 2023)" in tex
        assert {r["employer"] for r in pipeline["relevance"]} == set(RELEVANCE)
        assert "Nothing relevant" not in tex
        assert (task_engine.cv_root / str(cv_id) / "pipeline.json").is_file()
        # 3 decisions at 0.0001 + 9 chat calls at 0.0002
        assert pipeline["openrouter_calls"] == 12
        assert pipeline["cost"] == pytest.approx(3 * 0.0001 + 9 * 0.0002)

        # Every call was counted under this task's source labels.
        sources = {u.source for u in session.scalars(select(models.OpenRouterUsage))}
        assert sources == {
            "tasks.cv.relevance", "tasks.cv.context", "tasks.cv.tech", "tasks.cv.early",
            "tasks.cv.categories", "tasks.cv.summary", "tasks.cv.role", "tasks.cv.core_tech",
        }  # fmt: skip
    # 3 decisions + 2x2 main + 1 early + 4 headline calls
    assert len(requests_seen) == 3 + 4 + 1 + 4


def _ids(engine) -> dict[str, int]:
    with session_factory(engine)() as session:
        return {e.employer: e.id for e in session.scalars(select(models.WorkHistoryEntry))}


def _edited(engine, base_id: int, **overrides) -> int:
    """A queued CV applying ``overrides`` to ``base_id``; ``roles`` / ``contexts`` / ``techs`` /
    ``tailored`` are keyed by employer."""
    ids = _ids(engine)
    stored = {
        key: {str(ids[employer]): v for employer, v in value.items()}
        if key in ("roles", "contexts", "techs", "tailored")
        else value
        for key, value in overrides.items()
    }
    with session_factory(engine)() as session:
        base = session.get(models.GeneratedCV, base_id)
        cv = models.GeneratedCV(
            job_parse_result_id=base.job_parse_result_id, rq_job_id="rq-2", base_cv_id=base_id, overrides=stored
        )
        session.add(cv)
        session.commit()
        return cv.id


@pytest.fixture
def rendered(monkeypatch):
    """What ``render_cv`` was last called with."""
    seen: dict = {}
    real = generate_task.render_cv

    def capture(**kwargs):
        seen.clear()
        seen.update(kwargs)
        return real(**kwargs)

    monkeypatch.setattr(generate_task, "render_cv", capture)
    return seen


def _base(engine, requests_seen) -> int:
    """A CV generated by the whole pipeline (see ``test_generate_cv_runs_the_whole_pipeline``)."""
    cv_id = _seed(engine)
    assert generate_task.generate_cv(cv_id)["status"] == "finished"
    requests_seen.clear()
    return cv_id


def _roles(entries: list[dict]) -> list[tuple]:
    return [(e["employer"], e["context"], e.get("tech")) for e in entries]


def test_cv_is_typeset_in_its_theme(task_engine, requests_seen, rendered):
    from app.tasks.cv.themes import load_theme

    base_id = _base(task_engine, requests_seen)
    assert rendered["template"] == load_theme("classic")  # no theme recorded: the default
    cv_id = _edited(task_engine, base_id, theme="elegant")
    with session_factory(task_engine)() as session:
        session.get(models.GeneratedCV, cv_id).theme = "elegant"
        session.commit()

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    assert requests_seen == []
    assert rendered["template"] == load_theme("elegant")
    with session_factory(task_engine)() as session:
        tex = open(session.get(models.GeneratedCV, cv_id).tex_path, encoding="utf-8").read()
    assert tex.startswith('% CV theme "Elegant"')


def test_cv_prints_the_photo_only_when_it_is_set_to(task_engine, requests_seen, rendered):
    import base64
    from pathlib import Path

    base_id = _base(task_engine, requests_seen)
    assert rendered["photo"] == ""  # off by default
    with session_factory(task_engine)() as session:
        session.scalars(select(models.CandidateDetails)).one().photo = (
            "data:image/jpeg;base64," + base64.b64encode(b"jpeg bytes").decode()
        )
        session.commit()
    cv_id = _edited(task_engine, base_id, photo=True)
    with session_factory(task_engine)() as session:
        session.get(models.GeneratedCV, cv_id).photo = True
        session.commit()

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    assert requests_seen == []
    assert rendered["photo"] == "photo.jpg"
    with session_factory(task_engine)() as session:
        tex_path = Path(session.get(models.GeneratedCV, cv_id).tex_path)
    assert (tex_path.parent / "photo.jpg").read_bytes() == b"jpeg bytes"
    assert "\\def\\cvphotofile{photo.jpg}" in tex_path.read_text(encoding="utf-8")


TAILORED = "Shipped tailored features. Improved performance."


def test_edited_cv_reuses_the_base_without_any_llm_call(task_engine, requests_seen, rendered):
    base_id = _base(task_engine, requests_seen)
    with session_factory(task_engine)() as session:
        before = session.get(models.GeneratedCV, base_id).pipeline
    cv_id = _edited(task_engine, base_id, headline_role="Mobile Lead", summary="My own words.")

    result = generate_task.generate_cv(cv_id)

    assert result == {
        "generated_cv_id": cv_id,
        "status": "finished",
        "pdf_path": str(task_engine.cv_root / str(cv_id) / "cv.pdf"),
        "warnings": [],
    }
    assert requests_seen == []  # nothing scored, tailored or written by the LLM
    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert (cv.headline_role, cv.summary) == ("Mobile Lead", "My own words.")
        assert cv.core_technologies == ["TypeScript", "React Native"]  # the base's
        assert cv.pipeline is None
        assert not (task_engine.cv_root / str(cv_id) / "pipeline.json").exists()
        assert session.get(models.GeneratedCV, base_id).pipeline == before
        tex = open(cv.tex_path, encoding="utf-8").read()
        assert "Mobile Lead" in tex and "My own words." in tex
    # The base's roles, texts and categories exactly as they were.
    assert _roles(rendered["main"]) == [
        ("Zartis", TAILORED, "TypeScript, React Native"),
        ("VGW", TAILORED, "TypeScript, React Native"),
    ]
    assert rendered["main"][1]["date_end"] == "Apr 2025"  # the base's trimmed period
    assert _roles(rendered["early"])[0][:2] == ("Old Corp", "Maintained a legacy PHP shop.")
    assert rendered["categories"] == [("Mobile", ["React Native"]), ("Languages", ["TypeScript"])]


@pytest.mark.parametrize("mine", [["Kotlin", "CI & CD"], []])
def test_edited_cv_prints_the_users_headline_technologies(task_engine, requests_seen, rendered, mine):
    base_id = _base(task_engine, requests_seen)
    cv_id = _edited(task_engine, base_id, core_technologies=mine)

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    assert requests_seen == []
    assert rendered["core_technologies"] == mine  # none at all when the user removed them
    with session_factory(task_engine)() as session:
        assert session.get(models.GeneratedCV, cv_id).core_technologies == mine


def test_edited_cv_puts_roles_where_the_user_did(task_engine, requests_seen, rendered):
    base_id = _base(task_engine, requests_seen)
    cv_id = _edited(
        task_engine,
        base_id,
        roles={"VGW": "drop", "Old Corp": "main", "Zartis": "early"},
        tailored={"Old Corp": {"main": {"status": "done", "context": "Seen in the preview.", "tech": ["PHP"]}}},
    )

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    assert requests_seen == []
    # Every rule broken: the irrelevant role listed in full, the relevant ones out of it.
    assert _roles(rendered["main"]) == [("Old Corp", "Seen in the preview.", "PHP")]
    # No tailoring for Zartis condensed: its work-history description.
    assert _roles(rendered["early"])[0][:2] == ("Zartis", "Gym app work.")
    assert rendered["categories"] == [("Technologies", ["PHP"])]


def test_edited_cv_falls_back_to_the_work_history_for_a_moved_role(task_engine, requests_seen, rendered):
    base_id = _base(task_engine, requests_seen)
    cv_id = _edited(
        task_engine,
        base_id,
        roles={"Old Corp": "main"},
        tailored={"Old Corp": {"main": {"status": "failed", "error": "boom"}}},
    )

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    assert [e["employer"] for e in rendered["main"]] == ["Zartis", "VGW", "Old Corp"]  # newest first
    assert rendered["main"][2]["context"] == "Legacy shop. Nothing relevant, left because of complaints."
    assert rendered["main"][2]["tech"] == "PHP"
    assert rendered["early"] == []
    assert rendered["categories"] == [("Mobile", ["React Native"]), ("Languages", ["TypeScript", "PHP"])]


def test_edited_cv_prints_the_users_texts_and_technologies(task_engine, requests_seen, rendered):
    base_id = _base(task_engine, requests_seen)
    cv_id = _edited(
        task_engine,
        base_id,
        contexts={"VGW": "Led the mobile team.", "Old Corp": "Kept a PHP shop alive."},
        techs={"VGW": ["TypeScript", "Kafka"], "Zartis": []},
    )

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    assert requests_seen == []
    assert _roles(rendered["main"]) == [("Zartis", TAILORED, ""), ("VGW", "Led the mobile team.", "TypeScript, Kafka")]
    assert _roles(rendered["early"])[0][:2] == ("Old Corp", "Kept a PHP shop alive.")
    # React Native is no longer listed anywhere; Kafka joins the last category.
    assert rendered["categories"] == [("Languages", ["TypeScript", "Kafka"])]


def test_edited_cv_brings_in_a_role_the_base_left_out(task_engine, requests_seen, rendered):
    base_id = _base(task_engine, requests_seen)
    with session_factory(task_engine)() as session:
        base = session.get(models.GeneratedCV, base_id)
        base.pipeline = base.pipeline | {"early": []}  # as if the timeline had dropped Old Corp
        session.commit()
    cv_id = _edited(
        task_engine,
        base_id,
        roles={"Old Corp": "early"},
        tailored={"Old Corp": {"early": {"context": "Kept the PHP shop running."}}},
    )

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    [old_corp] = rendered["early"]
    assert old_corp["context"] == "Kept the PHP shop running."
    assert (old_corp["role"], old_corp["date_start"], old_corp["date_end"]) == ("PHP Developer", "Jan 2012", "Dec 2013")
    assert [e["employer"] for e in rendered["main"]] == ["Zartis", "VGW"]


def test_edited_cv_fails_without_a_finished_base(task_engine):
    base_id = _seed(task_engine)  # queued, never generated
    cv_id = _edited(task_engine, base_id, summary="Mine.")

    with pytest.raises(generate_task.CvGenerationError):
        generate_task.generate_cv(cv_id)

    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.status == "failed" and "no longer exists" in cv.error


def test_the_whole_pipeline_ignores_overrides(task_engine, requests_seen):
    cv_id = _seed(task_engine)
    with session_factory(task_engine)() as session:
        vgw = _ids(task_engine)["VGW"]
        session.get(models.GeneratedCV, cv_id).overrides = {"summary": "Mine.", "roles": {str(vgw): "drop"}}
        session.commit()

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.summary == "Senior mobile engineer with React Native experience."
        assert [e["employer"] for e in cv.pipeline["main"]] == ["Zartis", "VGW"]
    assert len(requests_seen) == 3 + 4 + 1 + 4


def test_tailor_role_runs_the_pipelines_own_step(task_engine, requests_seen):
    cv_id = _seed(task_engine)
    with session_factory(task_engine)() as session:
        parsed = session.get(models.GeneratedCV, cv_id).job_parse_result
        old = session.scalar(select(models.WorkHistoryEntry).where(models.WorkHistoryEntry.employer == "Old Corp"))

        made = generate_task.tailor_role(session, parsed, old.id, "main")
        work_history = {
            "original_context": "Legacy shop. Nothing relevant, left because of complaints.",
            "original_tech": ["PHP"],
        }
        assert made.pop("cost") == pytest.approx(2 * 0.0002)  # context + tech call
        assert made.pop("calls") == 2
        assert (
            made
            == {
                "context": "Shipped tailored features. Improved performance.",
                "tech": ["TypeScript", "React Native"],
            }
            | work_history
        )
        early = generate_task.tailor_role(session, parsed, old.id, "early")
        assert (early.pop("cost"), early.pop("calls")) == (pytest.approx(0.0002), 1)
        assert early == {"context": "Maintained a legacy PHP shop."} | work_history
        with pytest.raises(LookupError):
            generate_task.tailor_role(session, parsed, 999_999, "main")
    assert len(requests_seen) == 2 + 1  # context + tech, then one condense call


def test_tailor_moved_role_task_stores_its_outcome(task_engine):
    cv_id = _seed(task_engine)
    with session_factory(task_engine)() as session:
        parsed_id = session.get(models.GeneratedCV, cv_id).job_parse_result_id
        old_id = session.scalar(select(models.WorkHistoryEntry.id).where(models.WorkHistoryEntry.employer == "Old Corp"))
        queued = {"status": "queued", "rq_job_id": "rq"}
        application = models.Application(
            job_parse_result_id=parsed_id,
            cv_overrides={
                "roles": {str(old_id): "main"},
                "tailored": {str(old_id): {"main": queued}, "999": {"main": queued}},
            },
        )
        session.add(application)
        session.commit()
        app_id = application.id

    made = generate_task.tailor_moved_role(app_id, old_id, "main")
    assert made["context"] == "Shipped tailored features. Improved performance."
    with pytest.raises(generate_task.CvGenerationError, match="LookupError"):
        generate_task.tailor_moved_role(app_id, 999, "main")  # the position is gone

    with session_factory(task_engine)() as session:
        overrides = session.get(models.Application, app_id).cv_overrides
        assert overrides["roles"] == {str(old_id): "main"}
        done = overrides["tailored"][str(old_id)]["main"]
        assert done["status"] == "done" and done["context"] == made["context"] and done["calls"] == 2
        failed = overrides["tailored"]["999"]["main"]
        assert failed["status"] == "failed" and "unknown position 999" in failed["error"]

        # Edits removed while it ran: nobody waits for the result any more, so it is dropped.
        session.get(models.Application, app_id).cv_overrides = None
        session.commit()
    generate_task.tailor_moved_role(app_id, old_id, "early")
    with session_factory(task_engine)() as session:
        assert session.get(models.Application, app_id).cv_overrides is None


def test_generate_cv_uses_the_cv_settings(task_engine):
    cv_id = _seed(task_engine)
    with session_factory(task_engine)() as session:
        session.add(models.CVSettings(id=1, consent_text="I agree to everything.", min_entries=3))
        session.commit()

    assert generate_task.generate_cv(cv_id)["status"] == "finished"

    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.pipeline["thresholds"]["min_entries"] == 3  # overrides the default of 2
        assert cv.pipeline["thresholds"]["max_entries"] == 5  # default kept
        # three roles listed in full now, the irrelevant one backfilled
        assert [e["employer"] for e in cv.pipeline["main"]] == ["Zartis", "VGW", "Old Corp"]
        assert "I agree to everything." in open(cv.tex_path, encoding="utf-8").read()


def test_generate_cv_falls_back_and_warns_when_calls_fail(task_engine, requests_seen):
    cv_id = _seed(task_engine)

    def flaky(request):
        body = json.loads(request.content)
        if request.url.path.endswith("/decisions"):
            return _handler(request)
        system = next(m["content"] for m in body["messages"] if m["role"] == "system")
        if "professional summary" in system or "Rewrite the context" in system:
            return httpx.Response(502, json={"error": {"message": "provider down"}})
        return _handler(request)

    task_engine.set_handler(flaky)
    result = generate_task.generate_cv(cv_id)

    assert result["status"] == "finished"
    assert "summary could not be generated; left empty" in result["warnings"]
    assert any(w.startswith("context of Senior Mobile Engineer @ VGW") for w in result["warnings"])
    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.summary == ""
        assert cv.pipeline["main"][1]["context"] == "Built pipelines. Led the app."  # original kept
        failed = session.scalars(select(models.OpenRouterUsage).where(models.OpenRouterUsage.status == "failed")).all()
        assert sum(u.calls for u in failed) == 2 * (2 + 1)  # two attempts for each of 2 contexts + 1 summary


def test_generate_cv_first_brings_the_work_journal_up_to_date(task_engine, requests_seen):
    """A role whose own context was cleared is described from its work journal, which is
    summarised (lazily) before the pipeline starts."""
    cv_id = _seed(task_engine)
    with session_factory(task_engine)() as session:
        vgw = session.scalar(select(models.WorkHistoryEntry).where(models.WorkHistoryEntry.employer == "VGW"))
        vgw.context = ""
        session.add(models.WorkJournalEntry(work_history_id=vgw.id, logged_on=date(2026, 11, 2), body="App in TypeScript."))
        session.commit()

    def with_journal(request):
        body = json.loads(request.content)
        if request.url.path.endswith("/decisions"):
            if "is_faithful" in body["questions"]:
                return httpx.Response(
                    200, json={"id": "d", "model": "jev", "answers": {"is_faithful": {"type": "noul", "noul": 0.9}}}
                )
            return _handler(request)
        user = body["messages"][-1]["content"]
        if "work-journal notes" in user:
            content = json.dumps({"summary": "Built the app.", "accomplishments": [], "tech": ["TypeScript"]})
        elif "monthly career log" in user:
            content = "Built the VGW app in TypeScript."
        else:
            return _handler(request)
        return httpx.Response(
            200, json={"id": "c", "model": "m", "choices": [{"message": {"role": "assistant", "content": content}}]}
        )

    task_engine.set_handler(with_journal)
    result = generate_task.generate_cv(cv_id)

    assert result["status"] == "finished" and result["warnings"] == []
    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        vgw = next(e for e in cv.pipeline["main"] if e["employer"] == "VGW")
        assert vgw["original_context"] == "Built the VGW app in TypeScript."
        # Its own technologies are kept: the journal's are used only while they are empty.
        assert vgw["original_tech"] == "React Native, TypeScript, Jest"
    # month + faithful, description, then the usual pipeline
    assert len(requests_seen) == 3 + 3 + 4 + 1 + 4


def test_generate_cv_marks_failure_and_reraises(task_engine):
    cv_id = _seed(task_engine, details=False)

    with pytest.raises(generate_task.CvGenerationError, match="first and last name"):
        generate_task.generate_cv(cv_id)

    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.status == "failed"
        assert cv.error.startswith("CvGenerationError: missing candidate details")
        assert cv.finished_at is not None


def test_generate_cv_fails_when_latex_fails(task_engine):
    from app.tasks.latex import LatexCompileError

    cv_id = _seed(task_engine)

    def broken(*_a, **_k):
        raise LatexCompileError("pdflatex pass 1/2 exited with code 1\n! Undefined control sequence.")

    task_engine.set_compile(broken)
    with pytest.raises(LatexCompileError):
        generate_task.generate_cv(cv_id)
    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        assert cv.status == "failed"
        assert "Undefined control sequence" in cv.error
        assert cv.tex_path is None  # nothing recorded for a failed run
        assert (task_engine.cv_root / str(cv_id) / "cv.tex").is_file()  # but kept for debugging


def test_generate_cv_without_work_history(task_engine):
    cv_id = _seed(task_engine, history=False)
    with pytest.raises(generate_task.CvGenerationError, match="missing work history"):
        generate_task.generate_cv(cv_id)


def test_generate_cv_unknown_row(task_engine):
    with pytest.raises(ValueError, match="unknown generated cv"):
        generate_task.generate_cv(999)


def test_generate_cv_is_a_noop_when_already_finished(task_engine, requests_seen):
    cv_id = _seed(task_engine)
    with session_factory(task_engine)() as session:
        cv = session.get(models.GeneratedCV, cv_id)
        cv.status = "finished"
        cv.pdf_path = "/x/cv.pdf"
        session.commit()
    assert generate_task.generate_cv(cv_id)["pdf_path"] == "/x/cv.pdf"
    assert requests_seen == []


def test_load_roles_groups_promotions_into_a_tenure(db_session):
    def job(start, role, transition=None, end=None, employer="Acme"):
        return models.WorkHistoryEntry(
            date_start=start, date_end=end, employer=employer, role=role, tech=[], transition=transition
        )

    first = job(date(2018, 1, 1), "Engineer", end=date(2020, 12, 31))
    second = job(date(2021, 1, 1), "Senior Engineer", "promotion", end=date(2022, 12, 31))
    third = job(date(2023, 1, 1), "Lead", "role_change")
    other = job(date(2016, 1, 1), "Dev", end=date(2017, 12, 31), employer="Beta")
    db_session.add_all([first, second, third, other])
    db_session.commit()

    roles = generate_task.load_roles(db_session, today=date(2026, 1, 1))
    assert {r.role: (r.tenure, r.transition) for r in roles} == {
        "Lead": (first.id, "role_change"),
        "Senior Engineer": (first.id, "promotion"),
        "Engineer": (first.id, None),
        "Dev": (None, None),
    }


def test_entries_kept_out_of_the_cv_are_left_out_of_it(db_session):
    def entry(kind, start, role, *, hidden=False, end=None, employer="Acme", transition=None):
        return models.WorkHistoryEntry(
            kind=kind,
            date_start=start,
            date_end=end,
            employer=employer,
            role=role,
            tech=[],
            transition=transition,
            exclude_from_cv=hidden,
        )

    job = models.WorkHistoryEntry.KIND_JOB
    first = entry(job, date(2018, 1, 1), "Engineer", end=date(2020, 12, 31))
    middle = entry(job, date(2021, 1, 1), "Senior", hidden=True, end=date(2022, 12, 31), transition="promotion")
    third = entry(job, date(2023, 1, 1), "Lead", transition="promotion")
    side_project = entry(job, date(2024, 1, 1), "Maintainer", hidden=True, employer="Own project")
    db_session.add_all(
        [
            first,
            middle,
            third,
            side_project,
            entry("education", date(2010, 1, 1), "BSc CS", end=date(2014, 1, 1)),
            entry("education", date(2015, 1, 1), "Bootcamp", hidden=True, end=date(2015, 6, 1)),
            entry("certificate", date(2019, 1, 1), "CKA", employer=""),
            entry("certificate", date(2025, 6, 1), "React course", hidden=True),
        ]
    )
    db_session.commit()
    today = date(2026, 1, 1)

    roles = generate_task.load_roles(db_session, today=today)
    # The hidden role is skipped: the lead role continues the latest listed role at Acme.
    assert {r.role: (r.tenure, r.transition) for r in roles} == {
        "Lead": (first.id, "promotion"),
        "Engineer": (first.id, None),
    }

    blocks = generate_task.load_education(db_session, today=today)
    assert [e["degree"] for e in blocks["education"]] == ["BSc CS"]
    assert blocks["certifications"] == ["CKA (Jan 2019)"]

    # Their work journals still feed job scoring, so they are still refreshed.
    journal_ids = {r.id for r in generate_task.load_journal_roles(db_session, today=today)}
    assert {middle.id, side_project.id} <= journal_ids
