# Drop-in job sources

Put a `<key>.py` source module here to add a job board without rebuilding the images. This
folder is mounted read-only at `/sources` into the `scraper` container, which uses the fetch
hooks, and into the `job-repository` container, which uses the parse hooks. A file with the
same key as a built-in source replaces it. The module contract is in
`packages/jobsources/careervault_jobsources/sources/__init__.py`. Import helpers from
`careervault_jobsources` (`fetch`, `sources._helpers`); before the split they were in
`careervault_scraper`.
