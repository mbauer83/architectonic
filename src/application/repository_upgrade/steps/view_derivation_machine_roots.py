"""View derivations: remove the `repo_roots` parameter of `viewpoint_execution` (format 9, 0.14.0).

Until 0.13.0 the `viewpoint_execution` strategy read the repository it derives from out of its own
`parameters.repo_roots`, so a caller had to state them and the write stored what was stated: an
absolute path of the machine the diagram was authored on. 0.13.0 stopped reading it and 0.14.0
stops storing it. This step removes it from the diagrams earlier releases wrote.

`apply()` takes the key's own lines out of the `view_derivations` block and leaves every other byte
of the file as it was. Where the block is written in a form those lines cannot be cut from (a flow
mapping, say), only that block is written again from its parsed value.
"""

from __future__ import annotations

import re

import yaml  # type: ignore[import-untyped]

from src.application.artifacts.parsing import extract_yaml_block
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.application.repository_upgrade.steps._frontmatter_blocks import block_span, with_block
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.domain.repository.frontmatter import (
    Frontmatter,
    opens_with_frontmatter,
    read_frontmatter,
    replace_frontmatter_text,
)
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding
from src.domain.yaml_documents import parse_yaml

_BLOCK = "view_derivations"
_STRATEGY = "viewpoint_execution"
_PARAMETERS = "parameters"
_MACHINE_ROOTS = "repo_roots"

_MACHINE_ROOTS_LINE_RE = re.compile(rf"^(?P<indent> +){_MACHINE_ROOTS}:")
_BARE_PARAMETERS_LINE_RE = re.compile(rf"^(?P<lead>[ -]+){_PARAMETERS}:\s*$")


def _states_machine_roots(derivation: object) -> bool:
    if not isinstance(derivation, dict) or derivation.get("strategy") != _STRATEGY:
        return False
    parameters = derivation.get(_PARAMETERS)
    return isinstance(parameters, dict) and _MACHINE_ROOTS in parameters


def _without_machine_roots(derivation: object) -> object:
    if not _states_machine_roots(derivation) or not isinstance(derivation, dict):
        return derivation
    kept = {key: value for key, value in derivation[_PARAMETERS].items() if key != _MACHINE_ROOTS}
    return {**derivation, _PARAMETERS: kept}


def _derivations(frontmatter: object) -> list[object]:
    stated = frontmatter.get(_BLOCK) if isinstance(frontmatter, dict) else None
    return stated if isinstance(stated, list) else []


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _belongs_to_key(line: str, key_indent: int) -> bool:
    """Whether *line* is part of the value of a block-style key at *key_indent*: deeper, or one of
    its sequence items, which YAML writes at the key's own indentation."""
    if not line.strip():
        return False
    return _indent(line) > key_indent or (_indent(line) == key_indent and line.lstrip().startswith("- "))


def _left_without_children(kept: list[str], following: list[str], key_indent: int) -> bool:
    """Whether the `parameters:` line that ends *kept* has nothing under it once the key is cut."""
    if not kept or _BARE_PARAMETERS_LINE_RE.match(kept[-1]) is None:
        return False
    return not (following and following[0].strip() and _indent(following[0]) >= key_indent)


def _cut_from_block(block: list[str]) -> list[str]:
    kept: list[str] = []
    index = 0
    while index < len(block):
        match = _MACHINE_ROOTS_LINE_RE.match(block[index])
        if match is None:
            kept.append(block[index])
            index += 1
            continue
        key_indent = len(match.group("indent"))
        index += 1
        while index < len(block) and _belongs_to_key(block[index], key_indent):
            index += 1
        if _left_without_children(kept, block[index:], key_indent):
            kept[-1] = f"{kept[-1].rstrip()} {{}}"
    return kept


def _cut_lines(text: str) -> str:
    lines = text.split("\n")
    span = block_span(lines, _BLOCK)
    if span is None:
        return text
    return "\n".join([*lines[: span[0]], *_cut_from_block(lines[span[0] : span[1]]), *lines[span[1] :]])


class ViewDerivationMachineRootsStep:
    id = "d17-view-derivation-machine-roots"
    version = 1
    description = f"Remove the {_MACHINE_ROOTS} parameter from stored {_STRATEGY} view derivations"
    scanned_surface: ScannedSurface = "diagram_frontmatter"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for rel in list_frontmatter_candidate_files(view):
            content = view.read_text(rel)
            if content is None or not opens_with_frontmatter(content) or _BLOCK not in content:
                continue
            frontmatter = extract_yaml_block(content)
            if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
                continue
            count = sum(1 for derivation in _derivations(frontmatter) if _states_machine_roots(derivation))
            if not count:
                continue
            plural = "" if count == 1 else "s"
            findings.append(
                UpgradeFinding(
                    step_id=self.id,
                    finding_id=f"stored-{_MACHINE_ROOTS}:{rel}",
                    location=rel,
                    description=(
                        f"{count} view derivation{plural} store '{_MACHINE_ROOTS}', a path of the machine "
                        "that wrote the diagram, which this version neither reads nor stores"
                    ),
                    severity="warning",
                    auto_migratable=True,
                    rewrite_summary=f"remove '{_PARAMETERS}.{_MACHINE_ROOTS}' from {count} view derivation{plural}",
                )
            )
        return findings

    def apply(
        self,
        view: RepoUpgradeView,
        writer: RepoUpgradeWriter,
        findings: list[UpgradeFinding],
    ) -> list[AppliedFinding]:
        outcomes: list[AppliedFinding] = []
        for finding in findings:
            content = view.read_text(finding.location)
            if content is None:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail="file no longer exists"))
                continue
            writer.write_text(finding.location, self._rewrite(content))
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes

    def _rewrite(self, content: str) -> str:
        reading = read_frontmatter(content)
        if not isinstance(reading, Frontmatter):
            return content
        intended = [_without_machine_roots(derivation) for derivation in _derivations(parse_yaml(reading.text))]
        cut = _cut_lines(reading.text)
        if _derivations(_parsed_or_none(cut)) == intended:
            return replace_frontmatter_text(content, cut)
        return replace_frontmatter_text(content, with_block(reading.text, _BLOCK, intended))


def _parsed_or_none(text: str) -> object:
    try:
        return parse_yaml(text)
    except yaml.YAMLError:
        return None
