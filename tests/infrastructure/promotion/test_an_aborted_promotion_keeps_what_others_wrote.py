"""An aborted promotion removes what it wrote, and not what another writer of the enterprise checkout wrote
inside its bracket. [B192]

The product's own writers of a checkout are serialised: in one process by the write queue and the workspace
gate, across processes by the serving data lock (one backend per deployment) and by `arch-repair upgrade`
refusing while a backend serves. Nothing serialises a writer outside the product — git by hand, an editor,
another tool — and the git transaction's abort resets the branch to its checkpoint and cleans every
untracked content file. Both cases below reproduce; they are held as expected failures until the owner
decides how the bracket is to be protected (see the 0.14.0 promotion findings, item 5).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write.promote_transaction import GitWorktreeTransaction
from tests.support.git_workflow_fixtures import build_workflow_pair, git, write_entity

_OUTSIDER = "REQ@1000000901.Outs.written-meanwhile"
_PENDING = "no cross-process lock serialises a writer outside the product; owner decision (B192 item 5)"


@pytest.fixture
def bracket(tmp_path: Path):  # noqa: ANN201
    _engagement, enterprise = build_workflow_pair(tmp_path)
    transaction = GitWorktreeTransaction(enterprise)
    transaction.begin()
    write_entity(enterprise, "REQ@1000000902.Prom.what-the-promotion-wrote", "What The Promotion Wrote")
    return enterprise, transaction


@pytest.mark.xfail(strict=True, reason=_PENDING)
def test_a_file_another_writer_added_inside_the_bracket_survives_the_abort(bracket) -> None:
    enterprise, transaction = bracket
    written_meanwhile = write_entity(enterprise, _OUTSIDER, "Written Meanwhile")

    transaction.abort()

    assert written_meanwhile.is_file()


@pytest.mark.xfail(strict=True, reason=_PENDING)
def test_a_commit_another_writer_made_inside_the_bracket_survives_the_abort(bracket) -> None:
    enterprise, transaction = bracket
    committed_meanwhile = write_entity(enterprise, _OUTSIDER, "Committed Meanwhile")
    git(enterprise, "add", "--", str(committed_meanwhile))
    git(enterprise, "commit", "-q", "-m", "saved by another process meanwhile")
    commit = git(enterprise, "rev-parse", "HEAD")

    transaction.abort()

    assert git(enterprise, "merge-base", "--is-ancestor", commit, "HEAD") == ""
