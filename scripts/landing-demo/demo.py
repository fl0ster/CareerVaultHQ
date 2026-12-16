"""Run the real app on demo data, for recording the landing-page clips.

    uv run --project backend python scripts/landing-demo/demo.py seed [--empty] [--db NAME]
    uv run --project backend python scripts/landing-demo/demo.py api    [--db NAME] [--port 8010]
    uv run --project backend python scripts/landing-demo/demo.py worker [--db NAME]
    uv run --project backend python scripts/landing-demo/demo.py reset-incoming | incoming [--db NAME]

Each database (``--db``, default ``full``) lives with its files under ``.state/<name>/``
next to this script, apart from any real install: its own SQLite file, CV folders and Redis
queue. The API serves the built frontend (``npm run build`` in ``frontend/``), so the app is
at ``http://localhost:<port>/``. ``reset-incoming`` and ``incoming`` stage the jobs clip: the
first undoes what an earlier take did with the incoming jobs, the second queues them for
scoring as a feed sync would. Every LLM call is answered by ``fake_llm`` from the demo
data: nothing goes to OpenRouter and nothing costs anything.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent.parent / "backend"
STATE = HERE / ".state"


def configure(db: str, port: int) -> Path:
    """Point the app's settings at the demo database ``db``; returns its folder."""
    state = STATE / db
    state.mkdir(parents=True, exist_ok=True)
    env = {
        "DATABASE_URL": f"sqlite:///{state / 'careervault.db'}",
        "CV_ROOT": str(state / "cv"),
        "CV_IMPORT_UPLOAD_ROOT": str(state / "cv_import"),
        "LATEX_UPLOAD_ROOT": str(state / "uploads"),
        "LATEX_JOBS_ROOT": str(state / "jobs"),
        # A Redis database and queue of its own, so no other worker picks up its jobs.
        "REDIS_URL": os.environ.get("LANDING_DEMO_REDIS", "redis://localhost:6379/9"),
        "QUEUE_NAME": f"landing-demo-{db}",
        "OPENROUTER_API_KEY": "landing-demo",
        "OPENROUTER_MODELS_FILE": str(state / "no-llm-models.toml"),
        "UPDATE_CHECK": "false",
        # The feed's jobs are scored one every few seconds; quicker here, so the jobs clip
        # shows a whole sync arriving.
        "FEED_EVALUATION_INTERVAL_SECONDS": "2.4",
        "CORS_ORIGINS": f"http://localhost:{port}",
    }
    os.environ.update(env)
    for path in (HERE, BACKEND):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    return state


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("seed", "api", "worker", "reset-incoming", "incoming"))
    parser.add_argument("--db", default="full", help="demo database name (default: full)")
    parser.add_argument("--port", type=int, default=8010, help="API port (default: 8010)")
    parser.add_argument("--empty", action="store_true", help="seed: leave the database empty (first-run wizard)")
    args = parser.parse_args(argv)

    if args.command == "seed":
        shutil.rmtree(STATE / args.db, ignore_errors=True)
    configure(args.db, args.port)

    import fake_llm

    fake_llm.install()

    if args.command == "seed":
        import seed

        seed.run(empty=args.empty)
    elif args.command in ("reset-incoming", "incoming"):
        import seed

        seed.reset_incoming()
        if args.command == "incoming":
            seed.enqueue_incoming()
    elif args.command == "api":
        import uvicorn

        from app.integrations.scraper.client import get_scraper
        from app.main import app
        from tests.fake_scraper import FakeScraper

        # A job feed that answers and has nothing new: the Jobs page shows no "can't reach
        # the scraper" notice, and the seeded jobs are all there is.
        scraper = FakeScraper()
        app.dependency_overrides[get_scraper] = lambda: scraper
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    else:
        # An offer's career-growth assessment takes a few seconds here, as with a real model.
        os.environ.setdefault("LANDING_DEMO_GROWTH_DELAY", "8")
        from rq import SimpleWorker

        from app.config import get_settings
        from app.db import init_db
        from app.queue import TenantJob, TenantQueue, feed_queue_for, get_redis

        init_db()
        connection = get_redis()
        queue = TenantQueue(get_settings().queue_name, connection=connection)
        # SimpleWorker: no fork per job, so the fake LLM installed above is what runs (and
        # macOS does not complain about forking).
        worker = SimpleWorker([queue, feed_queue_for(queue)], connection=connection, job_class=TenantJob)
        worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
