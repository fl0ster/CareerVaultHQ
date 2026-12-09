# CareerVaultHQ job repository. Build from the repository root:
#   docker build -f job-repository/Dockerfile -t careervaulthq-job-repository .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

# The shared packages first, so their requirements are satisfied locally and never looked
# up on PyPI.
COPY packages/jobparse /opt/jobparse
COPY packages/jobsources /opt/jobsources
RUN pip install /opt/jobparse /opt/jobsources && rm -rf /opt/jobparse /opt/jobsources

COPY job-repository/pyproject.toml ./
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > requirements.txt \
    && pip install -r requirements.txt \
    && rm requirements.txt

COPY job-repository/careervault_job_repository ./careervault_job_repository

ENV JOB_REPOSITORY_DB=sqlite:////data/job-repository.db \
    JOB_SOURCES_DIR=/sources \
    PORT=8100

# uid 1001, like the scraper image: a bundled scraper reads /data/ingest-token (mode 0600).
RUN useradd --system --uid 1001 --create-home repository \
    && mkdir -p /data /sources && chown repository:repository /data
USER repository
VOLUME ["/data"]
EXPOSE 8100
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8100\")}/healthz', timeout=4)"
CMD ["python", "-m", "careervault_job_repository"]
