// Crucible's view of the packages/zod vitest project: zod's own project
// config unchanged, with the typecheck switched by CRUCIBLE_TYPECHECK:
//   on (default)  the tests and their typecheck, as zod runs them
//   only          the typecheck alone
//   off           the tests alone
// vitest passes no typecheck option from the command line to a project, so
// the switch lives here. Baked into the verifier image by
// templates/zod/tests/Dockerfile.j2; git ignores it there.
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
          typecheck: { ...test.typecheck, enabled: mode !== "off", only: mode === "only" },
        },
      },
    ],
  },
});
