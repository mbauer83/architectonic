"""What a promotion records on the reference it writes is read back as it was written. [B214]

The record is written by the promotion and read by taking it back, months apart and by different code: the
pair is tested, over what the record permits — every outcome, and every field a relation may state.
"""

from __future__ import annotations

from src.application.modeling.artifact_write_formatting import format_entity_markdown
from src.application.modeling.enterprise_reference import PROMOTED_FROM
from src.application.modeling.promotion_provenance import (
    PromotionProvenance,
    RelationOriginal,
    promotion_provenance,
    provenance_frontmatter,
)
from src.domain.repository.frontmatter import parse_frontmatter

_FULL = {
    "connection_type": "archimate-serving", "target_entity": "APP@1.Tgt.target", "description": "Serves it:\n\n- daily",
    "src_multiplicity": "1", "tgt_multiplicity": "0..*", "associated_entities": ["REQ@1.Why.reason"],
    "specialization": "batch", "metadata": {"protocol": "sftp", "ports": [22, 2222]},
}

_RECORDED = PromotionProvenance(
    path="projects/payments/model/application/application-component/APP@1.Src.source.md",
    commit="4f0c2d1e9a7b4c6d8e0f1a2b3c4d5e6f7a8b9c0d",
    promoted_at="2026-12-14T15:33:17.345Z",
    relations=(
        RelationOriginal("downgrade", _FULL, stand_in="archimate-association"),
        RelationOriginal("leave_behind", {"connection_type": "archimate-flow", "target_entity": "APP@2.B.b"}),
        RelationOriginal("rehome", {"connection_type": "archimate-association", "target_entity": "APP@3.C.c",
                                    "description": "Considered together."}),
    ),
)


def _through_a_reference_file(provenance: PromotionProvenance) -> PromotionProvenance | None:
    written = format_entity_markdown(
        artifact_id="GAR@1.Ref.source", artifact_type="global-artifact-reference", name="Source", version="0.1.0",
        status="active", last_updated="2026-12-09", summary="A reference.", properties=None, notes=None,
        display_section_id="archimate", display_content="label: Source",
        extra_frontmatter=provenance_frontmatter(provenance),
    )
    return promotion_provenance(parse_frontmatter(written))


def test_what_is_recorded_is_read_back_equal() -> None:
    assert _through_a_reference_file(_RECORDED) == _RECORDED


def test_a_record_of_the_place_alone_is_read_back_equal() -> None:
    bare = PromotionProvenance(path="model/motivation/requirement/REQ@1.A.a.md")

    assert _through_a_reference_file(bare) == bare
    assert provenance_frontmatter(bare) == {PROMOTED_FROM: {"path": bare.path}}, "nothing is written unsaid"


def test_a_reference_no_promotion_wrote_records_nothing() -> None:
    assert promotion_provenance({"global-artifact-id": "REQ@1.A.a"}) is None
    assert promotion_provenance({PROMOTED_FROM: "somewhere"}) is None
    assert promotion_provenance({PROMOTED_FROM: {"commit": "abc"}}) is None, "a record without a place is none"


def test_a_relation_the_record_cannot_read_is_left_out_and_the_rest_is_kept() -> None:
    stated = provenance_frontmatter(_RECORDED)[PROMOTED_FROM]
    assert isinstance(stated, dict)
    unreadable = {"outcome": "reversed", "type": "archimate-flow", "target": "APP@9.Z.z"}
    stated["relations"] = [unreadable, *stated["relations"]]

    read = promotion_provenance({PROMOTED_FROM: stated})

    assert read is not None and read.relations == _RECORDED.relations


def test_a_promotion_is_before_a_rejection_decided_after_it_and_not_one_decided_before() -> None:
    """A rejection can only be of a promotion made before it; a reference written later is of a later one."""
    from datetime import UTC, datetime

    made = _through_a_reference_file(_RECORDED)
    assert made is not None
    assert made.made_before(datetime(2026, 12, 14, 15, 36, 0, tzinfo=UTC))
    assert not made.made_before(datetime(2026, 12, 14, 15, 33, 17, 300_000, tzinfo=UTC)), "to the millisecond"
    assert PromotionProvenance(path="a.md").made_before(datetime(2000, 1, 1, tzinfo=UTC)), "unsaid: taken as before"
