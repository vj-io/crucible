# Agent environment: pallets/click at the pinned baseline commit.
# Nothing from tests/ or solution/ may be copied into this image
# (harbor lint rule: agent-image-test-leak).
#
# The base image is pinned by digest (harbor lint rule: unpinned-image).
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

# git: used by the agent and by solution/solve.sh (git apply).
# less: 24 upstream pager tests fail without it.
RUN apt-get update \
 && apt-get install -y --no-install-recommends git less \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Fetch exactly one commit: reproducible, small, and no later upstream
# history for an agent to read.
RUN git init -q . \
 && git remote add origin https://github.com/pallets/click \
 && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

RUN pip install --no-cache-dir -e . "pytest==9.2.0"

# The agent runs as an unprivileged user that owns the checkout (harbor lint
# rule: root-agent). solution/solve.sh runs as this user too.
RUN useradd --create-home --uid 1000 agent \
 && chown -R agent:agent /app
