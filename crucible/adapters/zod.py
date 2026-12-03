"""Adapter for colinhacks/zod (TypeScript, pnpm, vitest). Baseline stage only."""

from __future__ import annotations

from crucible.adapters.baseline_only import BaselineOnlyAdapter

PNPM_VERSION = "10.12.1"  # the repository's own packageManager pin


class ZodAdapter(BaselineOnlyAdapter):
    name = "zod"
    language = "typescript"
    runner_log = "vitest.log"
    dockerfile_extra = {"pnpm_version": PNPM_VERSION}

    def test_command(self, junit_path: str) -> list[str]:
        return [
            "pnpm",
            "exec",
            "vitest",
            "run",
            "--reporter=junit",
            f"--outputFile.junit={junit_path}",
        ]
