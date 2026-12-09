"""Where a promotion that is taken back is restored from, and where to.

Three sources, in the order they are trusted:

* **the reference's own record** (`promotion_provenance`): the place the artifact lay and the original of
  each relation that did not go along. A promotion writes it;
* **the engagement's history**, for a reference written before that record existed: the commit that added
  the reference is the promotion, and the commit it was made on still holds the artifact and its relations
  as they were;
* **the enterprise path**, where neither says: the artifact comes back where the enterprise repository
  held it, and the relations the promotion dropped are named as not restored.

The artifact's content always comes from the tip of the rejected branch — what the reviewer decided on.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.application.modeling.promotion_provenance import PromotionProvenance, promotion_provenance
from src.application.modeling.review_units import DecidedChange
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.git.git_history_reads import commit_that_added, parent_of, paths_at, text_at
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_text
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX

#: How the place an artifact is restored to was found.
Origin = Literal["recorded", "history", "enterprise_path"]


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
