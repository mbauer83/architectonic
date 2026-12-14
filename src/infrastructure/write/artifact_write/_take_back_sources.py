"""Where a promotion that is taken back is restored from, and where to.

Three sources, in the order they are trusted:

* **the reference's own record** (`promotion_provenance`): the place the artifact lay and the original of
  each relation that did not go along. A promotion writes it;
* **the engagement's history**, for a reference written before that record existed: the commit that added
  the reference is the promotion, and the commit it was made on still holds the artifact and its relations
  as they were;
* **the enterprise path**, where neither says: the artifact comes back where the enterprise repository
  held it, and the relations the promotion dropped are named as not restored.

The artifact's content comes from the tip of the rejected branch — what the reviewer decided on. One kind of
promotion has no such content: an entity the enterprise already held one like (`MatchedPromotion`). There the
branch holds the enterprise's entity, and the engagement's own is read from the engagement's history, on the
commit the reference records.

Which promotions a take-back concerns — a notice's, or a withdrawn branch's — is answered here too
(`rejected_promotions`), once, for the act itself and for whoever must leave their references alone meanwhile.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from src.application.modeling.change_notices import TakeBackSubject
from src.application.modeling.enterprise_reference import enterprise_target
from src.application.modeling.promotion_provenance import PromotionProvenance, promotion_provenance
from src.application.modeling.review_units import DecidedChange
from src.domain.artifact_id import parse_connection_id, stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.repository.artifact_location import artifact_kind
from src.infrastructure.git.git_history_reads import commit_that_added, parent_of, paths_at, text_at
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_text
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX

#: How the place an artifact is restored to was found.
Origin = Literal["recorded", "history", "enterprise_path"]

#: The kinds of artifact a promotion replaces with a reference, and a take-back restores.
TAKEN_BACK_KINDS = ("entity", "document", "diagram")
_ENTITY = artifact_kind("entity")


@dataclass(frozen=True, slots=True)
class RejectedPromotion:
    """One rejected promotion this engagement still holds a reference for."""

    change: DecidedChange
    reference: EntityRecord

    @property
    def artifact_id(self) -> str:
        return self.change.key.artifact_id

    @property
    def enterprise_path(self) -> str:
        """The artifact's own file on the rejected branch: of the paths the change occupies, not a
        relations file."""
        own = [path for path in self.change.paths if not path.endswith(OUTGOING_SUFFIX)]
        return own[0] if own else ""

    @property
    def provenance(self) -> PromotionProvenance | None:
        return promotion_provenance(self.reference.extra)


@dataclass(frozen=True, slots=True)
class MatchedPromotion:
    """A rejected promotion of an entity the enterprise already held one like: the engagement's entity was
    replaced by a reference to the enterprise's, and the relations it owned to what the enterprise holds
    were given to that entity on the rejected branch."""

    reference: EntityRecord
    #: The engagement's own id of the entity, read from where it lay.
    artifact_id: str
    provenance: PromotionProvenance

    @property
    def enterprise_id(self) -> str:
        return enterprise_target(self.reference.extra) or ""


def _matched(reference: EntityRecord) -> MatchedPromotion | None:
    """`reference` as the trace of a promotion that met an enterprise entity like the promoted one: it
    records where an entity lay whose id is not the one it stands for."""
    recorded, stands_for = promotion_provenance(reference.extra), enterprise_target(reference.extra)
    if recorded is None or stands_for is None:
        return None
    own = _ENTITY.file_identity(Path(recorded.path))
    return MatchedPromotion(reference, own, recorded) if stable_id(own) != stable_id(stands_for) else None


@dataclass(frozen=True, slots=True)
class RejectedPromotions:
    """What a notice's take-back concerns: the promotions it restores, and those it does nothing for."""

    added: tuple[RejectedPromotion, ...]
    matched: tuple[MatchedPromotion, ...]
    #: Rejected artifacts nothing is done for, each with the reason.
    skipped: tuple[dict[str, str], ...]

    @property
    def references(self) -> tuple[EntityRecord, ...]:
        """The references the take-back removes: what stands, until then, for work that can come back."""
        return (*(one.reference for one in self.added), *(one.reference for one in self.matched))


