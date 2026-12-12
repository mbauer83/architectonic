"""`arch-repair upgrade`'s default registry against one fixture repository carrying every
format-drift pattern the product knows about: it reports each applicable finding, and applying
leaves the repository with nothing pending and the current contract stamped.

The fixture grows with the shipped surface. A release that adds a drift pattern and not a row
here would pass a registry test while leaving repositories in the field unrepaired, which is the
whole failure this file exists to prevent."""

from __future__ import annotations

from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.evaluate import evaluate_repository
from src.application.repository_upgrade.registry import DEFAULT_REGISTRY, FORMAT_CONTRACT_VERSION
from src.infrastructure.repository_upgrade.config_store import read_format_contract_version
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _build_pre_plan_drift_fixture(root: Path) -> None:
    (root / ".arch-repo").mkdir(parents=True, exist_ok=True)

    # d9-multiplicity-rename: legacy include_cardinality key.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/D1.md",
        "---\nartifact-id: DIA@1.abc.d1\nartifact-type: diagram\nname: D1\n"
        "connections:\n  - artifact_id: CONN@1.abc.c1\n    include_cardinality: true\n---\n@startuml\n@enduml\n",
    )

    # d12-grouping-ids-and-drawn-relation-keys: a grouping with no id, and an edge label keyed by the
    # two aliases of the one relation the diagram draws between them.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/ARC@1700000000.dddddd.d3.puml",
        "---\nartifact-id: ARC@1700000000.dddddd.d3\nartifact-type: diagram\nname: D3\n"
        "diagram-type: archimate-application\n"
        "entity-ids-used:\n- APP@1700000001.aaaaaa.portal\n- APP@1700000002.bbbbbb.ledger\n"
        "connection-ids-used:\n- APP@1700000001.aaaaaa---APP@1700000002.bbbbbb@@archimate-serving\n"
        "edge-labels:\n  APP_aaaaaa:APP_bbbbbb: reads\n"
        "authored-groupings:\n- label: Front\n  entity-ids:\n  - APP@1700000001.aaaaaa.portal\n"
        "---\n@startuml\n@enduml\n",
    )

    # d16-sequence-deactivate-source: a message closing its sender's activation under the former name.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/SEQ@1700000000.eeeeee.s1.puml",
        "---\nartifact-id: SEQ@1700000000.eeeeee.s1\nartifact-type: diagram\nname: S1\n"
        "diagram-type: sequence\ndiagram-entities:\n  message:\n  - id: m1\n    deactivate_target: true\n"
        "---\n@startuml\n@enduml\n",
    )

    # d17-view-derivation-machine-roots: a derivation storing the path of the machine that wrote it.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/CC@1700000000.ffffff.c1.puml",
        "---\nartifact-id: CC@1700000000.ffffff.c1\nartifact-type: diagram\nname: C1\n"
        "diagram-type: archimate-application\nview_derivations:\n- id: d1\n  strategy: viewpoint_execution\n"
        "  strategy_version: 1\n  source_model_snapshot:\n    repo_scope: both\n  parameters:\n"
        "    repo_roots:\n    - /srv/elsewhere/architecture-repository\n    query: {}\n"
        "---\n@startuml\n@enduml\n",
    )

    # d18-unstated-property-rows: a Properties row with an empty value, written by an earlier release.
    _write(
        root,
        "model/motivation/requirement/REQ@1700000000.gggggg.r1.md",
        "---\nartifact-id: REQ@1700000000.gggggg.r1\nartifact-type: requirement\nname: R1\n---\n\n"
        "<!-- §content -->\n\n## R1\n\n## Properties\n\n| Attribute | Value |\n|---|---|\n| Priority | |\n",
    )

    # d18-c4-direction-rendering-option: a C4 diagram stating its direction among its diagram-entities.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/CC@1700000000.gggggg.c2.puml",
        "---\nartifact-id: CC@1700000000.gggggg.c2\nartifact-type: diagram\nname: C2\n"
        "diagram-type: c4-component\ndiagram-entities:\n  _direction: top_to_bottom\n"
        "---\n@startuml\n@enduml\n",
    )

    # d21-archimate-box-switches: an ArchiMate diagram whose ruled grouping implied that its boxes are its own.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/ARC@1700000000.hhhhhh.a2.puml",
        "---\nartifact-id: ARC@1700000000.hhhhhh.a2\nartifact-type: diagram\nname: A2\n"
        "diagram-type: archimate-layered\nauthored-groupings:\n- id: g-aaaa01\n  label: Business\n"
        "  rule:\n    domain: business\n"
        "---\n@startuml\n@enduml\n",
    )

    # d22-archimate-type-boxes-stated: an ArchiMate diagram drawn with computed type boxes, stating no switch.
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/ARC@1700000000.iiiiii.a3.puml",
        "---\nartifact-id: ARC@1700000000.iiiiii.a3\nartifact-type: diagram\nname: A3\n"
        "diagram-type: archimate-layered\n"
        "---\n@startuml\n@enduml\n",
    )

    # d23-node-artifact-aggregation-assigned: a technology node aggregating an artifact, as 0.13.0 permitted.
    _write(
        root,
        "model/technology/technology-node/NOD@1700000000.jjjjjj.host.md",
        "---\nartifact-id: NOD@1700000000.jjjjjj.host\nartifact-type: technology-node\nname: Host\n---\n\n"
        "<!-- §content -->\n\n## Host\n",
    )
    _write(
        root,
        "model/technology/artifact/ART@1700000000.kkkkkk.image.md",
        "---\nartifact-id: ART@1700000000.kkkkkk.image\nartifact-type: artifact\nname: Image\n---\n\n"
        "<!-- §content -->\n\n## Image\n",
    )
    _write(
        root,
        "model/technology/technology-node/NOD@1700000000.jjjjjj.host.outgoing.md",
        "---\nsource-entity: NOD@1700000000.jjjjjj.host\nversion: 0.1.0\nstatus: active\n"
        "last-updated: '2026-01-01T00:00:00Z'\n---\n\n<!-- §connections -->\n\n"
        "### archimate-aggregation → ART@1700000000.kkkkkk.image\n\nThe host holds the image.\n",
    )

    # viewpoint-application-scan: malformed viewpoint: value (missing slug).
    _write(
        root,
        "diagram-catalog/diagrams/uncategorized/D2.md",
        "---\nartifact-id: DIA@1.abc.d2\nartifact-type: diagram\nname: D2\n"
        "viewpoint:\n  version: 1\n---\n@startuml\n@enduml\n",
    )

    # unrecognized-structure-scan: missing artifact-type.
    _write(root, "model/weird/WEIRD.md", "---\nartifact-id: WEIRD@1.abc.x\nname: X\n---\nbody\n")

    # connection-metadata-scan: malformed metadata fence, silently read as body text today.
    _write(
        root,
        "model/motivation/requirement/REQ@1.abc.name.outgoing.md",
        "---\nsource-entity: REQ@1.abc.name\nversion: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\n---\n"
        "### assignment → REQ@2.def.other\n\n```yaml\nspecialization: [unterminated\n```\n\nDescription.\n",
    )

    # specialization-declaration-scan: malformed specializations.yaml.
    _write(root, ".arch-repo/specializations.yaml", "specializations:\n  entity: [unterminated\n")

    # viewpoint-declaration-scan: malformed viewpoints.yaml.
    _write(root, ".arch-repo/viewpoints.yaml", "viewpoints:\n  - slug: [unterminated\n")

    # schema-file-scan: malformed JSON schema file.
    _write(root, ".arch-repo/schemata/attributes.requirement.schema.json", "{not valid json")

    # d19-source-evidence-declarations: a kind's base schema written before the block was declared.
    _write(
        root,
        ".arch-repo/schemata/attributes.technology-node.schema.json",
        '{"type": "object", "properties": {"Owner": {"type": "string"}}, "additionalProperties": true}\n',
    )

    # d20-assurance-clearance-declaration: a role schema written before the clearance was declared.
    _write(
        root,
        ".arch-repo/schemata/attributes.role.schema.json",
        '{"type": "object", "properties": {"Owner": {"type": "string"}}, "additionalProperties": true}\n',
    )

    # d24-specialization-value-declaration: an entity frontmatter schema declaring `specialization` a string.
    _write(
        root,
        ".arch-repo/schemata/frontmatter.entity.schema.json",
        '{"type": "object", "properties": {"specialization": {"type": "string"}}, "additionalProperties": true}\n',
    )

    # group-meta-ontology-archimate-4-rename: legacy 'archimate-next' meta_ontology value.
    _write(
        root,
        ".arch-repo/groups.yaml",
        "model-projects:\n- slug: p1\n  id: GRP@1.a.p1\n  name: P1\n  meta_ontology: archimate-next\n"
        "diagram-collections: []\ndocument-collections: []\n",
    )

    # d11-rendered-output-under-a-former-slug: a collection renamed by a version that moved the
    # sources and left the pictures, so the PNG download answers 404 for a diagram that is there.
    _write(
        root,
        "diagram-catalog/diagrams/current-name/ARC@1.abc.a-diagram.puml",
        "@startuml\n@enduml\n",
    )
    for suffix in (".png", ".svg"):
        _write(root, f"diagram-catalog/rendered/former-name/ARC@1.abc.a-diagram{suffix}", "binary-ish")


