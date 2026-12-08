"""Atomic, version-checked persistence of candidate architectures in the engagement."""
from __future__ import annotations

import fcntl
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from src.application.artifacts.stored_ids import stored_id
from src.application.change_sets.base import record_revision
from src.application.change_sets.candidate_architecture import (
    CandidateArchitecture,
    MalformedCandidateArchitecture,
    refused_transition,
    refused_while_targeted,
)
from src.application.change_sets.candidate_recorded_form import dump_candidate, load_candidate, to_mapping
from src.application.change_sets.ordering import application_order
from src.application.change_sets.stacking import sets_beneath, stack_of
from src.domain.artifact_id import parse_entity_id
from src.domain.repository.artifact_location import artifact_kind
from src.infrastructure.atomic_file import write_atomic

KIND = artifact_kind("candidate-architecture")


def read_candidate_path(path: Path) -> CandidateArchitecture | None:
    try:
        return load_candidate(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _announce(path: Path) -> None:
    """Tell every loaded index that the candidate file at *path* changed."""
    # Imported here: the index reads candidate files through this module (`read_candidate_path`).
    from src.infrastructure.artifact_index import notify_paths_changed  # noqa: PLC0415

    notify_paths_changed([path])


class CandidateConflict(ValueError):
    pass


class NotStored(ValueError):
    """What a request names — a candidate, an analysis, a diagram — is not stored. A refusal, with a sentence:
    a `ValueError`, as the write path's refusals are, so every transport answers it in words (REST as 404)."""


class CandidateArchitectureStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.directory = root.joinpath(*KIND.roots[0])

    def path(self, ref: str) -> Path:
        if Path(ref).name != ref or parse_entity_id(ref).prefix != KIND.id_prefix:
            raise MalformedCandidateArchitecture(f"Expected a candidate architecture id, got {ref!r}.")
        path = self.directory / (ref + KIND.suffixes[0])
        if self.directory.is_symlink() or path.is_symlink():
            raise MalformedCandidateArchitecture("A candidate file and its directory must be local repository paths.")
        return path

    def stored_id(self, ref: str) -> str | None:
        """The id a stored candidate carries, for *ref* in either spelling; None when none is stored.

        A candidate's file is named by the id it was given, slug included. A caller may hold the short
        form (`PREFIX@epoch.random`), which is the same identity (`canonical_entity_key`).
        """
        if self.path(ref).is_file():  # also refuses what is not a candidate id, in the store's own words
            return ref
        return stored_id(self.root, KIND.name, ref)

    def find(self, ref: str) -> CandidateArchitecture | None:
        stored = self.stored_id(ref)
        if stored is None:
            return None
        path = self.path(stored)
        try:
            candidate = load_candidate(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        if candidate.id != stored:
            raise MalformedCandidateArchitecture(f"{path.name} declares another candidate, {candidate.id}.")
        return candidate

    def require(self, ref: str) -> CandidateArchitecture:
        found = self.find(ref)
        if found is None:
            raise NotStored(
                f"No candidate architecture {ref} is stored; candidate_list (GET /api/candidates) lists them."
            )
        return found

    def list(self) -> list[CandidateArchitecture]:
        return [self.require(KIND.file_identity(p)) for p in sorted(self.directory.glob("*" + KIND.suffixes[0]))]

    @contextmanager
    def _locked(self, ref: str) -> Iterator[None]:
        # Lock the directory itself. Two processes may be updating different members of one parent chain.
        from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root  # noqa: PLC0415

        directory = self.path(ref).parent
        assert_engagement_write_root(directory.parent)
        directory.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)

    def save(self, candidate: CandidateArchitecture, based_on: str | None, *, applied: bool = False) -> str:
        """Write *candidate* over the version *based_on*; *applied* only from the apply that integrates it.

        Every write is announced to the loaded indexes once the file is in place, here rather than by each
        caller: what a candidate change moves — the counter keyword search is validated by — must not
        depend on a caller remembering to say so.
        """
        version = record_revision(to_mapping(candidate))
        if self._write(candidate, based_on, applied=applied):
            _announce(self.path(candidate.id))
        return version

    def _write(self, candidate: CandidateArchitecture, based_on: str | None, *, applied: bool) -> bool:
        """Whether *candidate* had to be written: False when it is stored exactly as given."""
        with self._locked(candidate.id):
            old = self.find(candidate.id)
            if old == candidate:
                return False
            current = record_revision(to_mapping(old)) if old else None
            if current != based_on:
                raise CandidateConflict(
                    f"The candidate changed: its current version is {current}. Read it before editing it."
                )
            if old and old.state in {"integrated", "superseded", "rejected"}:
                raise CandidateConflict("A terminal candidate is immutable. Create a new candidate.")
            if refusal := refused_transition(old.state if old else None, candidate.state, applied=applied):
                raise CandidateConflict(refusal)
            if refusal := refused_while_targeted(old, candidate, applied=applied):
                raise CandidateConflict(refusal)
            # A candidate in the model as a target state is re-based while offered: its rule is the one above.
            if old and old.state == "candidate" and not old.target_state and old.changes != candidate.changes:
                raise CandidateConflict("Return the candidate to draft before changing its operations.")
            stack = stack_of(candidate, self.find)
            application_order(candidate.changes, beneath=sets_beneath(stack))
            write_atomic(self.path(candidate.id), dump_candidate(candidate))
            return True

    def delete(self, ref: str, based_on: str | None = None) -> None:
        """Remove the candidate's file, unless it changed since *based_on*. Whether anything still depends
        on it is the caller's to ask. Announced to the loaded indexes, as a save is."""
        stored = self.stored_id(ref)
        if stored is None:
            raise NotStored(f"No candidate architecture {ref} is stored.")
        with self._locked(stored):
            current = self.find(stored)
            if based_on is not None and current is not None and record_revision(to_mapping(current)) != based_on:
                raise CandidateConflict("The candidate changed while it was being deleted. Read it again.")
            self.path(stored).unlink()
        _announce(self.path(stored))
