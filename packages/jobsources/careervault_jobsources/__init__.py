"""CareerVaultHQ job-board sources (``careervault_jobsources.sources``), the generic page
parser and plain page fetching. The scraper uses a source's ``fetch_*`` hooks and the job
repository its ``parse_*`` hooks, so both agree on how a board works."""
