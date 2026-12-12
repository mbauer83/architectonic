"""A rejected promotion of an entity the enterprise already held one like is taken back too. [B214]

Such a promotion leaves the engagement a reference to the enterprise's entity and gives that entity the
relations the engagement's owned to what the enterprise holds. Rejected, those relations were stated nowhere,
and taking back did nothing for them: the rejection read as one of a change to an enterprise artifact. Taken
back, the engagement's own entity lies where it lay with every relation it stated, under each way the match
was resolved; the enterprise's entity is left as it is.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.enterprise_review.change_notice_store import shown_notices
from src.infrastructure.enterprise_review.review_accept import ChosenChange
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import read_reviews
from src.infrastructure.write.artifact_write.promotion_take_back import (
    references_awaiting_take_back,
    take_back_promotions,
)
from src.infrastructure.write.artifact_write.verify import collect_verification_errors
from tests.support.change_submission_fixtures import reviewer_clone
from tests.support.git_workflow_fixtures import git, write_entity
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, owned_relations, reference_to

#: The enterprise's own entity of the same type and name as `PROMOTED`, on its `main`.
HELD = "REQ@1000000811.PrmE.promoted-requirement"
_ENTITY = Path("model/motivation/requirement") / f"{PROMOTED}.md"
STRATEGIES = ("accept_enterprise", "accept_engagement", "merge")


def _promote_onto_a_match_and_have_it_rejected(workspace, tmp_path: Path, strategy: str):
    """The enterprise holds `HELD` on `main`; `PROMOTED` is promoted onto it, submitted and rejected whole."""
    client, engagement, enterprise, repo = workspace
    write_entity(enterprise, HELD, "Promoted Requirement")
    git(enterprise, "add", "-A")
    git(enterprise, "commit", "-q", "-m", "the enterprise holds a requirement of the same name")
    git(enterprise, "push", "-q", "origin", "HEAD:main")
    repo.refresh()
    resolution: dict[str, object] = {"engagement_id": PROMOTED, "strategy": strategy}
    if strategy == "merge":
        resolution["merged_fields"] = {"version": "0.2.0"}
    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": STATED, "dry_run": False,
        "conflict_resolutions": [resolution],
    }).json()
    assert done["executed"], done
    git(engagement, "add", "-A")
    git(engagement, "commit", "-q", "-m", "promote a requirement the enterprise holds")
    assert client.post("/api/sync/enterprise/save", json={"message": "promote"}).status_code == 200
    assert client.post("/api/sync/enterprise/submit").status_code == 200
    reviewer = reviewer_clone(enterprise, tmp_path)
    (review,) = read_reviews(reviewer)
    reject_changes(
        reviewer, review.review_id,
        [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()], reason="No.",
    )
    git(enterprise, "fetch", "-q", "--prune", "origin")
    repo.refresh()
    (notice,) = shown_notices(repo, None)
    return notice


@pytest.mark.verifies("REQ@1796829054.ssictCM")
@pytest.mark.parametrize("strategy", STRATEGIES)
def test_taking_back_restores_the_engagements_entity_with_every_relation_it_stated(
    relations_workspace, tmp_path: Path, strategy: str,
) -> None:
    _client, engagement, enterprise, repo = relations_workspace
    relations_before = owned_relations(engagement)
    entity_before = (engagement / _ENTITY).read_text(encoding="utf-8")
    held_before = owned_relations(enterprise)
    notice = _promote_onto_a_match_and_have_it_rejected(relations_workspace, tmp_path, strategy)
    assert reference_to(engagement, HELD) is not None and not (engagement / _ENTITY).exists()

    report = take_back_promotions(repo, notice, dry_run=False)

    assert report.executed, report
    (taken,) = report.taken_back
    assert (taken.artifact_id, taken.restored_to) == (PROMOTED, _ENTITY.as_posix())
    assert taken.not_restored == [] and report.skipped == []
    assert owned_relations(engagement) == relations_before
    assert (engagement / _ENTITY).read_text(encoding="utf-8") == entity_before
    assert reference_to(engagement, HELD) is None
    assert report.notice_dismissed is True, "nothing else is left on the notice"
    assert not taken.removed_from_enterprise_checkout and list(enterprise.rglob(f"{HELD}.md"))
    assert owned_relations(enterprise).keys() >= held_before.keys()
    assert collect_verification_errors(engagement, include_diagrams=True) == []


def test_a_dry_run_names_the_entity_and_changes_nothing(relations_workspace, tmp_path: Path) -> None:
    _client, engagement, enterprise, repo = relations_workspace
    notice = _promote_onto_a_match_and_have_it_rejected(relations_workspace, tmp_path, "accept_enterprise")
    promoted = owned_relations(engagement)
    status = git(engagement, "status", "--short"), git(enterprise, "status", "--short")

    report = take_back_promotions(repo, notice, dry_run=True)

    assert not report.executed and report.verification_errors == []
    assert [one.artifact_id for one in report.taken_back] == [PROMOTED]
    assert owned_relations(engagement) == promoted
    assert (git(engagement, "status", "--short"), git(enterprise, "status", "--short")) == status
    assert reference_to(engagement, HELD) is not None


def test_its_reference_is_one_that_awaits_take_back(relations_workspace, tmp_path: Path) -> None:
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _promote_onto_a_match_and_have_it_rejected(relations_workspace, tmp_path, "accept_enterprise")

    assert references_awaiting_take_back(repo, notice) == (reference_to(engagement, HELD).artifact_id,)

    take_back_promotions(repo, notice, dry_run=False)

    assert references_awaiting_take_back(repo, notice) == ()


@pytest.mark.parametrize("surface", ["rest", "cli"])
def test_a_cleanup_of_broken_references_leaves_it_for_the_take_back(
    relations_workspace, tmp_path: Path, surface: str, capsys: pytest.CaptureFixture[str],
) -> None:
    """A reference to a rejected promotion resolves to nothing the enterprise holds, and is not broken."""
    import json

    from src.infrastructure.rest.contracts.connections import BrokenReferenceCleanupResponse
    from src.infrastructure.rest.routers.connections.router import CleanupBrokenRefsBody
    from src.infrastructure.rest.routers.connections.router import cleanup_broken_refs as rest_cleanup
    from src.infrastructure.write.artifact_write.cleanup_broken_refs import cleanup_broken_refs
    from src.infrastructure.write.artifact_write.cleanup_broken_refs_command import main
    from tests.infrastructure.promotion.test_a_rejected_promotion_is_taken_back import _promote_and_have_it_rejected

    _client, engagement, enterprise, repo = relations_workspace
    relations_before = owned_relations(engagement)
    notice = _promote_and_have_it_rejected(relations_workspace, tmp_path, STATED)
    # The enterprise checkout is where a rejected branch leaves it once its work is put away: on `main`.
    git(enterprise, "checkout", "-q", "main")
    repo.refresh()
    reference = reference_to(engagement, PROMOTED).artifact_id
    unasked = cleanup_broken_refs(engagement, enterprise, dry_run=True, awaiting_take_back={})
    assert unasked.broken_grfs == [reference], "the reference reads as broken to whoever is told of no notice"

    if surface == "rest":
        report = BrokenReferenceCleanupResponse.model_validate(
            rest_cleanup(CleanupBrokenRefsBody(dry_run=False))
        ).model_dump()
    else:
        capsys.readouterr()
        main(["--repo-root", str(engagement), "--enterprise-root", str(enterprise), "--json", "--execute"])
        report = json.loads(capsys.readouterr().out)

    assert report["broken_grfs"] == [] and report["actions"] == []
    assert [(one["reference_id"], one["notice_id"], one["notice_shown"]) for one in report["awaiting_take_back"]] == [
        (reference, notice.notice_id, True),
    ]
    assert reference_to(engagement, PROMOTED) is not None

    assert take_back_promotions(repo, notice, dry_run=False).executed
    assert owned_relations(engagement) == relations_before
