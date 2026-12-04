# Agent environment: open-source-parsers/jsoncpp at the pinned baseline commit, configured
# and built exactly as in the verifier image, so `cmake --build build` only
# rebuilds what the agent changed.
# Nothing from tests/ or solution/ may be copied into this image
# (harbor lint rule: agent-image-test-leak).
#
# The base image is pinned by digest (harbor lint rule: unpinned-image).
FROM debian:bookworm-20251117-slim@sha256:b4aa902587c2e61ce789849cb54c332b0400fe27b1ee33af4669e1f7e7c3e22f

# git: used by the agent and by solution/solve.sh (git apply).
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates build-essential cmake ninja-build python3 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Fetch exactly one commit: reproducible, small, and no later upstream
# history for an agent to read.
RUN git init -q . \
 && git remote add origin https://github.com/open-source-parsers/jsoncpp \
 && git fetch -q --depth 1 origin 8519b8381f3c741ad1421f88237b1deda0b11412 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "8519b8381f3c741ad1421f88237b1deda0b11412"

RUN cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug -DJSONCPP_WITH_TESTS=ON -DJSONCPP_WITH_POST_BUILD_UNITTEST=OFF -DBUILD_STATIC_LIBS=OFF -DBUILD_OBJECT_LIBS=OFF && cmake --build build

# The agent runs as an unprivileged user that owns the checkout and its
# build directory (harbor lint rule: root-agent). solution/solve.sh runs as
# this user too.
RUN useradd --create-home --uid 1000 agent \
 && chown -R agent:agent /app
