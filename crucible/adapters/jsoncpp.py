"""Adapter for open-source-parsers/jsoncpp (C++, CMake, ctest). Baseline stage only."""

from __future__ import annotations

from crucible.adapters.baseline_only import BaselineOnlyAdapter


class JsoncppAdapter(BaselineOnlyAdapter):
    name = "jsoncpp"
    language = "cpp"
    runner_log = "ctest.log"

    def test_command(self, junit_path: str) -> list[str]:
        # The tree is configured and built at image build time (config `install`).
        return [
            "ctest",
            "--test-dir",
            "build",
            "--output-on-failure",
            "--output-junit",
            junit_path,
        ]
