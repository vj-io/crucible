# Separate verifier image for jsoncpp tasks: the pristine checkout at one
# commit, configured and built (config `install`), so test.sh only rebuilds
# what the agent changed. Harbor re-materialises the artifact dirs
# (src/lib_json, include/json) from the agent container on top of this
# image before test.sh runs; everything else stays pristine. python3 runs
# the upstream reader/writer script, test.sh's harness and grade.py.
#
# Keep the base image, commit and build flags identical to
# environment/Dockerfile.
FROM debian:bookworm-20251117-slim@sha256:b4aa902587c2e61ce789849cb54c332b0400fe27b1ee33af4669e1f7e7c3e22f

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates build-essential cmake ninja-build python3 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git init -q . \
 && git remote add origin https://github.com/open-source-parsers/jsoncpp \
 && git fetch -q --depth 1 origin 8519b8381f3c741ad1421f88237b1deda0b11412 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "8519b8381f3c741ad1421f88237b1deda0b11412"

RUN cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug -DJSONCPP_WITH_TESTS=ON -DJSONCPP_WITH_POST_BUILD_UNITTEST=OFF -DBUILD_STATIC_LIBS=OFF -DBUILD_OBJECT_LIBS=OFF && cmake --build build

COPY . /tests/
