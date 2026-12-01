# Drop-in scraper sources

Put a `<key>.py` source module here to add a job board without rebuilding the scraper image.
This folder is mounted read-only into the `scraper` container at `/sources`. A file with the
same key as a built-in source replaces it. The module contract is in
`scraper/careervault_scraper/sources/__init__.py`.
