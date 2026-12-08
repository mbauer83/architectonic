"""What a scope mask lets its principal see, in the form the index selects rows by.

The mask decides over cells — a repository, or one space of the engagement, by kind. The index knows
no spaces; it stores each row's tier, kind and group. This is the one translation between the two.

**Which groups a space holds is asked of one source, `SpaceContent`,** handed in by whoever composed the
process. Nothing here knows where that is kept, so keeping it somewhere else changes the provider and
nothing that reads it.

A kind the principal reads in a whole repository is read in all its groups. Otherwise, in the
engagement, it is read in the groups of the spaces the mask admits for that kind — and content that is
in no space, which only a repository-wide grant reaches, is not read. The enterprise repository has no
spaces: a kind there is read whole or not at all.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.application.access.policy_model import ENTERPRISE
from src.application.access.scope_mask import ENTITY, Cell, MaskAction, ScopeMask
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope

#: The groups of each kind that each space holds of the served engagement: space → kind → group names, or
#: None where the space holds the engagement whole. A space that holds nothing of it is still named,
#: because a grant may be made on it.
SpaceContent = Mapping[str, Mapping[str, frozenset[str] | None]]

NO_SPACES: SpaceContent = {}

#: The kind every reader of an engagement reads, whatever space their role is in.
SHARED_KIND = "icon"


def visibility_of(
    mask: ScopeMask, *, engagement: str | None, kinds: Sequence[str], content: SpaceContent,
    action: MaskAction = "read",
) -> VisibilityScope:
    """The rows `mask` lets its principal read — or, for `action` "write", change. `UNRESTRICTED` exactly
    where every kind is admitted whole in every repository this process serves, so a reader of everything
    is not filtered at all.

    For writing, the baseline does not count against being unrestricted: nobody writes it through the
    engagement's write path, which refuses it for everyone before any scope is asked."""
    readable: list[Readable] = []
    whole = True

    def place(kind: str, repository: str, space: str | None) -> frozenset[str]:
        # Types are entity types: they withhold entities, and nothing of another kind.
        return mask.types_withheld(action, repository, space) if kind == ENTITY else frozenset()

    for kind in kinds:
        if mask.permits(action, Cell(ENTERPRISE, None, kind)):
            withheld = place(kind, ENTERPRISE, None)
            readable.append(Readable("enterprise", kind, types_withheld=withheld))
            whole = whole and not withheld
        elif action == "read":
            whole = False
        if engagement is None:
            continue
        if mask.permits(action, Cell(engagement, None, kind)):
            entries, decided_whole = _read_whole(mask, action, engagement, kind, content)
            readable += entries
            whole = whole and decided_whole
            continue
        whole = False
        for space, of_space in content.items():
            if not mask.permits(action, Cell(engagement, space, kind)):
                continue
            # Each space as its own entry: a type may be withheld in one space and not in another.
            groups = of_space.get(kind, frozenset())
            if groups is None or groups:
                readable.append(Readable("engagement", kind, groups, place(kind, engagement, space)))
    if whole:
        return UNRESTRICTED
    if action == "read" and engagement is not None and _reads_some_of(mask, engagement):
        # Icons are the engagement's shared drawing assets, filed in no group and so in no space: whoever
        # reads anything of the engagement reads them, or its diagrams could not be drawn for them.
        if not any(entry.tier == "engagement" and entry.kind == SHARED_KIND for entry in readable):
            readable.append(Readable("engagement", SHARED_KIND))
    return VisibilityScope.of(readable)


def _read_whole(
    mask: ScopeMask, action: MaskAction, engagement: str, kind: str, content: SpaceContent,
) -> tuple[list[Readable], bool]:
    """The entries of a kind the mask admits in the whole engagement, and whether they admit all of it.

    What a space holds is decided by that space's own cell — the one a policy naming the space, and the
    preview of that policy, speak of — and the rest by the engagement's. A space whose cell answers as the
    engagement's needs no entry of its own; one that answers otherwise has its groups withheld from the
    engagement's entry and, where it is read at all, an entry of its own. A space holding the engagement
    whole decides all of it, and where it is not read nothing of the kind is.
    """
    def types(space: str | None) -> frozenset[str]:
        return mask.types_withheld(action, engagement, space) if kind == ENTITY else frozenset()

    base = types(None)
    decided = {space: (mask.permits(action, Cell(engagement, space, kind)), types(space)) for space in content}
    apart = [space for space, decision in decided.items() if decision != (True, base)]
    held = {space: content[space].get(kind, frozenset()) for space in apart}
    everywhere = [space for space in apart if held[space] is None]
    if not all(decided[space][0] for space in everywhere):
        return [], False
    base_types = base.union(*(decided[space][1] for space in everywhere))
    grouped = {space: groups for space, groups in held.items() if groups is not None}
    entries = [
        Readable("engagement", kind, types_withheld=base_types, groups_withheld=frozenset().union(*grouped.values())),
        *(
            Readable("engagement", kind, groups, decided[space][1] | (base_types - base))
            for space, groups in grouped.items() if groups and decided[space][0]
        ),
    ]
    return entries, not apart and not base


def _reads_some_of(mask: ScopeMask, engagement: str) -> bool:
    return any(cell.repository == engagement for cell in mask.readable)
