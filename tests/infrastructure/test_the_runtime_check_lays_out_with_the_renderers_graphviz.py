"""`check-diagram-runtime` asks PlantUML for its version with the Graphviz every drawing uses.

The image carries Graphviz where `get-diagram-runtime` builds it, beside the project and not on `PATH`.
Drawings found it (`find_graphviz_dot`, handed to PlantUML as `GRAPHVIZ_DOT`), but `-version` was run
without it, and PlantUML's `-version` checks dot: in the image it answered "Dot executable does not
exist" and the check failed on a runtime that draws.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.infrastructure.rendering import plantuml_runner


def test_the_version_is_asked_with_the_graphviz_drawings_use(monkeypatch: pytest.MonkeyPatch) -> None:
    dot = Path("/opt/beside-the-project/graphviz/bin/dot")
    asked: dict[str, object] = {}

    def run(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        asked.update(options)
        return subprocess.CompletedProcess(command, 0, "PlantUML version 1", "")

    monkeypatch.setattr(plantuml_runner, "find_graphviz_dot", lambda: dot)
    monkeypatch.setattr(plantuml_runner.subprocess, "run", run)

    assert plantuml_runner.plantuml_version(Path("plantuml.jar")) == (0, "PlantUML version 1")
    environment = asked["env"]
    assert isinstance(environment, dict) and environment["GRAPHVIZ_DOT"] == str(dot)


def test_without_a_graphviz_the_environment_is_inherited(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: dict[str, object] = {}

    def run(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        asked.update(options)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(plantuml_runner, "find_graphviz_dot", lambda: None)
    monkeypatch.setattr(plantuml_runner.subprocess, "run", run)

    plantuml_runner.plantuml_version(Path("plantuml.jar"))
    assert asked["env"] is None
