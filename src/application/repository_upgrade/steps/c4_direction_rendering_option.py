"""C4 diagrams: move `diagram-entities._direction` to the `direction` rendering option (format 11, 0.14.0).

From 0.10.0 a C4 diagram stated which way its picture reads as `_direction` among its `diagram-entities`, the
one statement there that is about the picture rather than what it draws. 0.14.0 gives every diagram type its
rendering options under `rendering-options:` and the C4 renderer reads the direction only there, so a diagram
still stating `_direction` would be drawn left to right again. This step moves the value: `top_to_bottom`
becomes `rendering-options.direction`, and `left_to_right` — the option's default, which a write never stores —
is dropped.

`apply()` cuts the key's own line out of the `diagram-entities` block and states the option on lines of its
own after the diagram's type, leaving every other byte as it was. Where the result would not read back as
intended (a flow-style block, say), the two blocks are written again from their parsed values.
"""

from __future__ import annotations

import re

import yaml  # type: ignore[import-untyped]

from src.application.artifacts.parsing import extract_yaml_block
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.application.repository_upgrade.steps._frontmatter_blocks import block_span, with_block
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.domain.diagrams.diagram_type_field import DIAGRAM_TYPE_KEY, stated_diagram_type
from src.domain.diagrams.rendering_options import RENDERING_OPTIONS_KEY
from src.domain.repository.frontmatter import (
    Frontmatter,
    opens_with_frontmatter,
    read_frontmatter,
    replace_frontmatter_text,
)
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding
from src.domain.yaml_documents import parse_yaml

_ENTITIES = "diagram-entities"
_LEGACY_KEY = "_direction"
_OPTION = "direction"
#: The option's default: a write never stores it, so neither does the move.
_DEFAULT = "left_to_right"
_C4_PREFIX = "c4-"

_LEGACY_LINE_RE = re.compile(rf"^ +{_LEGACY_KEY}:")


def _legacy_direction(frontmatter: object) -> str | None:
    """The `_direction` a C4 diagram's frontmatter states, or None where it states none."""
    if not isinstance(frontmatter, dict) or not stated_diagram_type(frontmatter).startswith(_C4_PREFIX):
        return None
    entities = frontmatter.get(_ENTITIES)
    if not isinstance(entities, dict) or _LEGACY_KEY not in entities:
        return None
    return str(entities[_LEGACY_KEY])


def _intended(frontmatter: dict, direction: str) -> tuple[dict, dict]:
    """The `diagram-entities` and `rendering-options` the move leaves."""
    entities = {key: value for key, value in frontmatter[_ENTITIES].items() if key != _LEGACY_KEY}
    stated = frontmatter.get(RENDERING_OPTIONS_KEY)
    options = dict(stated) if isinstance(stated, dict) else {}
    if direction != _DEFAULT:
        options[_OPTION] = direction
    return entities, options


def _cut_legacy_line(lines: list[str]) -> list[str]:
    span = block_span(lines, _ENTITIES)
    if span is None:
        return lines
    block = [line for line in lines[span[0] + 1 : span[1]] if _LEGACY_LINE_RE.match(line) is None]
    opening = lines[span[0]] if any(line.strip() for line in block) else f"{_ENTITIES}: {{}}"
    return [*lines[: span[0]], opening, *block, *lines[span[1] :]]


def _with_option_lines(lines: list[str], options: dict) -> list[str]:
    """*lines* stating *options* as their own block after the diagram's type, where the file states none."""
    if not options or block_span(lines, RENDERING_OPTIONS_KEY) is not None:
        return lines
    after = next((i + 1 for i, line in enumerate(lines) if line.startswith(f"{DIAGRAM_TYPE_KEY}:")), len(lines))
    dumped = str(yaml.safe_dump({RENDERING_OPTIONS_KEY: options}, sort_keys=False)).rstrip("\n").split("\n")
    return [*lines[:after], *dumped, *lines[after:]]


class C4DirectionRenderingOptionStep:
    id = "d18-c4-direction-rendering-option"
    version = 1
    description = f"Move C4 diagrams' {_ENTITIES}.{_LEGACY_KEY} to the {_OPTION} rendering option"
    scanned_surface: ScannedSurface = "diagram_frontmatter"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for rel in list_frontmatter_candidate_files(view):
            content = view.read_text(rel)
            if content is None or not opens_with_frontmatter(content) or _LEGACY_KEY not in content:
                continue
            frontmatter = extract_yaml_block(content)
            if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
                continue
            if (direction := _legacy_direction(frontmatter)) is None:
                continue
            findings.append(
                UpgradeFinding(
                    step_id=self.id,
                    finding_id=f"legacy-{_LEGACY_KEY}:{rel}",
                    location=rel,
                    description=(
                        f"the C4 diagram states its direction as '{_ENTITIES}.{_LEGACY_KEY}', which this version "
                        f"no longer reads"
                    ),
                    severity="warning",
                    auto_migratable=True,
                    rewrite_summary=(
                        f"move '{_LEGACY_KEY}: {direction}' to '{RENDERING_OPTIONS_KEY}.{_OPTION}'"
                        if direction != _DEFAULT else f"remove '{_LEGACY_KEY}: {direction}', the default"
                    ),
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
        frontmatter = parse_yaml(reading.text)
        direction = _legacy_direction(frontmatter)
        if direction is None or not isinstance(frontmatter, dict):
            return content
        entities, options = _intended(frontmatter, direction)
        cut = "\n".join(_with_option_lines(_cut_legacy_line(reading.text.split("\n")), options))
        if _reads_as(cut, entities, options):
            return replace_frontmatter_text(content, cut)
        rewritten = with_block(reading.text, _ENTITIES, entities)
        rewritten = (
            with_block(rewritten, RENDERING_OPTIONS_KEY, options)
            if block_span(rewritten.split("\n"), RENDERING_OPTIONS_KEY) is not None
            else "\n".join(_with_option_lines(rewritten.split("\n"), options))
        )
        return replace_frontmatter_text(content, rewritten)


def _reads_as(text: str, entities: dict, options: dict) -> bool:
    try:
        parsed = parse_yaml(text)
    except yaml.YAMLError:
        return False
    stated = parsed.get(RENDERING_OPTIONS_KEY) if isinstance(parsed, dict) else None
    return (
        isinstance(parsed, dict) and parsed.get(_ENTITIES) == entities
        and (stated if isinstance(stated, dict) else {}) == options
    )
