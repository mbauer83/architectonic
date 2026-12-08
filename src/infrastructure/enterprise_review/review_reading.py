"""One review read on three sides: what the branch changed since it forked, and where each change stands.

A path is a change of the branch only where the fork point and the tip differ (`content_changed_since_fork`,
the three-dot comparison); `main` now decides only the standing. Each change's needs are read on the proposed
side, through `ReviewSide`'s readers, and only "where added": a relation to an entity already on `main` needs
nothing. A removal needs the other way: every artifact on `main` that refers to what it removes must be
changed by this branch so that it no longer does, and one the branch does not touch leaves the removal unmet.

A repository file no reader claims (a group definition, a viewpoint) is needed by every other change: the
first acceptance takes it, and the page says so. Conservative and visible, where guessing would not be.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from src.application.modeling.enterprise_review import FieldChange, ReviewedRecord, changed_fields
from src.application.modeling.review_units import (
    ChangeKey,
    ReviewUnit,
    Verdict,
    decided_digests,
    standing_of,
    status_of,
)
from src.domain.ontology_representation.artifact_types import DiagramRecord, DocumentRecord, EntityRecord
from src.infrastructure.enterprise_review.review_side import ReviewSide, SideArtifact, side_at
from src.infrastructure.git.git_repository_state import content_changed_since_fork, merge_base
from src.infrastructure.git.review_branches import ReviewBranch

#: What the decision records say: per change, the verdict given at each digest.
type Decisions = Mapping[ChangeKey, Mapping[str, Verdict]]


@dataclass(frozen=True, slots=True)
class ReviewSides:
    """The three commits a review is read at, each read as the artifacts it holds."""

    base: ReviewSide
    proposed: ReviewSide
    upstream: ReviewSide
    base_commit: str
    upstream_commit: str


@contextmanager
def review_sides(enterprise_root: Path, branch: ReviewBranch, upstream_commit: str) -> Iterator[ReviewSides]:
    """The fork point, the tip and `main` now of `branch`, each read once even where two are one commit."""
    base_commit = merge_base(enterprise_root, upstream_commit, branch.tip) or upstream_commit
    with ExitStack() as stack:
        opened: dict[str, ReviewSide] = {}
        for commit in dict.fromkeys((base_commit, branch.tip, upstream_commit)):
            opened[commit] = stack.enter_context(side_at(enterprise_root, commit))
        yield ReviewSides(
            opened[base_commit], opened[branch.tip], opened[upstream_commit], base_commit, upstream_commit,
        )


def review_units(
    enterprise_root: Path, branch: ReviewBranch, sides: ReviewSides, decisions: Decisions,
) -> tuple[ReviewUnit, ...]:
    """Every change `branch` makes since it forked, with its standing and its needs."""
    changed = content_changed_since_fork(enterprise_root, branch.ref) or ()
    keys = _changed_keys(changed, sides)
    files = frozenset(key for key in keys if key.kind == "file")
    return tuple(sorted(
        (_unit(key, sides, keys, files, decisions) for key in keys), key=lambda unit: (unit.name.lower(), unit.key),
    ))


def _changed_keys(paths: tuple[str, ...], sides: ReviewSides) -> frozenset[ChangeKey]:
    """The artifacts the changed paths hold on either end of the branch, where the two ends differ."""
    candidates = {
        key
        for path in paths
        for key in (
            sides.base.keys_at(path) + sides.proposed.keys_at(path)
            or (ChangeKey("file", path),)
        )
    }
    return frozenset(key for key in candidates if _digest(sides.base, key) != _digest(sides.proposed, key))


def _digest(side: ReviewSide, key: ChangeKey) -> str | None:
    artifact = side.artifact(key)
    return artifact.digest if artifact is not None else None


def _unit(
    key: ChangeKey, sides: ReviewSides, keys: frozenset[ChangeKey], files: frozenset[ChangeKey], decisions: Decisions,
) -> ReviewUnit:
    base, proposed, upstream = (side.artifact(key) for side in (sides.base, sides.proposed, sides.upstream))
    either = proposed or base
    assert either is not None  # a changed key is on at least one end of the branch
    digest = _decided_digest(proposed, base)
    needs, unmet = (
        _removal_needs(key, sides, keys) if proposed is None else (_added_needs(key, sides, keys), None)
    )
    return ReviewUnit(
        key=key, name=either.name,
        status=status_of(base=_present(base), proposed=_present(proposed)),
        standing=standing_of(
            base=_present(base), proposed=_present(proposed), upstream=_present(upstream),
            decided=decided_digests(decisions, key, digest),
        ),
        digest=digest,
        fields=_fields(upstream, proposed),
        needs=needs | (files - {key} if key.kind != "file" else frozenset()),
        paths=tuple(dict.fromkeys((*(base.paths if base else ()), *(proposed.paths if proposed else ())))),
        unmet=unmet,
    )


def _present(artifact: SideArtifact | None) -> str | None:
    return artifact.digest if artifact is not None else None


def _decided_digest(proposed: SideArtifact | None, base: SideArtifact | None) -> str:
    """What the change is, and what a decision about it is keyed by: its proposed digest, or for a removal
    what it removed."""
    return proposed.digest if proposed is not None else f"removed:{base.digest if base else ''}"


def _added_needs(key: ChangeKey, sides: ReviewSides, keys: frozenset[ChangeKey]) -> frozenset[ChangeKey]:
    """What `key` refers to on the proposed side that the branch adds."""
    return frozenset(
        need for need in sides.proposed.references_of(key)
        if need in keys and sides.base.artifact(need) is None
    )


def _removal_needs(
    key: ChangeKey, sides: ReviewSides, keys: frozenset[ChangeKey],
) -> tuple[frozenset[ChangeKey], str | None]:
    """The changes to `key`'s referrers on `main` that a removal of it needs, and why it is unmet where one
    of them is not on the branch or still refers to it there."""
    referrers = sides.upstream.referrers_of(key)
    unchanged = sorted(
        referrer for referrer in referrers
        if referrer not in keys or key in sides.proposed.references_of(referrer)
    )
    if unchanged:
        named = sides.upstream.artifact(unchanged[0])
        return frozenset(), (
            f"main refers to it from {named.name if named else unchanged[0].artifact_id}, "
            "which this branch does not change"
        )
    return frozenset(referrers), None


def _fields(upstream: SideArtifact | None, proposed: SideArtifact | None) -> tuple[FieldChange, ...]:
    """Per field, what `main` says now beside what the branch would make it say: the proposer's comparison."""
    return changed_fields(_reviewed(upstream), _reviewed(proposed))


def _reviewed(artifact: SideArtifact | None) -> ReviewedRecord | None:
    record = artifact.record if artifact is not None else None
    return record if isinstance(record, EntityRecord | DocumentRecord | DiagramRecord) else None

