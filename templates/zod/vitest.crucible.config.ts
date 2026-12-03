// Crucible's view of the packages/zod vitest project: zod's own project
// config, with the typecheck the verifier chooses (CRUCIBLE_TYPECHECK):
//   on (default)  the tests and the typecheck of the v4 tests
//   only          the typecheck of the v4 tests alone
//   off           the tests alone, no typecheck
// vitest does not pass typecheck options from the command line to a project.
// The typecheck covers the v4 test files and compiles only them and what they
// import (tsconfig.crucible.json): the whole project, v3 included, needs more
// memory than the verifier's 2 GB container has. Baked into the verifier
// image by templates/zod/tests/Dockerfile.j2; git ignores it there.
import { defineConfig } from "vitest/config";
import zod from "./packages/zod/vitest.config.ts";

const mode = process.env.CRUCIBLE_TYPECHECK ?? "on";
const { projects: _, ...test } = zod.test ?? {};

export default defineConfig({
  test: {
    watch: false,
    projects: [
      {
        ...zod,
        root: "./packages/zod",
        test: {
          ...test,
          name: "zod",
          typecheck: {
            ...test.typecheck,
            enabled: mode !== "off",
            only: mode === "only",
            include: ["src/v4/**/*.test.ts"],
            tsconfig: "./tsconfig.crucible.json",
          },
        },
      },
    ],
  },
});
