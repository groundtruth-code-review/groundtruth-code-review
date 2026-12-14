# syntax=docker/dockerfile:1
#
# The optional server-mode ingest API (docs/server-mode-design.md). Separate
# from the top-level Dockerfile on purpose: that one builds the CLI image
# every CI adapter runs, and gates it by running the full test suite inside
# the build -- which this image can't do the same way, since tests/server
# needs a real, running Postgres that a Docker build has no service
# container to provide. CI proves this image's code with a real Postgres
# (the server-test job); this Dockerfile only packages what CI already
# proved.
#
# Required production environment variables:
#   GROUNDTRUTH_DB_URL         Postgres DSN (or DATABASE_URL)
#   GROUNDTRUTH_INGEST_TOKEN   Bearer token; server fails closed (503) if unset
#                              unless GROUNDTRUTH_ALLOW_UNAUTHENTICATED=1
# Optional tuning / hardening environment variables:
#   GROUNDTRUTH_DB_POOL_MIN    Minimum pool size (default: 1)
#   GROUNDTRUTH_DB_POOL_MAX    Maximum pool size (default: 10)
#   GROUNDTRUTH_MAX_BODY_BYTES Max request body bytes (default: 5242880 / 5 MiB)

FROM python:3.11-slim AS base

WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

RUN pip install --no-cache-dir ".[server]"

# Run as a non-root user
RUN useradd --create-home --uid 10001 server
USER server

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; port = os.environ.get('GROUNDTRUTH_SERVER_PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=3)"]

ENTRYPOINT ["groundtruth-server"]
