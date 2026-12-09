"""Outgoing-file rewriting during promotion: a dropped connection is dropped WHOLE
(heading, description, trailing blanks), and a heading directly following a dropped
section is still resolved or dropped on its own merits — neither its description may
leak as floating prose, nor may an unresolvable heading be copied verbatim."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.infrastructure.write.artifact_write._promote_file_ops import (
    retarget_outgoing_references,
    rewrite_outgoing,
    update_body_references,
)


@dataclass
class _Plan:
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Result:
    plan: _Plan = field(default_factory=_Plan)
    updated_files: list[str] = field(default_factory=list)


_CONTENT = """\
---
source-entity: REQ@1.Src.source
version: 0.1.0
status: draft
---

<!-- §connections -->

### archimate-realization → PRI@1.Kept.kept-principle

Kept description.

### archimate-realization → PRI@1.Drop.engagement-only-principle

Leaky description that must vanish with its dropped section.

### archimate-composition → REQ@1.Gar.proxied-target

Resolved description.
"""


def _refuse(declaration: object) -> None:
    raise AssertionError(f"nothing leaves in this rewrite, but {declaration} was reported")


def _resolver(target_id: str) -> str | None:
    return {
        "PRI@1.Kept.kept-principle": "PRI@1.Kept.kept-principle",
        "REQ@1.Gar.proxied-target": "REQ@1.Real.enterprise-target",
    }.get(target_id)


def test_dropped_section_vanishes_whole_and_next_heading_still_resolves() -> None:
    left_out: list[str] = []
    rewritten = rewrite_outgoing(
        _CONTENT, resolve_target=_resolver, on_leaving=lambda decl: left_out.append(decl.target_id)
    )

    assert "Kept description." in rewritten
    assert "engagement-only-principle" not in rewritten
    assert "Leaky description" not in rewritten, "dropped sections must not leak their prose"
    assert "### archimate-composition → REQ@1.Real.enterprise-target" in rewritten, (
        "a heading after a dropped section must still be target-resolved"
    )
    assert "REQ@1.Gar.proxied-target" not in rewritten
    assert left_out == ["PRI@1.Drop.engagement-only-principle"], "the caller is told of each relation left out"


def test_consecutive_dropped_sections_each_decide_for_themselves() -> None:
    content = _CONTENT.replace(
        "### archimate-composition → REQ@1.Gar.proxied-target",
        "### archimate-composition → REQ@1.Gone.also-engagement-only",
    ).replace("Resolved description.", "Second leaky description.")
    left_out: list[str] = []
    rewritten = rewrite_outgoing(
        content, resolve_target=_resolver, on_leaving=lambda decl: left_out.append(decl.target_id)
    )

    assert "also-engagement-only" not in rewritten
    assert "Second leaky description" not in rewritten
    assert "Kept description." in rewritten
    assert len(left_out) == 2


def _formatted_outgoing(description: str) -> str:
    from src.application.modeling.artifact_write_formatting import format_outgoing_markdown

    return format_outgoing_markdown(
        source_entity="REQ@1.Src.source",
        version="0.1.0",
        status="draft",
        last_updated="2026-12-09",
        connections=[{
            "connection_type": "archimate-association",
            "source_entity": "REQ@1.Src.source",
            "target_entity": "REQ@1.Gar.proxied-target",
            "src_multiplicity": "*",
            "tgt_multiplicity": "0..1",
            "description": description,
            "associated_entities": ["REQ@1.Association.associated"],
            "metadata": {"remark": "kept as written"},
        }],
    )


def test_formatter_to_identity_rewrite_preserves_every_byte() -> None:
    content = _formatted_outgoing("An association.")
    assert rewrite_outgoing(content, resolve_target=lambda target: target, on_leaving=_refuse) == content


def test_retarget_preserves_multiplicities_and_unformatted_section_bytes() -> None:
    old = "REQ@1.Gar.proxied-target"
    new = "REQ@1.Real.enterprise-target"
    content = _formatted_outgoing(f"Reference to {old} in prose.\n\n```md\n### Example\n```")
    content = content.replace(f"{old}\n", f"{old}  \n", 1)

    rewritten = rewrite_outgoing(content, resolve_target=_resolver, on_leaving=_refuse)

    assert rewritten == content.replace(f"{old}  \n", f"{new}  \n", 1)


def test_tree_retarget_is_reversible_and_only_changes_the_endpoint(tmp_path: Path) -> None:
    old = "REQ@1.Gar.proxied-target"
    new = "REQ@1.Real.enterprise-target"
    path = tmp_path / "projects" / "shared" / "model" / "source.outgoing.md"
    path.parent.mkdir(parents=True)
    content = _formatted_outgoing(f"Reference to {old} in prose.")
    content = content.replace(f"{old}\n", f"{old}  \n", 1).replace("\n", "\r\n")
    path.write_bytes(content.encode("utf-8"))

    assert retarget_outgoing_references(old, new, tmp_path) == [(path, 1)]
    assert path.read_bytes() == content.replace(f"{old}  ", f"{new}  ", 1).encode("utf-8")
    assert retarget_outgoing_references(new, old, tmp_path) == [(path, 1)]
    assert path.read_bytes() == content.encode("utf-8")


def test_body_references_warn_about_padded_and_titled_links(tmp_path: Path) -> None:
    old = "REQ@1.Gar.proxied-target"
    relative = Path("docs/adr/decision.md")
    path = tmp_path / relative
    path.parent.mkdir(parents=True)
    content = f'[Padded](  ../{old}.md#section  )\n[Titled](../{old}.md "See the requirement")\n'
    path.write_text(content, encoding="utf-8")
    result = _Result()

    update_body_references(old, tmp_path, result)

    assert result.updated_files == [
        f"[link-stale ×2] {relative} — links to promoted artifact {old} may need updating"
    ]
    assert path.read_text(encoding="utf-8") == content
