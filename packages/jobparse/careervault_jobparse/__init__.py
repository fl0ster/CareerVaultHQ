"""User-independent job-posting parsing shared by the CareerVaultHQ app and its scraper.

Pure Python: no database, no HTTP client and no settings, so both the app (``backend/app``)
and the scraper service can depend on it without depending on each other.

- ``careervault_jobparse.text``: deterministic parsing of a posting's text (salary, work
  mode, company-name normalisation).
- ``careervault_jobparse.enrich``: LLM extractions (technologies, interview steps). The
  caller injects the LLM through the ``LlmClient`` protocol.
"""
