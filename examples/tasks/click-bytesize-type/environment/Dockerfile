# Agent environment: pallets/click at the pinned baseline commit (8.5.1).
# Nothing from tests/ or solution/ may be copied into this image.
#
# TODO(day 1): pin the base image by digest, e.g.
#   docker buildx imagetools inspect python:3.12-slim-bookworm
#   FROM python:3.12-slim-bookworm@sha256:<digest>
FROM python:3.12-slim-bookworm

# git: used by the agent and by solution/solve.sh (git apply).
# less: 24 upstream pager tests fail without it.
RUN apt-get update \
 && apt-get install -y --no-install-recommends git less \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Fetch exactly one commit: reproducible, small, and no later upstream
# history for an agent to read.
RUN git init -q . \
 && git remote add origin https://github.com/pallets/click.git \
 && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

RUN pip install --no-cache-dir -e . "pytest==9.2.0"
