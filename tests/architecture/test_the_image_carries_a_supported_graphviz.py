"""The image carries the Graphviz the product declares, and everything that states a Graphviz agrees with it.

The release image installed Debian trixie's Graphviz, 2.42.4, below the 2.49.0 the product states as its
minimum, and it crashed laying out shapes 14.1 draws. Nothing compared the two: the minimum was a literal in
two commands and the installation guide, and the image's version was whatever the distribution shipped.

The Graphviz to build is declared once, in `get-diagram-runtime` (`GRAPHVIZ_VERSION`, with the source
digest it verifies), and so is the minimum (`GRAPHVIZ_MIN_VERSION`). The image builds it with that command,
so its version is the declared one; this holds the Dockerfile to doing so, the declared version to the
minimum, and the licence register and the installation guide to both.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.infrastructure.bootstrap import check_diagram_runtime
from src.infrastructure.bootstrap.get_diagram_runtime import GRAPHVIZ_MIN_VERSION, GRAPHVIZ_VERSION

_ROOT = Path(__file__).resolve().parents[2]
_DOCKERFILE = (_ROOT / "Dockerfile").read_text(encoding="utf-8")


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _stage(name: str) -> str:
    """The Dockerfile's stage *name*, from its `FROM … AS name` to the next `FROM`."""
    match = re.search(rf"^FROM\s+\S+\s+AS\s+{name}\s*$(.*?)(?=^FROM\s|\Z)", _DOCKERFILE, re.MULTILINE | re.DOTALL)
    assert match is not None, f"the Dockerfile has no stage {name!r}"
    return match.group(1)


def test_the_builder_builds_the_declared_graphviz_from_source() -> None:
    assert re.search(r"get-diagram-runtime\s+--graphviz-mode\s+source", _stage("builder"))


def test_the_runtime_carries_that_graphviz_and_no_distribution_one() -> None:
    runtime = _stage("runtime")
    assert "COPY --from=builder /app/tools/graphviz /app/tools/graphviz" in runtime
    installed = re.findall(r"apt-get install[^&]*", runtime)
    assert installed and not any(re.search(r"\bgraphviz\b", step) for step in installed), installed


def test_the_declared_graphviz_is_at_least_the_minimum() -> None:
    assert _version(GRAPHVIZ_VERSION) >= _version(GRAPHVIZ_MIN_VERSION)


def test_the_runtime_check_holds_the_declared_minimum() -> None:
    assert check_diagram_runtime.arguments().parse_args([]).min_graphviz == GRAPHVIZ_MIN_VERSION


def test_the_licence_register_records_the_graphviz_the_image_builds() -> None:
    register = json.loads((_ROOT / "licenses" / "native.json").read_text(encoding="utf-8"))
    graphviz = next(component for component in register["components"] if component["name"] == "Graphviz")
    assert graphviz["version"] == GRAPHVIZ_VERSION


def test_the_installation_guide_states_the_minimum() -> None:
    guide = (_ROOT / "docs" / "02-installation.md").read_text(encoding="utf-8")
    assert re.search(rf"^\| Graphviz \| {re.escape(GRAPHVIZ_MIN_VERSION)} \|", guide, re.MULTILINE)
