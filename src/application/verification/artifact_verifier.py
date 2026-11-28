"""ERP v2.0 model verification facade with modular helper backends."""

from __future__ import annotations

import copy
import functools
from dataclasses import replace
from pathlib import Path
from typing import Literal

from src.application.icons.icon_vocabulary import icon_applicability_names
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification._duplicate_identity_rules import duplicate_kind_files
from src.application.verification._verifier_adapters import _VerifierAdapters
from src.application.verification._verifier_contribution_runner import (
    build_candidate_repo,
    run_repository_contributions,
)
from src.application.verification._verifier_diagram import (
    DiagramRuleContext,
    verify_diagram,
    verify_matrix_diagram,
)
from src.application.verification._verifier_document import verify_document
from src.application.verification._verifier_entity import verify_entity
from src.application.verification._verifier_icon import verify_icon
from src.application.verification._verifier_incremental_pass import (
    IncrementalPassContext,
    run_incremental_pass,
)
from src.application.verification._verifier_inventory import FileInventory, expand_impacted_paths
from src.application.verification._verifier_outgoing import verify_outgoing
from src.application.verification._verifier_pass_planning import (
    count_verifiable_files,
    pending_full_pass_reason,
)
from src.application.verification._verifier_snapshot import RepositorySnapshot, acquire_snapshot
from src.application.verification.artifact_verifier_incremental import (
    load_runtime_config,
)
from src.application.verification.artifact_verifier_parsing import (
    parse_frontmatter,
    read_file,
)
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.verification.artifact_verifier_rules import (
    check_enum,
    check_section,
)
from src.application.verification.artifact_verifier_types import (
    VALID_STATUSES,
    Issue,
    Severity,
    VerificationResult,
    VerifierRuntimeConfig,
    entity_id_from_path,
)
from src.application.verification.evaluation import (
    UNCONDITIONAL,
    EvaluationContext,
    PassCancellation,
)
from src.application.verification.kind_verification import KindBindings, verify_by_binding
from src.application.verification.verifier_ports import (
    FileInventoryPort,
    IconLibrary,
    IncrementalStatePort,
    PumlSyntaxPort,
    StoredPictureInspector,
    VerifierScheduler,
)
from src.application.viewpoints.registry_snapshot import build_registry_snapshot as registry_snapshot
from src.domain.repository.artifact_location import ArtifactKindName, artifact_kind_at, model_file_kind


