"""The fixture grown by a factor: the content that makes an answer grow, added to a built workspace.

R.8 of the response contract holds two claims a fixture of one of everything cannot test: no read
answers above its class budget when the model is larger, and no `item` or `catalog` answer grows with
it. This adds, per unit of `factor`, the shapes that made answers grow in the evaluation that set the
budgets:

* **one hub** serving every grown component, so a neighbourhood, a connection list and an FMEA row's
  common-cause draft grow with the siblings;
* **components, data objects and decisions** in the numbers a list grows by;
* **an FMEA analysis** (`fmea_grown_store.grow`) whose rows bind to the grown components, three
  failure modes each, so the matrix and every per-node read see rows that share a provider.

Architecture is written through the product's write tools, as the fixture is, one artifact at a time
(`artifact_bulk_write` verifies the whole repository per batch, which is what made the evaluation's
10x build slow); the assurance half runs as a child for the fixture's reason — see
`fixture_workspace._arch_assurance`. Nothing here asserts a count: the gate compares sizes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.quality.fixture_workspace import _ADR_BODY, FixtureWorkspace, _git, _python_child, _wrote  # noqa: E402

#: How much larger the grown fixture is than the base one (EVAL-response-sizes §5: N = 4).
GROWTH_FACTOR = 4
#: Per unit of growth: components the hub serves, data objects, decisions, and FMEA rows.
_COMPONENTS, _DATA_OBJECTS, _DECISIONS, _FMEA_ROWS = 10, 3, 2, 5


def grow_fixture_workspace(workspace: FixtureWorkspace, factor: int = GROWTH_FACTOR) -> None:
    """Add `factor` units of growth to `workspace`, before a backend serves it."""
    from src.infrastructure.mcp import mcp_artifact_server as write

    where = str(workspace.engagement_root)

    def entity(artifact_type: str, name: str) -> str:
        return _wrote(write.artifact_create_entity(
            artifact_type=artifact_type, name=name, summary=f"{name}, grown for the response-budget gate.",
            dry_run=False, repo_root=where,
        ), name)

    hub = entity("application-component", "Grown Hub Component")
    components = [entity("application-component", f"Grown Component {i:03d}") for i in range(_COMPONENTS * factor)]
    for component in components:
        _wrote(write.artifact_add_connection(
            source_entity=hub, connection_type="archimate-serving", target_entity=component,
            dry_run=False, repo_root=where,
        ), "grown serving connection")
    for index in range(_DATA_OBJECTS * factor):
        entity("data-object", f"Grown Data Object {index:03d}")
    for index in range(_DECISIONS * factor):
        _wrote(write.artifact_create_document(
            doc_type="adr", title=f"Grown Decision {index:03d}",
            body=_ADR_BODY.format(context="Grown content.", decision="Hold the budgets as the model grows."),
            dry_run=False, repo_root=where,
        ), "grown decision")
    # Committed and pushed, as the base content is: a grown model, not a working tree with forty
    # uncommitted files that the sync reads would list.
    _git(workspace.engagement_root, "add", "-A")
    _git(workspace.engagement_root, "commit", "-m", "Fixture content grown")
    _git(workspace.engagement_root, "push")
    rows = components[: _FMEA_ROWS * factor]
    _python_child(
        workspace.root, "tools.quality.fixture_growth", "--elements", ",".join(rows),
        what="growing the assurance content",
    )


def _grow_assurance(elements: list[str]) -> dict[str, object]:
    """In the child: one FMEA analysis whose rows bind to `elements`, in the store the env resolves."""
    from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
    from tools.quality.fmea_grown_store import grow

    ctx = get_assurance_context()
    if not ctx.is_available():
        raise RuntimeError("fixture growth: the assurance store is not available to the child")
    grown = grow(ctx.store, rows=len(elements), elements=elements)
    return {"analysis": grown.analysis_id, "failure_modes": len(grown.failure_modes)}


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elements", required=True, help="comma-separated architecture element ids to bind")
    args = parser.parse_args(argv)
    print(json.dumps(_grow_assurance([e for e in args.elements.split(",") if e])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
