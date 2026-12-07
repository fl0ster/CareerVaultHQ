"""``python -m careervault_scraper``: serve the API (and its scheduler) with uvicorn.

``python -m careervault_scraper admin reset-password <username>``: create that config page
admin, or give it a new password, and print the password (``admin_auth``).
"""

import logging
import os
import sys

import uvicorn

USAGE = "usage: python -m careervault_scraper [admin reset-password <username>]"


def admin(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "reset-password":
        print(USAGE, file=sys.stderr)
        return 2
    from careervault_scraper.admin_auth import reset_password
    from careervault_scraper.db import init_db, session_factory

    init_db()
    with session_factory()() as session:
        try:
            password = reset_password(session, argv[1])
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
    print(f"{argv[1]}'s new password (shown once): {password}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["admin"]:
        return admin(argv[1:])
    if argv:
        print(USAGE, file=sys.stderr)
        return 2
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(
        "careervault_scraper.api:app",
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8100")),
        workers=1,  # the scheduler must run exactly once
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