class ArtifactVerifier(_VerifierAdapters):
    def __init__(
        self,
        registry: ArtifactRegistry | None = None,
        *,
        check_puml_syntax: bool = True,
        catalogs: RuntimeCatalogs | None = None,
        committed_repo: object | None = None,
        puml_syntax: PumlSyntaxPort | None = None,
        scheduler: VerifierScheduler | None = None,
        file_inventory: FileInventoryPort | None = None,
        incremental_state: IncrementalStatePort | None = None,
        picture_inspector: StoredPictureInspector | None = None,
        icon_library: IconLibrary | None = None,
        kind_bindings: KindBindings | None = None,
    ) -> None:
        self.registry = registry
        # Empty unless given: a verifier built without them binds no kind, so every file it is asked to
        # verify by kind answers `unverified` rather than being verified as some other kind.
        self._kind_bindings: KindBindings = kind_bindings if kind_bindings is not None else {}
        self.check_puml_syntax = check_puml_syntax
        self._catalogs = catalogs
        self._committed_repo = committed_repo
        self._candidate_repo: object | None = build_candidate_repo(committed_repo, registry)
        self._puml_port = puml_syntax
        self._scheduler_port = scheduler
        self._inventory_port = file_inventory
        self._incremental_port = incremental_state
        self._picture_inspector = picture_inspector
        self._icon_library = icon_library

    def over(self, registry: ArtifactRegistry) -> ArtifactVerifier:
        """This verifier, checking against `registry`: the same catalogs, ports and bindings over another
        state of the repository — the one a write has staged and not yet published."""
        return ArtifactVerifier(
            registry, check_puml_syntax=self.check_puml_syntax, catalogs=self._catalogs,
            committed_repo=self._committed_repo, puml_syntax=self._puml_port, scheduler=self._scheduler_port,
            file_inventory=self._inventory_port, incremental_state=self._incremental_port,
            picture_inspector=self._picture_inspector, icon_library=self._icon_library,
            kind_bindings=self._kind_bindings,
        )

    @property
    def runtime_catalogs(self) -> RuntimeCatalogs:
        """The catalogs this verifier checks against, for a write path that must decide by the same ones."""
        return self._runtime_catalogs

    @functools.cached_property
    def _runtime_catalogs(self) -> RuntimeCatalogs:
        if self._catalogs is None:
            raise RuntimeError("ArtifactVerifier requires catalogs from process_runtime_catalogs()")
        return self._catalogs

    @functools.cached_property
    def _registry_snapshot(self):
        return registry_snapshot(self._runtime_catalogs, () if self.registry is None else self.registry.repo_roots)

    @functools.cached_property
    def _diagram_rules(self) -> DiagramRuleContext:
        return DiagramRuleContext(
            registry=self.registry,
            catalogs=self._runtime_catalogs,
            registry_snapshot=self._registry_snapshot,
            candidate_repo=self._candidate_repo,
            puml_syntax=self._puml_syntax,
            scope_for_path=self._scope_for_path,
            repo_root_for_path=self._repo_root_for_path,
            icon_library=self.icon_library,
        )

    def verify_entity_file(
        self, path: Path, *, schema_repo_root: Path | None = None, snapshot: RepositorySnapshot | None = None
    ) -> VerificationResult:
        return verify_entity(
            path,
            registry=self.registry,
            catalogs=self._runtime_catalogs,
            repo_root=schema_repo_root if schema_repo_root is not None else self._repo_root_for_path(path),
            snapshot=snapshot,
        )

    def verify_outgoing_file(
        self, path: Path, *, snapshot: "RepositorySnapshot | None" = None
    ) -> VerificationResult:
        return verify_outgoing(
            path, registry=self.registry, catalogs=self._runtime_catalogs,
            scope=self._scope_for_path(path), repo_root=self._repo_root_for_path(path),
            snapshot=snapshot,
        )

    def verify_connection_file(
        self, path: Path, *, snapshot: "RepositorySnapshot | None" = None
    ) -> VerificationResult:
        if model_file_kind(path) == "connection":
            return self.verify_outgoing_file(path, snapshot=snapshot)
        result = VerificationResult(path=path, file_type="connection")
        loc = str(path)
        content = read_file(path, result, loc, snapshot=snapshot)
        if content is None:
            return result
        fm = parse_frontmatter(content, result, loc)
        if fm is None:
            return result
        check_enum(fm, "status", VALID_STATUSES, result, loc)
        check_section(content, "§display", required=True, result=result, loc=loc)
        return result

    def verify_diagram_file(
        self, path: Path, *, snapshot: RepositorySnapshot | None = None
    ) -> VerificationResult:
        return verify_diagram(
            path, self._diagram_rules, run_syntax_check=self.check_puml_syntax, snapshot=snapshot
        )

    def verify_matrix_diagram_file(
        self, path: Path, *, snapshot: RepositorySnapshot | None = None
    ) -> VerificationResult:
        return verify_matrix_diagram(path, self._diagram_rules, snapshot=snapshot)

    def verify_all(self, repo_path: Path, *, include_diagrams: bool = True) -> list[VerificationResult]:
        return self.verify_all_reporting_pass_mode(repo_path, include_diagrams=include_diagrams)[1]

    def pending_full_pass_reason(self, repo_path: Path, *, include_diagrams: bool = True) -> str | None:
        return pending_full_pass_reason(
            incremental=self._incremental,
            has_registry=self.registry is not None,
            repo_path=repo_path,
            include_diagrams=include_diagrams,
        )

    def count_verifiable_files(self, repo_path: Path, *, include_diagrams: bool = True) -> int:
        return count_verifiable_files(
            inventory=self._inventory, repo_path=repo_path, include_diagrams=include_diagrams
        )

    def verify_all_reporting_pass_mode(
        self,
        repo_path: Path,
        *,
        include_diagrams: bool = True,
        snapshot: RepositorySnapshot | None = None,
        cancellation: PassCancellation | None = None,
    ) -> tuple[str, list[VerificationResult]]:
        """Verify everything, and say which pass produced the answer.

        `full` re-verifies every file and takes minutes on a cold cache;
        `incremental-cached` returns a stored answer in seconds. Returned rather than held
        on the instance: verifiers are cached per repository-root set and shared between
        concurrent requests, so an attribute would report another request's pass.
        """
        cfg = load_runtime_config()
        # Acquired once, here, and handed to every branch. The incremental path used to build the
        # inventory and then call the full path, which built it again — two sweeps of the filesystem,
        # with the *first* sweep's snapshots persisted against the *second* sweep's results.
        evaluation = EvaluationContext(
            snapshot=snapshot or self.acquire(repo_path, include_diagrams=include_diagrams),
            cancellation=cancellation,
        )
        if cfg.mode == "incremental":
            mode, results = self._verify_all_incremental(
                repo_path, include_diagrams=include_diagrams, cfg=cfg, evaluation=evaluation
            )
        else:
            mode = "full"
            results = self._verify_all_full(repo_path, include_diagrams=include_diagrams, evaluation=evaluation)
        by_path = {result.path: result for result in results if result.path != repo_path}
        for path, issue in duplicate_kind_files(repo_path, by_path):
            by_path[path].issues.append(issue)
        return mode, results

    def acquire(self, repo_path: Path, *, include_diagrams: bool = True) -> RepositorySnapshot:
        """Read the repository once, for a pass to evaluate against.

        The caller decides what exclusivity this runs under — a read path takes ``gate.reading()``
        around it, a write path already holds WRITE. Acquisition never takes the gate itself: whole
        repository verification runs *inside* gated writes, and the gate is not reentrant.
        """
        return acquire_snapshot(
            self._inventory.build(repo_path, include_diagrams=include_diagrams),
            extra_paths=self._inventory.list_standalone_artifacts(repo_path),
        )

    def verify_paths(
        self,
        repo_path: Path,
        *,
        changed_paths: list[Path],
        verification_scope: Literal["changed", "impacted", "full"] = "impacted",
        include_diagrams: bool = True,
    ) -> list[VerificationResult]:
        """Verify a named subset, reading it from disk rather than from an acquired image.

        Deliberate: its callers verify a staged copy-on-write tree no gate governs, or a handful of
        files just written. The image exists so that a *whole-repository* pass holds exclusivity for
        acquisition rather than for minutes of evaluation; a subset of a few files has no such cost.
        """
        if verification_scope == "full":
            return self._verify_all_full(repo_path, include_diagrams=include_diagrams)

        inv = self._inventory.build(repo_path, include_diagrams=include_diagrams)
        relpaths = {inv.path_to_rel[path.resolve()] for path in changed_paths if path.resolve() in inv.path_to_rel}

        selected = relpaths if verification_scope == "changed" else expand_impacted_paths(inv, relpaths)
        results = self._verify_inventory_subset(inv, selected)

        standalone = self._inventory.filter_standalone_artifacts(repo_path, list(changed_paths))
        results.extend(self._verify_each_by_kind(repo_path, standalone))
        return results

    def _verify_repository(self, repo_path: Path) -> VerificationResult | None:
        """The rules that are about the repository rather than about any one file in it."""
        return run_repository_contributions(
            candidate=self._candidate_repo, runtime_catalogs=self._catalogs, repo_path=repo_path
        )

    def _verify_all_full(
        self, repo_path: Path, *, include_diagrams: bool, evaluation: EvaluationContext = UNCONDITIONAL
    ) -> list[VerificationResult]:
        if evaluation.snapshot is None:
            evaluation = replace(evaluation, snapshot=self.acquire(repo_path, include_diagrams=include_diagrams))
        inv = evaluation.acquired().inventory
        results = self._verify_inventory_subset(inv, set(inv.ordered_paths), evaluation=evaluation)
        results.extend(self._verify_standalone_artifacts(repo_path, evaluation=evaluation))
        repo_result = self._verify_repository(repo_path)
        if repo_result is not None:
            results.append(repo_result)
        return results

    def _verify_all_incremental(
        self,
        repo_path: Path,
        *,
        include_diagrams: bool,
        cfg: VerifierRuntimeConfig,
        evaluation: EvaluationContext,
    ) -> tuple[str, list[VerificationResult]]:
        return run_incremental_pass(
            IncrementalPassContext(
                incremental=self._incremental,
                has_registry=self.registry is not None,
                verify_full=self._verify_all_full,
                verify_subset=self._verify_inventory_subset,
                verify_standalone_artifacts=self._verify_standalone_artifacts,
                verify_repository=self._verify_repository,
            ),
            repo_path,
            include_diagrams=include_diagrams,
            cfg=cfg,
            evaluation=evaluation,
        )

    def _verify_standalone_artifacts(
        self, repo_path: Path, *, evaluation: EvaluationContext = UNCONDITIONAL
    ) -> list[VerificationResult]:
        paths = (list(evaluation.snapshot.extra_paths) if evaluation.snapshot is not None
                 else self._inventory.list_standalone_artifacts(repo_path))
        results = self._verify_each_by_kind(repo_path, paths, evaluation=evaluation)
        if evaluation.snapshot is not None:
            for path in evaluation.snapshot.inventory.unrecognised_paths:
                issue = Issue(Severity.WARNING, "W015", "Unrecognised repository content", str(path))
                results.append(VerificationResult(path, "unrecognised", [issue], outcome="unverified"))
        return results

    def _verify_each_by_kind(
        self, repo_path: Path, paths: list[Path], *, evaluation: EvaluationContext = UNCONDITIONAL
    ) -> list[VerificationResult]:
        """Each file sent to the verifier bound to the kind the layout gives it under *repo_path*."""
        root = repo_path.resolve()
        kinds = {path: artifact_kind_at(path.resolve().relative_to(root)) for path in paths}

        def verify_held(path: Path, *, snapshot: "RepositorySnapshot | None" = None) -> VerificationResult:
            if (kind := kinds[path]) is None:
                raise ValueError(f"{path} was listed for verification and holds no artifact where it sits")
            return self.verify_as(kind, path, snapshot=snapshot)

        return self._scheduler.run(evaluation.per_file(verify_held), paths)

    def verify_as(
        self, kind: ArtifactKindName, path: Path, *, snapshot: "RepositorySnapshot | None" = None
    ) -> VerificationResult:
        """Verify *path* as a file of *kind*, with the verifier bound to that kind; `unverified` if none is."""
        return verify_by_binding(self._kind_bindings, self, kind, path, snapshot)

    def verify_icon_file(self, path: Path, *, snapshot: "RepositorySnapshot | None" = None) -> VerificationResult:
        names = icon_applicability_names(self._catalogs) if self._catalogs is not None else None
        return verify_icon(path, inspector=self._picture_inspector, known_names=names, snapshot=snapshot)

    def _verify_inventory_subset(
        self, inv: FileInventory, relpaths: set[str], *, evaluation: EvaluationContext = UNCONDITIONAL
    ) -> list[VerificationResult]:
        if self.registry is not None:
            _ = self.registry.entity_ids()
            _ = self.registry.connection_ids()
        paths = [inv.rel_to_path[r] for r in inv.ordered_paths if r in relpaths]
        # Defer syntax to one PlantUML batch. A verifier is shared by concurrent requests.
        host = copy.copy(self)
        host.check_puml_syntax = False

        def verify(path: Path, *, snapshot: RepositorySnapshot | None = None) -> VerificationResult:
            return host.verify_as(inv.file_type_by_relpath[inv.path_to_rel[path]], path, snapshot=snapshot)

        results = self._scheduler.run(evaluation.per_file(verify), paths)
        if self.check_puml_syntax:
            diagrams = {inv.rel_to_path[r] for r in inv.diagram_puml_relpaths}
            checked = [r for r in results if r.path in diagrams and r.outcome == "verified" and not r.errors]
            if checked:
                issues = self._puml_syntax.check_batch([r.path for r in checked])
                for result in checked:
                    result.issues.extend(issues.get(result.path, []))
        return results

    def verify_document_file(
        self, path: Path, *, snapshot: "RepositorySnapshot | None" = None
    ) -> VerificationResult:
        return verify_document(
            path, registry=self.registry, catalogs=self._runtime_catalogs, snapshot=snapshot
        )

    def _scope_for_path(self, path: Path) -> Literal["enterprise", "engagement", "unknown"]:
        if self.registry is not None:
            return self.registry.scope_for_path(path)
        from src.domain.repository.repo_scope import infer_repo_scope  # noqa: PLC0415

        return infer_repo_scope(path.resolve())


__all__ = [
    "ArtifactRegistry",
    "ArtifactVerifier",
    "Issue",
    "Severity",
    "VerificationResult",
    "entity_id_from_path",
]