def test_default_registry_reports_every_applicable_finding(tmp_path: Path) -> None:
    _build_pre_plan_drift_fixture(tmp_path)
    view = FilesystemRepoUpgradeView(tmp_path)

    report = evaluate_repository(view, registry=DEFAULT_REGISTRY, software_version="0.0.0-test")

    assert set(report.unapplied_required_steps) == {
        "d9-multiplicity-rename",
        "d12-grouping-ids-and-drawn-relation-keys",
        "d16-sequence-deactivate-source",
        "d17-view-derivation-machine-roots",
        "d18-unstated-property-rows",
        "d18-c4-direction-rendering-option",
        "d21-archimate-box-switches",
        "d22-archimate-type-boxes-stated",
        "d23-node-artifact-aggregation-assigned",
        "d19-source-evidence-declarations",
        "d20-assurance-clearance-declaration",
        "d24-specialization-value-declaration",
        "viewpoint-application-scan",
        "unrecognized-structure-scan",
        "connection-metadata-scan",
        "specialization-declaration-scan",
        "viewpoint-declaration-scan",
        "schema-file-scan",
        "default-schemata-ensure",
        "default-document-types-ensure",
        "group-meta-ontology-archimate-4-rename",
        # The outgoing-file fixture carries a date-only `last-updated`.
        "modification-stamp-datetime",
        "d11-rendered-output-under-a-former-slug",
    }
    assert report.has_errors is False
    assert all(r.outcome == "skipped" for r in report.results)