def rejected_promotions(notice: TakeBackSubject, held: Mapping[str, EntityRecord]) -> RejectedPromotions:
    """The promotions of `notice` (a rejection, or a withdrawn branch) this engagement can take back, given the
    references it holds by the enterprise artifact each stands for (`references_by_target`).

    A promotion that added the artifact is taken back through its reference. A rejected change to an
    artifact the enterprise already held — the artifact itself, or a relation it was given — is a promotion
    to take back where the reference records an entity of the engagement's own that it replaced.

    A rejected relation comes back with its owner, from the branch's relations file. Where its owner does not
    come back — the owner was accepted, and the engagement holds only a reference to it, which cannot own a
    directed relation — it is named among the skipped with the reason: never passed over in silence."""
    by_short = {
        stable_id(target): record for target, record in held.items() if _written_for(record, notice.rejected_at)
    }
    promoted = [change for change, rejected_as in notice.rejected if rejected_as == "promotion"]
    matched = {
        subject: found for change in promoted
        if (reference := by_short.get(subject := subject_of(change))) is not None
        and (found := _matched(reference)) is not None
    }
    added: list[RejectedPromotion] = []
    skipped: list[dict[str, str]] = []
    for change in promoted:
        subject = stable_id(change.key.artifact_id)
        if change.key.kind not in TAKEN_BACK_KINDS or subject in matched:
            continue
        reference = by_short.get(subject)
        reason = (
            "the enterprise repository already held it: the rejection was of a change to it, and its "
            "reference still stands for the artifact" if change.status != "added"
            else (
                "this engagement holds no reference to it from that promotion: it was taken back already, "
                "promoted again since, or not promoted from here"
            )
            if reference is None else None
        )
        if reason is None and reference is not None:
            added.append(RejectedPromotion(change, reference))
        else:
            skipped.append({"artifact_id": change.key.artifact_id, "reason": reason or ""})
    # A relation goes with its owner where the owner is rejected here too: restored with it, or skipped with it.
    restored = {stable_id(change.key.artifact_id) for change in promoted if change.key.kind == "entity"} | set(matched)
    skipped.extend(
        {"artifact_id": change.key.artifact_id, "reason": _relation_not_restored}
        for change in promoted if change.key.kind == "relation" and subject_of(change) not in restored
    )
    return RejectedPromotions(tuple(added), tuple(matched.values()), tuple(skipped))


def _written_for(reference: EntityRecord, rejected_at: datetime | None) -> bool:
    """Whether `reference` can stand for a promotion rejected at `rejected_at`: it was written before then. One
    written later is of a later promotion of the same artifact, which is not the rejection's to take back."""
    recorded = promotion_provenance(reference.extra)
    return rejected_at is None or recorded is None or recorded.made_before(rejected_at)


#: Why a rejected relation whose owner was not rejected with it is not restored.
_relation_not_restored = (
    "its owner was not rejected with it — the owner was accepted, or is not this engagement's to restore — and "
    "the engagement's reference to it cannot own a relation: state it again where the owner is held, if wanted"
)


def subject_of(change: DecidedChange) -> str:
    """The artifact a rejected change is of: itself, or for a relation the entity that owns it."""
    if change.key.kind == "relation":
        return parse_connection_id(change.key.artifact_id).src_short
    return stable_id(change.key.artifact_id)


def relations_path(path: str) -> str:
    """Where the relations of the entity stored at `path` are stored."""
    return str(Path(path).with_suffix(OUTGOING_SUFFIX))


@dataclass(frozen=True, slots=True)
class RestoreSource:
    """Where one promotion comes back to, how that was found, and what history says its relations were."""

    path: str
    origin: Origin
    #: The relations the artifact owned on the commit it was promoted on, each as the write path reads a
    #: section. Only read where the reference records nothing; empty otherwise.
    relations_in_history: tuple[dict[str, object], ...] = ()


def restore_source(promotion: RejectedPromotion, engagement_root: Path) -> RestoreSource:
    """Where `promotion` is restored to: as recorded, else as history holds it, else the enterprise path."""
    recorded = promotion.provenance
    if recorded is not None:
        return RestoreSource(recorded.path, "recorded")
    before = _commit_before_promotion(promotion, engagement_root)
    name = Path(promotion.enterprise_path).name
    then_held = paths_at(engagement_root, before) if before is not None else ()
    held = next((path for path in then_held if Path(path).name == name), None)
    if before is None or held is None:
        return RestoreSource(promotion.enterprise_path, "enterprise_path")
    relations = text_at(engagement_root, before, relations_path(held))
    return RestoreSource(
        held, "history",
        tuple(parse_outgoing_text(relations).connections) if relations is not None else (),
    )


def _commit_before_promotion(promotion: RejectedPromotion, engagement_root: Path) -> str | None:
    """The engagement commit the promotion was made on: the parent of the one that added the reference."""
    try:
        reference_path = promotion.reference.path.resolve().relative_to(engagement_root.resolve()).as_posix()
    except ValueError:
        return None
    added = commit_that_added(engagement_root, reference_path)
    return parent_of(engagement_root, added) if added is not None else None
