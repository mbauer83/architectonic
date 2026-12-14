"""Whether this deployment can carry out a review of the enterprise repository: the one owner of that answer.

Who may review is a different question, and not this module's: it is the `enterprise-maintainer` role's, decided
by the policy engine for every review operation (`default_policies`), and on an installation without accounts
the one user holds it. This module answers only what no role can change — whether the deployment *can* read a
review and carry a decision out. That takes an enterprise repository mounted here, which is a git clone, whose
`origin` is the remote the engagements publish their working branches to: a decision commits to `main` and is
pushed there, and the record of it is pushed beside it.

Reviewing once required the backend to run with `--admin-mode`. That switch is a deployment flag that authorised
a person, which a flag may not do (owner decision, 2026-12-14): it duplicated the role and refused a maintainer on
any other deployment. A credential the remote asks for is not checked here: whether one is needed is the
remote's to say when it is reached, and that refusal is typed already (`credential_refusal`), naming the
protocol and where the credential is read from.

Every surface reads this: REST and MCP refuse with it as `not_configured`, the background compaction of review
decisions runs only where it holds, and `/admin/api/server-info` reports it, from which the GUI offers Reviews.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.infrastructure.git.git_auth import remote_urls
from src.infrastructure.git.git_repository_state import is_repository_top_level


@dataclass(frozen=True)
class MissingReviewCapability:
    """What this deployment lacks to carry out a review, and how it is provided."""

    #: Which capability is missing, as a stable name a client can branch on.
    capability: str
    #: What to do to provide it, said to whoever runs the deployment.
    remedy: str
    #: The sentence a reader is shown.
    message: str


class ReviewNotPossibleHere(RuntimeError):
    """This deployment cannot carry out a review of the enterprise repository.

    Every surface answers it as `not_configured`, naming the capability and the remedy: a statement about the
    deployment, which nothing in the request can change."""

    def __init__(self, missing: MissingReviewCapability) -> None:
        super().__init__(missing.message)
        self.missing = missing
        self.capability = missing.capability
        self.remedy = missing.remedy


_NO_ENTERPRISE = MissingReviewCapability(
    capability="enterprise-mount",
    remedy="Mount the enterprise repository: name its clone under `enterprise.local` in arch-workspace.yaml, "
    "or start the backend with --enterprise-root.",
    message="This deployment serves no enterprise repository, so it has nothing to review.",
)
_NOT_A_CLONE = MissingReviewCapability(
    capability="enterprise-clone",
    remedy="Clone the enterprise remote at the enterprise repository's configured location.",
    message="The enterprise repository here is not a git clone, so a decision could not be committed or pushed.",
)
_NO_REMOTE = MissingReviewCapability(
    capability="enterprise-remote",
    remedy="Add the enterprise remote the engagements publish to as `origin` of the enterprise clone "
    "(git remote add origin <url>).",
    message="The enterprise clone has no `origin` remote, so there are no submitted reviews to read and a "
    "decision could not be pushed.",
)


def missing_review_capability(root: Path | None) -> MissingReviewCapability | None:
    """What a deployment whose enterprise repository is *root* lacks to carry out a review, or None."""
    if root is None:
        return _NO_ENTERPRISE
    if not is_repository_top_level(root):
        return _NOT_A_CLONE
    if not remote_urls(root).all:
        return _NO_REMOTE
    return None


def served_review_capability() -> MissingReviewCapability | None:
    """What the served deployment lacks to carry out a review, or None."""
    from src.infrastructure.rest.routers import state  # noqa: PLC0415 — the process's served deployment

    return missing_review_capability(state.maybe_enterprise_root())


def reviewed_repository() -> Path:
    """The enterprise checkout reviews are read and decided in, or `ReviewNotPossibleHere` naming what is missing."""
    from src.infrastructure.rest.routers import state  # noqa: PLC0415 — the process's served deployment

    root = state.maybe_enterprise_root()
    missing = missing_review_capability(root)
    if missing is not None or root is None:
        raise ReviewNotPossibleHere(missing or _NO_ENTERPRISE)
    return root
