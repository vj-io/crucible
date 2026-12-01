# Separate verifier image: a pristine copy of the baseline plus the hidden
# tests. Harbor re-materialises the artifacts declared in task.toml
# (/app/src) from the agent container on top of this image before test.sh
# runs. Everything needed to grade is baked in; test.sh needs no network.
#
# Keep the base image, commit and pytest pin identical to
# environment/Dockerfile.
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

RUN apt-get update \
 && apt-get install -y --no-install-recommends git less \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git init -q . \
 && git remote add origin https://github.com/pallets/click \
 && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

RUN pip install --no-cache-dir -e . "pytest==9.2.0"

COPY . /tests/
