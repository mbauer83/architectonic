"""Filesystem adapters implementing the `RepoUpgradeView`/`RepoUpgradeWriter` ports."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from src.application.repository_upgrade.ports import RetypedDiagrams
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.app_bootstrap import shipped_runtime_catalogs
from src.infrastructure.atomic_file import prune_empty_parents, write_atomic
from src.infrastructure.repository_upgrade.config_store import (
    read_applied_steps,
    read_format_contract_version,
    stamp_repo,
)


@lru_cache(maxsize=1)
def _known_entity_type_names() -> frozenset[str]:

    return shipped_runtime_catalogs().ontology.all_entity_type_names()


@dataclass(frozen=True)
class FilesystemRepoUpgradeView:
    root: Path

    def read_text(self, relative_path: str) -> str | None:
        path = self.root / relative_path
        if not path.is_file():
            return None
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def list_files(self, relative_glob: str) -> list[str]:
        return sorted(
            str(p.relative_to(self.root).as_posix())
            for p in self.root.glob(relative_glob)
            if p.is_file()
        )

    @property
    def applied_step_ids(self) -> frozenset[str]:
        return read_applied_steps(self.root)

    @property
    def recorded_format_contract_version(self) -> str | None:
        return read_format_contract_version(self.root)

    @property
    def known_entity_type_names(self) -> frozenset[str]:
        return _known_entity_type_names()

    @property
    def catalogs(self) -> RuntimeCatalogs:
        return shipped_runtime_catalogs()

    @property
    def registry(self) -> ArtifactRegistry:
        """The repository's model as it stands now: refreshed on each ask, because an earlier step of the
        same run may have rewritten what it indexes."""
        from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415

        registry = ArtifactRegistry(shared_artifact_index([self.root]))
        registry.refresh()
        return registry


@dataclass(frozen=True)
class FilesystemRepoUpgradeWriter:
    root: Path

    def write_text(self, relative_path: str, content: str) -> None:
        write_atomic(self.root / relative_path, content)

    def move_file(self, relative_from: str, relative_to: str) -> None:
        source = self.root / relative_from
        destination = self.root / relative_to
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.replace(destination)
        prune_empty_parents(source.parent, stop_at=self.root)

    def retype_connection(self, source: str, target: str, from_type: str, to_type: str) -> RetypedDiagrams:
        from src.domain.repository.repo_scope import infer_repo_scope  # noqa: PLC0415
        from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415
        from src.infrastructure.artifact_index.bootstrap import notify_paths_changed  # noqa: PLC0415
        from src.infrastructure.verification.verifier_factory import build_artifact_verifier  # noqa: PLC0415
        from src.infrastructure.write.artifact_write.boundary import (  # noqa: PLC0415
            assert_engagement_write_root,
            assert_enterprise_write_root,
        )
        from src.infrastructure.write.artifact_write.connection_retype import retype_connection  # noqa: PLC0415

        registry = ArtifactRegistry(shared_artifact_index([self.root]))
        registry.refresh()

        def clear_repo_caches(path: Path) -> None:
            notify_paths_changed([path])

        enterprise = infer_repo_scope(self.root.resolve()) == "enterprise"
        retyped = retype_connection(
            repo_root=self.root, registry=registry,
            verifier=build_artifact_verifier(registry, catalogs=shipped_runtime_catalogs()),
            clear_repo_caches=clear_repo_caches,
            assert_write_root=assert_enterprise_write_root if enterprise else assert_engagement_write_root,
            source_entity=source, target_entity=target, from_type=from_type, to_type=to_type,
        )
        return RetypedDiagrams(recording=retyped.diagrams, kept_as_drawn=retyped.drawn_by_hand)

    def rebuild_index(self) -> None:
        from src.infrastructure.artifact_index.service import ArtifactIndex  # noqa: PLC0415

        ArtifactIndex(self.root).refresh()

    def stamp_applied_steps(self, step_ids: frozenset[str], *, format_contract_version: str) -> None:
        stamp_repo(self.root, format_contract_version=format_contract_version, applied_step_ids=step_ids)
