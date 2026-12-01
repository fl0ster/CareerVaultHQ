# careervault-jobparse

User-independent parsing of job postings, shared by the CareerVaultHQ app (`backend/`) and
the scraper service. Pure Python with no dependencies: no database, no HTTP client, no settings.

- `careervault_jobparse.text`: salary, work mode, company-name normalisation and
  similarity, technology keys and dedupe.
- `careervault_jobparse.enrich`: LLM extractions (technologies, interview steps). The
  caller passes an `LlmClient` (see `enrich/llm.py`), which maps the call names to its own
  models and records the calls. The app's is `app.services.openrouter.OpenRouterLlm`.

Boundary: this package imports neither `app` nor the scraper. Both of them may import it.

```sh
pip install -e ".[dev]" && pytest && ruff check .
```
