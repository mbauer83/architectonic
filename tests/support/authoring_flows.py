"""The self-model as an author meets it, and the invariants an authoring flow must keep over it.

Tests of single tools run on fixtures of a few elements each, and fifteen defects that a real model
authored through MCP met went past them: a diagram that recorded an element it no longer drew, a
deletion that left a file it said it had removed, a sync that re-projected the body and kept the
lists. What those fixtures lacked was the model's own shape — diagrams of every type drawing the same
elements, scope-bound projections, hand-laid layouts — so the flows here run on a copy of the
self-model, which has all of them.

Nothing here counts live content. Each invariant is stated as *what a step may not introduce*:

* `verification_errors` — every error the verifier reports, as (file, code, message). A step's
  errors are compared with the ones before it, so content that is imperfect today does not fail a
  flow it did not take part in.
* `drawing_disagreements` — a diagram whose stored `entity-ids-used`/`connection-ids-used` say
  something other than what its body draws, read through the product's own owners: the reconcile's
  readers of a body for a diagram the reconcile owns, a re-projection for a scope-bound one, and for
  every diagram that each id it records names something the model holds.
* `tree_digest` — every file of the repository, so a refused call can be shown to have changed none.
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.verification.artifact_verifier_types import Severity
from src.application.verification.drawn_relations import diagram_body_is_reconcile_owned
from src.domain.artifact_id import stable_conn_id, stable_id
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.artifact_mcp import context
from src.infrastructure.write import artifact_write_ops
from src.infrastructure.write.artifact_write._sync_helpers import (
    infer_connections_from_puml,
    infer_entities_from_puml,
)
from src.infrastructure.write.artifact_write.diagram_membership import is_scope_bound
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file

SELF_MODEL = Path(__file__).resolve().parents[2] / "engagements" / "ENG-ARCH-REPO" / "architecture-repository"

#: What a repository directory holds that is not its content: version control, and the log a write
#: keeps while it publishes. Copied neither way, and not part of a digest. `.arch-repo` is content —
#: document schemas, groups, viewpoints — and a copy without it verifies every document as unknown.
_NOT_CONTENT = (".git", "transactions")


def _is_content(relative: Path) -> bool:
    return not any(part in _NOT_CONTENT for part in relative.parts)


def repository_under(root: Path) -> Path:
    """Where a copied repository sits under *root*: an engagement of its own, never the self-model's."""
    return root / "engagements" / "ENG-FLOW" / "architecture-repository"


def copy_repository(source: Path, root: Path) -> Path:
    """*source* copied under *root* without its index, so the copy is read afresh."""
    repo = repository_under(root)
    shutil.copytree(source, repo, ignore=shutil.ignore_patterns(*_NOT_CONTENT))
    return repo