def test_applying_leaves_the_repository_with_nothing_pending(tmp_path: Path) -> None:
    """"Fully prepared" is the claim a release rests on, so it is asserted rather than assumed.

    Every finding this fixture carries that can be migrated mechanically is gone afterwards, the
    current contract version is stamped, and what remains is only what a person has to decide —
    each such finding naming what to do about it.
    """
    _build_pre_plan_drift_fixture(tmp_path)
    view = FilesystemRepoUpgradeView(tmp_path)
    writer = FilesystemRepoUpgradeWriter(tmp_path)

    apply_repository(view, writer, registry=DEFAULT_REGISTRY, software_version="0.0.0-test")
    after = evaluate_repository(view, registry=DEFAULT_REGISTRY, software_version="0.0.0-test")

    assert read_format_contract_version(tmp_path) == FORMAT_CONTRACT_VERSION
    remaining = [r.finding for r in after.results if r.finding.auto_migratable]
    assert remaining == [], [f.finding_id for f in remaining]
    for result in after.results:
        assert result.finding.manual_instructions, result.finding.finding_id


def test_the_rendered_output_is_where_the_download_looks_for_it(tmp_path: Path) -> None:
    """The release's own drift pattern, applied end to end through the default registry."""
    _build_pre_plan_drift_fixture(tmp_path)

    apply_repository(
        FilesystemRepoUpgradeView(tmp_path),
        FilesystemRepoUpgradeWriter(tmp_path),
        registry=DEFAULT_REGISTRY,
        software_version="0.0.0-test",
    )

    for suffix in (".png", ".svg"):
        assert (tmp_path / f"diagram-catalog/rendered/current-name/ARC@1.abc.a-diagram{suffix}").exists(), suffix
    assert not (tmp_path / "diagram-catalog/rendered/former-name").exists()
