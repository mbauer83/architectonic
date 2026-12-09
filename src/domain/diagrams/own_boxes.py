"""A diagram's own boxes of a kind, given back to the renderer: what re-checking a box switch does to its groupings.

A diagram whose layer or type boxes are its own states them as groupings: ruled by the kind's rule, or — for a
type box no rule could state — listed and marked with the kind (`own_box_kind`). Re-checking the switch of a
kind replaces those boxes with computed ones: each such grouping goes, and whatever it nested takes its place.
A box an author drew is of neither kind and stays, with whatever it holds.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.domain.diagrams.authored_groupings import GROUPING_ID_KEY, GroupingRule, RuleKind, own_box_kind, rule_of
from src.domain.diagrams.recorded_references import GROUPING_MEMBERS_KEY, GROUPING_SUBGROUPS_KEY


@dataclass(frozen=True)
class NamedBox:
    """One of a diagram's own boxes as an answer names it: its label, its kind, and its rule or its id."""

    label: str
    kind: RuleKind
    rule: str | None = None
    grouping_id: str | None = None
    #: The members a listed one names; empty for a ruled one.
    members: tuple[str, ...] = ()

    @classmethod
    def of(cls, entry: dict[str, object], kind: RuleKind) -> NamedBox:
        rule: GroupingRule | None = rule_of(entry)
        members = entry.get(GROUPING_MEMBERS_KEY)
        return cls(
            label=str(entry.get("label", "")), kind=kind, rule=rule.text if rule is not None else None,
            grouping_id=str(entry[GROUPING_ID_KEY]) if entry.get(GROUPING_ID_KEY) else None,
            members=tuple(str(one) for one in members) if isinstance(members, list) else (),
        )

    def to_mapping(self) -> dict[str, object]:
        return {
            "label": self.label, "kind": self.kind,
            **({"rule": self.rule} if self.rule else {}),
            **({"id": self.grouping_id} if self.grouping_id else {}),
            **({"entity-ids": list(self.members)} if self.members else {}),
        }


def without_own_boxes(
    groupings: Sequence[object], kinds: frozenset[RuleKind],
) -> tuple[list[dict[str, object]], tuple[NamedBox, ...]]:
    """*groupings* with every own box of *kinds* gone, its subgroups in its place; and the boxes that went."""
    gone: list[NamedBox] = []

    def kept(level: Sequence[object]) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for entry in level:
            if not isinstance(entry, dict):
                continue
            nested = entry.get(GROUPING_SUBGROUPS_KEY)
            inner = kept(nested) if isinstance(nested, list) else None
            if (kind := own_box_kind(entry)) in kinds and kind is not None:
                gone.append(NamedBox.of(entry, kind))
                result.extend(inner or [])
                continue
            result.append({**entry, GROUPING_SUBGROUPS_KEY: inner} if inner is not None else dict(entry))
        return result

    return kept(groupings), tuple(gone)


def without_groupings(groupings: Sequence[object], gone: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """*groupings* with each entry of *gone* taken out — matched by its id, or by being the entry itself where it
    has none yet — and its subgroups with it."""
    ids = {entry.get(GROUPING_ID_KEY) for entry in gone if entry.get(GROUPING_ID_KEY)}

    def kept(level: Sequence[object]) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for entry in level:
            if not isinstance(entry, dict) or entry.get(GROUPING_ID_KEY) in ids or any(entry is one for one in gone):
                continue
            nested = entry.get(GROUPING_SUBGROUPS_KEY)
            result.append({**entry, GROUPING_SUBGROUPS_KEY: kept(nested)} if isinstance(nested, list) else dict(entry))
        return result

    return kept(groupings)