def tree_digest(repo: Path) -> str:
    """One digest of every content file's path and bytes: equal digests, unchanged repository."""
    digest = hashlib.sha256()
    for path in sorted(p for p in repo.rglob("*") if p.is_file() and _is_content(p.relative_to(repo))):
        digest.update(str(path.relative_to(repo)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _key(repo: Path) -> str:
    return context.roots_key([repo])


def verification_errors(repo: Path) -> frozenset[tuple[str, str, str]]:
    """Every error the verifier reports over *repo*, as (file, code, message)."""
    verifier = context.verifier_for(_key(repo), include_registry=True)
    return frozenset(
        (str(Path(result.path).relative_to(repo)) if Path(result.path).is_relative_to(repo) else str(result.path),
         issue.code, issue.message)
        for result in verifier.verify_all(repo, include_diagrams=True)
        for issue in result.issues
        if issue.severity == Severity.ERROR
    )


@dataclass(frozen=True)
class Disagreement:
    """One way a diagram's stored lists and its body say different things."""

    diagram: str
    kind: str
    reference: str


def _recorded(frontmatter: Mapping[str, object], key: str) -> list[str]:
    raw = frontmatter.get(key)
    return [str(item) for item in raw] if isinstance(raw, list) else []


def _reprojected_lists(repo: Path, diagram_id: str) -> tuple[set[str], set[str]] | None:
    """The lists a re-projection of a scope-bound diagram records, asked of the sync, writing nothing."""
    key = _key(repo)
    result = artifact_write_ops.refresh_diagram(
        repo_root=repo, store=context.repo_cached(key), verifier=context.verifier_for(key, include_registry=True),
        clear_repo_caches=lambda _changed: None, artifact_id=diagram_id, dry_run=True,
    )
    if result.content is None:
        return None
    fm = parse_frontmatter(result.content)
    return (
        {stable_id(item) for item in _recorded(fm, "entity-ids-used")},
        {stable_conn_id(item) for item in _recorded(fm, "connection-ids-used")},
    )


def drawing_disagreements(repo: Path, diagram_ids: Iterable[str] | None = None) -> frozenset[Disagreement]:
    """Where a diagram's stored id lists and what its body draws disagree, for *diagram_ids* or every one.

    Three readings, each the product's own: an id recorded must name something the model holds; a
    diagram the reconcile owns must record exactly the entities and relations the reconcile reads out
    of its body; a scope-bound diagram must record what a re-projection of its scope records.
    """
    store = context.repo_cached(_key(repo))
    catalog = process_runtime_catalogs().diagram_types
    entities = {stable_id(item) for item in store.entity_ids()}
    connections = {stable_conn_id(item) for item in store.connection_ids()}
    wanted = None if diagram_ids is None else {stable_id(item) for item in diagram_ids}
    found: set[Disagreement] = set()
    for diagram in store.list_diagrams():
        if wanted is not None and stable_id(diagram.artifact_id) not in wanted:
            continue
        parsed = parse_diagram_file(diagram.path)
        fm = parsed.frontmatter
        stored_entities = {stable_id(item) for item in _recorded(fm, "entity-ids-used")}
        stored_connections = {stable_conn_id(item) for item in _recorded(fm, "connection-ids-used")}
        name = diagram.artifact_id
        found |= {Disagreement(name, "records a missing entity", item) for item in stored_entities - entities}
        found |= {
            Disagreement(name, "records a missing connection", item) for item in stored_connections - connections
        }
        if diagram_body_is_reconcile_owned(fm, catalog):
            drawn_entities = {
                stable_id(record.artifact_id) for record in infer_entities_from_puml(parsed.puml_body, store)[0]
            }
            drawn_connections = {
                stable_conn_id(record.artifact_id) for record in infer_connections_from_puml(parsed.puml_body, store)[0]
            }
        elif is_scope_bound(parsed):
            reprojected = _reprojected_lists(repo, diagram.artifact_id)
            if reprojected is None:
                found.add(Disagreement(name, "cannot be re-projected", ""))
                continue
            drawn_entities, drawn_connections = reprojected
        else:
            continue
        found |= {Disagreement(name, "records an entity it does not draw", i) for i in stored_entities - drawn_entities}
        found |= {Disagreement(name, "draws an entity it does not record", i) for i in drawn_entities - stored_entities}
        found |= {
            Disagreement(name, "records a relation it does not draw", i) for i in stored_connections - drawn_connections
        }
        found |= {
            Disagreement(name, "draws a relation it does not record", i) for i in drawn_connections - stored_connections
        }
    return frozenset(found)


#: What a direct tool call raises when it refuses: the write path's refusals are these, never a crash.
REFUSALS = (ValueError, RuntimeError, PermissionError, LookupError)


def refused_in_band(answer: object) -> bool:
    """Whether a tool answered a refusal rather than raising one: a committed call that wrote nothing,
    or a batch whose verification failed."""
    if not isinstance(answer, dict):
        return False
    if answer.get("dry_run") is False and answer.get("wrote") is False:
        return True
    verification = answer.get("batch_verification")
    return answer.get("committed") is False or (isinstance(verification, dict) and verification.get("valid") is False)


@dataclass
class Flow:
    """A repository an authoring flow runs on, held after each step to what a step may not do."""

    repo: Path
    errors: frozenset[tuple[str, str, str]]
    disagreements: frozenset[Disagreement]

    @classmethod
    def over(cls, repo: Path) -> Flow:
        return cls(repo, verification_errors(repo), drawing_disagreements(repo))

    @property
    def root(self) -> str:
        return str(self.repo)

    def store(self) -> Any:
        return context.repo_cached(_key(self.repo))

    def call(self, what: str, act: Callable[[], Any]) -> Any:
        """One tool call: its answer, or the exception it refused with. A refusal must change no file."""
        before = tree_digest(self.repo)
        try:
            answer = act()
        except REFUSALS as refused:
            assert tree_digest(self.repo) == before, f"{what}: refused ({refused}) and changed files"
            return refused
        if refused_in_band(answer):
            assert tree_digest(self.repo) == before, f"{what}: refused in its answer and changed files"
        return answer

    def check(self, what: str) -> None:
        """No verifier error, and no diagram disagreeing with its body, that was not there before the step."""
        errors = verification_errors(self.repo)
        disagreements = drawing_disagreements(self.repo)
        introduced = sorted(errors - self.errors)
        assert not introduced, f"{what} introduced verifier errors: {introduced}"
        left = sorted(map(str, disagreements - self.disagreements))
        assert not left, f"{what} left diagrams disagreeing with their bodies: {left}"
        self.errors, self.disagreements = errors, disagreements

    def step(self, what: str, act: Callable[[], Any]) -> Any:
        """One call that is a step of its own: the call, then the check."""
        answer = self.call(what, act)
        self.check(what)
        return answer
