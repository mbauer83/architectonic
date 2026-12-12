"""An aborted promotion removes what it wrote, and not what another writer of the enterprise checkout wrote
inside its bracket. [B192]

The product's own writers of a checkout are serialised: in one process by the write queue and the workspace
gate, across processes by the serving data lock (one backend per deployment) and by `arch-repair upgrade`
refusing while a backend serves. Nothing serialises a writer outside the product — git by hand, an editor,
another tool. So the git transaction's abort undoes its own journal — the files it copied in, the files it
changed — and moves HEAD back only where HEAD is still at its checkpoint; where another writer committed
meanwhile, it leaves HEAD and says so (0.14.0 promotion findings, item 5, option b).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write.promote_transaction import GitWorktreeTransaction
from tests.support.git_workflow_fixtures import build_workflow_pair, git, write_entity

_OUTSIDER = "REQ@1000000901.Outs.written-meanwhile"
_PROMOTED = "REQ@1000000902.Prom.what-the-promotion-wrote"


@pytest.fixture
def bracket(tmp_path: Path):  # noqa: ANN201
    _engagement, enterprise = build_workflow_pair(tmp_path)
    transaction = GitWorktreeTransaction(enterprise)
    transaction.begin()
    transaction.copied.append(write_entity(enterprise, _PROMOTED, "What The Promotion Wrote"))
    return enterprise, transaction


def test_a_file_another_writer_added_inside_the_bracket_survives_the_abort(bracket) -> None:
    enterprise, transaction = bracket
    written_meanwhile = write_entity(enterprise, _OUTSIDER, "Written Meanwhile")

    transaction.abort()

    assert written_meanwhile.is_file()


def test_a_commit_another_writer_made_inside_the_bracket_survives_the_abort(bracket) -> None:
    enterprise, transaction = bracket
    committed_meanwhile = write_entity(enterprise, _OUTSIDER, "Committed Meanwhile")
    git(enterprise, "add", "--", str(committed_meanwhile))
    git(enterprise, "commit", "-q", "-m", "saved by another process meanwhile")
    commit = git(enterprise, "rev-parse", "HEAD")

    transaction.abort()

    assert git(enterprise, "merge-base", "--is-ancestor", commit, "HEAD") == ""


def test_the_abort_removes_what_the_promotion_wrote(bracket) -> None:
    enterprise, transaction = bracket

    assert transaction.abort() == ()

    assert not (enterprise / "model" / "motivation" / "requirement" / f"{_PROMOTED}.md").exists()
    assert git(enterprise, "status", "--porcelain") == ""


def test_an_abort_that_finds_head_moved_leaves_it_and_says_so(bracket) -> None:
    enterprise, transaction = bracket
    committed_meanwhile = write_entity(enterprise, _OUTSIDER, "Committed Meanwhile")
    git(enterprise, "add", "--", str(committed_meanwhile))
    git(enterprise, "commit", "-q", "-m", "saved by another process meanwhile")
    commit = git(enterprise, "rev-parse", "HEAD")

    said = transaction.abort()

    assert git(enterprise, "rev-parse", "HEAD") == commit
    assert len(said) == 1 and "HEAD was left where it is" in said[0], said
    assert not (enterprise / "model" / "motivation" / "requirement" / f"{_PROMOTED}.md").exists()
