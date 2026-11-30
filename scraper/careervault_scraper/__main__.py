"""``python -m careervault_scraper``: serve the API (and its scheduler) with uvicorn."""

import logging
import os

import uvicorn


def main() -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(
        "careervault_scraper.api:app",
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8100")),
        workers=1,  # the scheduler must run exactly once
    )


if __name__ == "__main__":
    main()
