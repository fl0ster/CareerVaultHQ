# picajob-jobsources

This package holds the job-board source modules (`pica_jobsources.sources`), the generic
job-page parser (`generic`), plain page fetching (`fetch`) and `parse.parse_page`. The scraper
uses each source's fetch hooks and the job repository its parse hooks.

Drop-in sources are read from `JOB_SOURCES_DIR` (default `/sources`). The module contract is
in `pica_jobsources/sources/__init__.py`.

```sh
pip install -e ../jobparse -e ".[dev]"
pytest && ruff check .
```
