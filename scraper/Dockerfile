# CareerVaultHQ scraper. Build from the repository root:
#   docker build -f scraper/Dockerfile -t careervaulthq-scraper .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

# The shared parsing package first, so the "careervault-jobparse" requirement is satisfied
# locally and never looked up on PyPI.
COPY packages/jobparse /opt/jobparse
RUN pip install /opt/jobparse && rm -rf /opt/jobparse

COPY scraper/pyproject.toml ./
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > requirements.txt \
    && pip install -r requirements.txt \
    && rm requirements.txt

# The managed service's Postgres driver (the "postgres" extra), kept out of the Pi image: no
# armv7 wheels, and the Pi runs on SQLite.
ARG TARGETARCH
RUN if [ "$TARGETARCH" != "arm" ]; then pip install "psycopg[binary]>=3.2"; fi

COPY scraper/careervault_scraper ./careervault_scraper

ENV SCRAPER_DB=sqlite:////data/scraper.db \
    SCRAPER_EXTRA_SOURCES_DIR=/sources \
    PORT=8100

RUN useradd --system --uid 1001 --create-home scraper \
    && mkdir -p /data /sources && chown scraper:scraper /data
USER scraper
VOLUME ["/data"]
EXPOSE 8100
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8100\")}/healthz', timeout=4)"
CMD ["python", "-m", "careervault_scraper"]
