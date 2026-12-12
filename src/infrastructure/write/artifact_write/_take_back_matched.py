"""Taking back a rejected promotion of an entity the enterprise already held one like.

Such a promotion replaced the engagement's entity with a reference to the enterprise's, and gave the
enterprise entity the relations the engagement's owned to what the enterprise holds. Rejected, those relations
are stated nowhere: the branch that held them will not reach `main`, and a reference owns no directed
relation. Taking back restores the engagement's own entity as it lay on the commit it was promoted on, with
every relation it stated then, and removes the reference; the enterprise's entity is not the engagement's to
touch and stays as it is.

Only a reference this promotion wrote records that commit. One the engagement held before the promotion
records nothing of it, and is left standing.
"""

from __future__ import annotations

from src.domain.artifact_id import stable_id
from src.infrastructure.git.git_history_reads import text_at
from src.infrastructure.write.artifact_write._promote_file_ops import retarget_outgoing_references
from src.infrastructure.write.artifact_write._take_back_relations import (
    Act,
    TakenBack,
    add_relation,
    restore_original,
    take_over_the_relations_of,
)
from src.infrastructure.write.artifact_write._take_back_sources import MatchedPromotion, relations_path
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_text
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file


def take_back_matched(promotion: MatchedPromotion, act: Act) -> TakenBack | str:
    """Restore the engagement's entity `promotion` replaced; the reason, where nothing is done."""
    recorded = promotion.provenance
    content = text_at(act.engagement_root, recorded.commit, recorded.path) if recorded.commit else None
    target = act.engagement_root / recorded.path
    if content is None:
        return "this engagement's history does not hold the entity as it was promoted"
    if target.exists():
        return f"the engagement already holds a file at {recorded.path}"
    taken = TakenBack(
        artifact_id=promotion.artifact_id, kind="entity", name=promotion.reference.name,
        reference_id=promotion.reference.artifact_id, restored_to=recorded.path, origin="recorded",
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    write_file(act.held.hold(target), content)
    relations = act.held.hold(target.with_suffix(OUTGOING_SUFFIX))
    for original in recorded.relations:
        restore_original(original, relations, act, taken)
    stated_then = text_at(act.engagement_root, recorded.commit, relations_path(recorded.path))
    for section in parse_outgoing_text(stated_then).connections if stated_then is not None else ():
        add_relation(relations, section, act, taken)
    take_over_the_relations_of(promotion.reference, relations, act, taken)
    retarget_outgoing_references(taken.reference_id, taken.artifact_id, act.engagement_root)
    remove_file(act.held.hold(promotion.reference.path))
    act.answered.add(stable_id(promotion.enterprise_id))
    return taken
