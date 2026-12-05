# Agent environment: colinhacks/zod at the pinned baseline commit, with its
# dependencies installed from the lockfile.
# Nothing from tests/ or solution/ may be copied into this image
# (harbor lint rule: agent-image-test-leak).
#
# The base image is pinned by digest (harbor lint rule: unpinned-image).
FROM node:24.11.1-bookworm-slim@sha256:48abc13a19400ca3985071e287bd405a1d99306770eb81d61202fb6b65cf0b57

# git: used by the agent and by solution/solve.sh (git apply).
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates python3 \
 && rm -rf /var/lib/apt/lists/*

RUN npm install -g pnpm@10.12.1

# The agent runs as an unprivileged user that owns the checkout (harbor lint
# rule: root-agent); solution/solve.sh runs as this user too. The node image's
# own user holds uid 1000, so it gives way to "agent".
RUN userdel --remove node \
 && useradd --create-home --uid 1000 agent \
 && mkdir /app \
 && chown agent:agent /app

USER agent
WORKDIR /app

# Fetch exactly one commit: reproducible, small, and no later upstream
# history for an agent to read. The install runs as the agent, so the agent
# owns node_modules without a second copy of it in another layer.
RUN git init -q . \
 && git remote add origin https://github.com/colinhacks/zod \
 && git fetch -q --depth 1 origin e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653"

RUN pnpm install --frozen-lockfile
