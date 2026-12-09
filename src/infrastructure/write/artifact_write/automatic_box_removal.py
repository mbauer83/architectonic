"""An automatic box named for removal: the boxes of its kind made the diagram's own first, in the same write.

A box the renderer computes has no grouping to delete; it is addressed by its rule key, as the layout read names
it. Removing one is what an editor does in two steps (B200 4.4) made one: the switch of its kind is turned off,
which writes every box of that kind drawn now down as the diagram's own (`box_switching`), and the one named is
then a grouping with an id, deleted as any grouping is (`grouping_intents`). What it held stays on the diagram.

This module decides only which switches a list of intents turns and which grouping each rule key became; the
write-down is the one function's, and the deletion the grouping compiler's.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.artifact_id import stable_id
from src.domain.diagrams.authored_groupings import (
    GROUPING_ID_KEY,
    RuleKind,
    is_rule_key,
    read_rule_key,
    walk_groupings,
    with_grouping_ids,
)
from src.domain.diagrams.diagram_type_field import stated_diagram_type
from src.domain.diagrams.grouping_intents import DeleteGrouping
from src.domain.diagrams.layout.arrange_intents import ArrangeIntent
from src.domain.diagrams.rendering_options import RenderingOption, resolved_options, stated_options
from src.infrastructure.rendering.layout.box_switching import BoxSwitching

from .diagram_edit import declared_rendering_options
from .diagram_membership import rendered_membership
from .parse_existing import ParsedDiagram


@dataclass(frozen=True)
class MadeOwn:
    """The boxes a removal made the diagram's own, and the intents naming them as the groupings they now are."""

    #: The switches the removal turns off, as the edit states them.
    options: dict[str, str]
    #: The groupings after the write-down, each with its id.
    groupings: list[dict[str, object]]
    #: The intents, each rule key replaced by the id of the grouping it became.
    intents: tuple[ArrangeIntent, ...]
    #: What was written down, as the answer says it.
    boxes: BoxSwitching


def _switch_of(declared: Sequence[RenderingOption], kind: RuleKind) -> RenderingOption | None:
    return next(
        (option for option in declared if option.switch is not None and option.switch.computes == kind), None,
    )


def automatic_boxes_made_own(
    intents: Sequence[ArrangeIntent], parsed: ParsedDiagram, *, repo_root: Path, store: object,
    verifier: ArtifactVerifier, artifact_id: str,
) -> MadeOwn | None:
    """What removing the automatic boxes *intents* name turns and writes down; None where they name none.

    Raises `ValueError`, saying which boxes can be named, for a rule key that addresses no box drawn, and with
    the way on where the diagram's boxes of that kind are already its own.
    """
    named = [intent.grouping for intent in intents if isinstance(intent, DeleteGrouping) and is_rule_key(
        intent.grouping)]
    if not named:
        return None
    frontmatter = parsed.frontmatter
    declared = declared_rendering_options(verifier, stated_diagram_type(frontmatter))
    chosen = resolved_options(declared, stated_options(frontmatter))
    turned: dict[str, str] = {}
    for key in named:
        kind = read_rule_key(key).path[-1].kind
        option = _switch_of(declared, kind)
        if option is None or option.switch is None:
            raise ValueError(f"'{key}' names an automatic box, and this diagram's type computes none of that kind.")
        if chosen[option.name] != option.switch.on:
            raise ValueError(
                f"'{key}' names an automatic box, and this diagram's {option.switch.short_label.lower()} are its "
                "own: name the grouping by its id, as the layout read and the diagram read give it."
            )
        turned[option.name] = option.switch.off
    drawn = rendered_membership(
        repo_root=repo_root, store=store, verifier=verifier, artifact_id=artifact_id, entity_ids=None,
        connection_ids=None, rendering_options=turned,
    )
    assert drawn.boxes is not None
    became = drawn.boxes.written_by_rule_key
    if missing := [key for key in named if key not in became]:
        raise ValueError(
            f"This diagram draws no automatic box {', '.join(repr(key) for key in missing)}. Those of that kind it "
            f"draws: {', '.join(became) or 'none'}."
        )
    identified = with_grouping_ids(
        drawn.boxes.groupings, diagram_id=stable_id(str(frontmatter.get("artifact-id", artifact_id))),
    )
    # Ids are given entry for entry, so the two walks meet the same boxes in the same order.
    id_of = {
        id(before): str(after[GROUPING_ID_KEY])
        for (_, before), (_, after) in zip(
            walk_groupings(drawn.boxes.groupings), walk_groupings(identified), strict=True,
        )
    }
    return MadeOwn(
        options=turned, groupings=identified, boxes=drawn.boxes,
        intents=tuple(
            replace(intent, grouping=id_of[id(became[intent.grouping])])
            if isinstance(intent, DeleteGrouping) and is_rule_key(intent.grouping) else intent
            for intent in intents
        ),
    )
