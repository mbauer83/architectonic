"""The dependency graph between the changes of a review, and what makes a selection of them consistent.

`X needs Y` means: if X is on `main`, Y must be there too. The edges are read on the proposed side by
the readers that already exist (`review_reading`); this module only reasons over them, so the rule is the
same for the page a reviewer selects on and for the accept that repeats it.

A selection is **consistent** when every change any member needs is in it or already on `main`, no member
needs a change that can no longer be accepted, and no member is itself anything but open. The verifier over
the resulting tree has the last word at accept; the graph exists so the answer is known while selecting.

Changes that need each other (two added documents linking each other) **move together**: they are one
strongly connected component, selected and rejected as one.

**An entity's unit of decision includes the relations it owns.** Accepting an entity while a relation it owns
stays open would leave that relation stated nowhere once the rest is rejected: `main` holds the entity without
it, and the proposing engagement holds only a reference to the entity, which cannot own a directed relation.
So a selection that takes an owner and leaves one of its open relations out is refused (`relation_split`),
naming the relation; the reviewer accepts the relation too, leaves the owner for the rejection, or drops the
relation explicitly — a dropped relation is rejected in the same act and named wherever the decision is.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property

from src.application.modeling.review_units import ChangeKey, ReviewUnit, Standing
from src.domain.artifact_id import parse_connection_id, stable_id

#: Standings a need is already met by: the change is on `main`.
_ON_MAIN: frozenset[Standing] = frozenset({"upstream", "accepted"})

#: Why a change of each standing other than `open` cannot be accepted, in a reviewer's words.
_NOT_OPEN: Mapping[Standing, str] = {
    "upstream": "main already holds it",
    "accepted": "it has been accepted",
    "rejected": "it has been rejected",
    "moved_upstream": "main changed it after it was proposed",
}


@dataclass(frozen=True, slots=True)
class SelectionRefusal:
    """Why a selection cannot be accepted, in one of three kinds, naming the changes concerned."""

    code: str
    #: Each change concerned, and what is said of it.
    concerns: Mapping[ChangeKey, str]


class ReviewGraph:
    """The changes of one review, and the needs between them."""

    def __init__(self, units: Iterable[ReviewUnit]) -> None:
        self.units: dict[ChangeKey, ReviewUnit] = {unit.key: unit for unit in units}

    def needs(self, key: ChangeKey) -> frozenset[ChangeKey]:
        """What `key` needs among this review's changes."""
        return frozenset(need for need in self.units[key].needs if need in self.units)

    @cached_property
    def _needed_by(self) -> dict[ChangeKey, frozenset[ChangeKey]]:
        inverse: dict[ChangeKey, set[ChangeKey]] = {key: set() for key in self.units}
        for key in self.units:
            for need in self.needs(key):
                inverse[need].add(key)
        return {key: frozenset(by) for key, by in inverse.items()}

    def needed_by(self, key: ChangeKey) -> frozenset[ChangeKey]:
        return self._needed_by[key]

    @cached_property
    def _components(self) -> dict[ChangeKey, frozenset[ChangeKey]]:
        return _strongly_connected(self.units.keys(), self.needs)

    def moves_with(self, key: ChangeKey) -> frozenset[ChangeKey]:
        """The other changes that need `key` and that it needs: accepted or rejected only together with it."""
        return self._components[key] - {key}

    @cached_property
    def _blocks(self) -> dict[ChangeKey, str]:
        reasons: dict[ChangeKey, str] = {
            key: _NOT_OPEN[unit.standing] if unit.standing != "open" else unit.unmet or ""
            for key, unit in self.units.items()
        }
        blocked = {key: reason for key, reason in reasons.items() if reason}
        pending = [key for key in self.units if key not in blocked]
        changed = True
        while changed:
            changed = False
            for key in list(pending):
                stuck = sorted(
                    need for need in self.needs(key)
                    if need in blocked and self.units[need].standing not in _ON_MAIN
                )
                if stuck:
                    blocked[key] = f"needs {self.units[stuck[0]].name}, which cannot be accepted"
                    pending.remove(key)
                    changed = True
        return blocked

    @cached_property
    def _owned(self) -> dict[str, frozenset[ChangeKey]]:
        owned: dict[str, set[ChangeKey]] = {}
        for key in self.units:
            if key.kind == "relation":
                owned.setdefault(parse_connection_id(key.artifact_id).src_short, set()).add(key)
        return {owner: frozenset(keys) for owner, keys in owned.items()}

    def owned_relations(self, key: ChangeKey) -> frozenset[ChangeKey]:
        """The relations among this review's changes that entity `key` owns: decided with it."""
        return self._owned.get(stable_id(key.artifact_id), frozenset()) if key.kind == "entity" else frozenset()

    def left_out_relations(
        self, selection: Iterable[ChangeKey], dropped: Iterable[ChangeKey] = (),
    ) -> dict[ChangeKey, str]:
        """Each open relation an owner in `selection` owns that neither `selection` nor `dropped` takes, with
        what is said of it: accepting the owner without it would leave it stated nowhere."""
        chosen, let_go = frozenset(selection), frozenset(dropped)
        return {
            relation: (
                f"owned by {self.units[owner].name}, which is chosen; "
                + (f"it {reason}: drop it explicitly, or leave both for the rejection"
                   if (reason := self.blocked_by(relation)) else
                   "accept it too, drop it explicitly, or leave both for the rejection")
            )
            for owner in sorted(chosen) if owner in self.units
            for relation in sorted(self.owned_relations(owner))
            if relation not in chosen and relation not in let_go and self.units[relation].standing == "open"
        }

    def with_owned_relations(
        self, chosen: Iterable[ChangeKey], dropped: Iterable[ChangeKey] = (),
    ) -> frozenset[ChangeKey]:
        """`chosen` with what it needs, and each open relation a chosen entity owns that can be accepted and is
        not dropped — transitively: what accepting `chosen` with what it needs takes."""
        let_go = frozenset(dropped)
        found = self.closure(chosen)
        while True:
            more = frozenset(
                relation for owner in found for relation in self.owned_relations(owner)
                if relation not in found and relation not in let_go and self.units[relation].standing == "open"
                and self.blocked_by(relation) is None
            )
            if not more:
                return found
            found = self.closure(found | more)

    def blocked_by(self, key: ChangeKey) -> str | None:
        """Why `key` cannot be accepted, or None where it can."""
        return self._blocks.get(key)

    def open_keys(self) -> tuple[ChangeKey, ...]:
        """Every change not yet decided and not on `main`: what a rejection of the remainder covers."""
        return tuple(sorted(key for key, unit in self.units.items() if unit.standing in ("open", "moved_upstream")))

    def closure(self, chosen: Iterable[ChangeKey]) -> frozenset[ChangeKey]:
        """`chosen` with everything it needs that is not already on `main`, transitively."""
        found: set[ChangeKey] = set()
        frontier = [key for key in chosen if key in self.units]
        while frontier:
            key = frontier.pop()
            if key in found:
                continue
            found.add(key)
            frontier.extend(need for need in self.needs(key) if self.units[need].standing not in _ON_MAIN)
        return frozenset(found)

    def refusal(self, selection: Iterable[ChangeKey], dropped: Iterable[ChangeKey] = ()) -> SelectionRefusal | None:
        """Why `selection` cannot be accepted as it stands, with `dropped` rejected in the same act, or None
        where it is consistent."""
        chosen, let_go = frozenset(selection), frozenset(dropped)
        unknown_or_closed = {
            key: _NOT_OPEN.get(self.units[key].standing, "") if key in self.units else "no such change in this review"
            for key in chosen | let_go if key not in self.units or self.units[key].standing != "open"
        }
        if unknown_or_closed:
            return SelectionRefusal("not_open", unknown_or_closed)
        not_droppable = {
            key: "only a relation an entity being accepted owns can be dropped" for key in sorted(let_go)
            if key in chosen or not any(key in self.owned_relations(owner) for owner in chosen)
        }
        if not_droppable:
            return SelectionRefusal("not_droppable", not_droppable)
        split = self.left_out_relations(chosen, let_go)
        if split:
            return SelectionRefusal("relation_split", split)
        blocked = {key: reason for key in chosen if (reason := self.blocked_by(key))}
        if blocked:
            return SelectionRefusal("needs_rejected", blocked)
        missing = {
            need: f"needed by {self.units[key].name}"
            for key in sorted(chosen) for need in sorted(self.closure((key,)) - chosen)
        }
        return SelectionRefusal("needs_missing", missing) if missing else None


def _strongly_connected(
    keys: Iterable[ChangeKey], successors: Callable[[ChangeKey], frozenset[ChangeKey]],
) -> dict[ChangeKey, frozenset[ChangeKey]]:
    """Each key's strongly connected component (Tarjan's algorithm, iteratively)."""
    index: dict[ChangeKey, int] = {}
    low: dict[ChangeKey, int] = {}
    stack: list[ChangeKey] = []
    on_stack: set[ChangeKey] = set()
    component_of: dict[ChangeKey, frozenset[ChangeKey]] = {}
    for root in keys:
        if root in index:
            continue
        work: list[tuple[ChangeKey, list[ChangeKey]]] = [(root, sorted(successors(root)))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on_stack.add(root)
        while work:
            node, remaining = work[-1]
            if remaining:
                child = remaining.pop()
                if child not in index:
                    index[child] = low[child] = len(index)
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, sorted(successors(child))))
                elif child in on_stack:
                    low[node] = min(low[node], index[child])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                members: list[ChangeKey] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    members.append(member)
                    if member == node:
                        break
                component = frozenset(members)
                component_of.update(dict.fromkeys(members, component))
    return component_of

