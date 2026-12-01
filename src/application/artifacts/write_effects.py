"""A write may change only content its writer may write — judged on what it changes, not what it names.

A write is asked for by naming one artifact, and may reach others: a delete takes an entity's relations
with it, a rename rewrites the diagrams that draw it, a batch touches whatever it lists. Deciding the
request on the named artifact alone would let a writer of one space change another through such an
effect. So the decision that counts is made here, on the files a transaction is about to publish, at
the one place every transaction passes — after everything is staged and before anything is installed.

**What this covers is the writes that publish through a transaction**: the batch writes, and every
write of one entity, relation, document or diagram (`artifact_write.single_write`). The operations that
are made only of such writes are a register (`operations.confined_writes`), and those are the writes a
role in a space is let through to (`AccessRuntime._within_a_space`). Any other write — a group
operation, an import, a repair of the whole engagement — writes in place, is decided on the operation
alone, and takes a role on the engagement.

The writer's scope is the one bound to the unit of work (`visibility.writer_scope`). Work nobody bound
a writer for is the system's own and is not held to one; a writer of the whole engagement is not either.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from pathlib import Path, PurePosixPath

from src.application.artifacts.visibility import VisibilityScope, writer_scope
from src.application.repo_path_helpers import group_fn
from src.domain.repository.artifact_location import artifact_kind_at, owner_of_generated_path
from src.domain.repository.frontmatter import parse_frontmatter

OUTSIDE_YOUR_SCOPE = "outside_your_scope"


class OutsideYourScope(PermissionError):
    """A write would change content its writer may not write. Nothing of the write was published.

    Not a `ValueError`: the write path's own refusals are, and are answered as a request that was wrong.
    This one is a decision about who is asking.
    """

    code = OUTSIDE_YOUR_SCOPE

    def __init__(self, count: int) -> None:
        super().__init__(
            "This change would also change content outside the spaces you may write "
            f"({count} file{'s' if count != 1 else ''}), so none of it was made. Ask someone who writes "
            "there, or remove what connects the two first."
        )
        self.count = count


class LeavesHiddenContentInconsistent(OutsideYourScope):
    """A write that is the writer's to make, and would break something the writer cannot read — content
    of another space that refers to what is being removed. It is refused in one fixed sentence: saying
    more would say what is there."""

    def __init__(self) -> None:
        PermissionError.__init__(
            self,
            "This change would leave content you can't see inconsistent. Ask an administrator of the engagement.",
        )
        self.count = 0


def _type_stated_at(path: Path) -> str | None:
    """The type an artifact file states, as it will be published; None for one the change removes, whose
    type a write cannot be held to — refused where a type of its kind is withheld from the writer."""
    try:
        stated = parse_frontmatter(path.read_text(encoding="utf-8")).get("artifact-type")
    except (OSError, UnicodeDecodeError):
        return None
    return stated if isinstance(stated, str) else None


def outside(scope: VisibilityScope, tier: str, repo_root: Path, relative_paths: Iterable[str]) -> list[str]:
    """The paths among `relative_paths` that `scope` does not admit a write to. A root of a tier this
    process cannot name is admitted nothing."""
    refused = []
    for relative in relative_paths:
        kind = artifact_kind_at(PurePosixPath(relative))
        if kind is not None:
            # The type it states: what an entity's withheld types are held to, and ignored for any other kind.
            stated_type = _type_stated_at(repo_root / relative)
            if not scope.admits(tier, kind, group_fn(repo_root / relative, repo_root), stated_type):
                refused.append(relative)
            continue
        generated = owner_of_generated_path(PurePosixPath(relative))
        # What a kind generates — a rendered picture, an include — follows from its sources, which are
        # judged as themselves. It is admitted to a writer of that kind anywhere; anything that is
        # neither an artifact nor generated from one is not a restricted writer's to change.
        if generated is None or not scope.writes_some(tier, generated.name):
            refused.append(relative)
    return refused


def refuse_effects_outside_the_writers_scope(
    repo_root: Path, tier: str, relative_paths: Iterable[str], *, exempt: Collection[str] = (),
) -> None:
    """Raise `OutsideYourScope` where the transaction about to be published reaches further than its
    writer does. The message counts the files and names none: it may admit that something is there, and
    not what.

    `exempt` names the files among them that are not held to the writer's scope, for one of two reasons
    the write path establishes before it asks:

    * *maintenance* — the writer did not change the file, the product did, to keep the model consistent
      with the writer's change: the relations that name a renamed entity, the links to a moved document.
      Refusing those would make an entity unrenameable by its own editors as soon as anyone elsewhere
      related to it.
    * *a relation that is the writer's by its other end* — a relation is stored beside one of its ends,
      and one whose type the ontology gives to either end (`ownership: either`) is as much the other
      end's editors' to make, change and remove.

    Everything not named there is the writer's own change to content of that place, and is held to it.
    """
    scope = writer_scope()
    if scope.is_unrestricted:
        return
    refused = outside(scope, tier, repo_root, [path for path in relative_paths if path not in exempt])
    if refused:
        raise OutsideYourScope(len(refused))
