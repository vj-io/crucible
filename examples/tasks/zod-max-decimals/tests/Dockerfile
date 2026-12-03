# Separate verifier image for zod tasks: a pristine checkout at one commit,
# dependencies installed from the lockfile, plus python3 for grade.py. Harbor
# copies the artifacts declared in task.toml (/app/packages/zod/src) from the
# agent container over this image; test.sh then restores every test file in
# it. Everything needed to grade is baked in; test.sh needs no network.
#
# Keep the base image, commit and pnpm pin identical to environment/Dockerfile.
FROM node:24.11.1-bookworm-slim@sha256:48abc13a19400ca3985071e287bd405a1d99306770eb81d61202fb6b65cf0b57

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates python3 \
 && rm -rf /var/lib/apt/lists/*

RUN npm install -g pnpm@10.12.1

WORKDIR /app

RUN git init -q . \
 && git remote add origin https://github.com/colinhacks/zod \
 && git fetch -q --depth 1 origin e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653 \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653"

RUN pnpm install --frozen-lockfile

# The vitest config the verifier runs (templates/zod/vitest.crucible.config.ts:
# zod's own packages/zod project with the typecheck test.sh chooses per pass)
# and the tsconfig of that typecheck (templates/zod/tsconfig.crucible.json:
# the v4 tests). Git ignores both, so the pristine-tree check does not see them.
RUN printf '%s\n' '// Crucible'"'"'s view of the packages/zod vitest project: zod'"'"'s own project' '// config, with the typecheck the verifier chooses (CRUCIBLE_TYPECHECK):' '//   on (default)  the tests and the typecheck of the v4 tests' '//   only          the typecheck of the v4 tests alone' '//   off           the tests alone, no typecheck' '// vitest does not pass typecheck options from the command line to a project.' '// The typecheck covers the v4 test files and compiles only them and what they' '// import (tsconfig.crucible.json): the whole project, v3 included, needs more' '// memory than the verifier'"'"'s 2 GB container has. Baked into the verifier' '// image by templates/zod/tests/Dockerfile.j2; git ignores it there.' 'import { defineConfig } from "vitest/config";' 'import zod from "./packages/zod/vitest.config.ts";' '' 'const mode = process.env.CRUCIBLE_TYPECHECK ?? "on";' 'const { projects: _, ...test } = zod.test ?? {};' '' 'export default defineConfig({' '  test: {' '    watch: false,' '    projects: [' '      {' '        ...zod,' '        root: "./packages/zod",' '        test: {' '          ...test,' '          name: "zod",' '          typecheck: {' '            ...test.typecheck,' '            enabled: mode !== "off",' '            only: mode === "only",' '            include: ["src/v4/**/*.test.ts"],' '            tsconfig: "./tsconfig.crucible.json",' '          },' '        },' '      },' '    ],' '  },' '});' > vitest.crucible.config.ts \
 && printf '%s\n' '{' '  "extends": "./tsconfig.test.json",' '  "include": ["src/v4/**/*.test.ts"]' '}' > packages/zod/tsconfig.crucible.json \
 && printf '%s\n' vitest.crucible.config.ts packages/zod/tsconfig.crucible.json >> .git/info/exclude

COPY . /tests/
