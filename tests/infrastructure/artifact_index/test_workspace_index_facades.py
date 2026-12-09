"""Tests for WS3 — one canonical WorkspaceIndex + scoped facades."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.repository_confinement import is_enterprise_owned
from src.infrastructure.artifact_index import combined_artifact_index, shared_artifact_index
from src.infrastructure.artifact_index.bootstrap import (
    get_shared_index,
    normalize_mounts,
    service_key,
)
from src.infrastructure.artifact_index.service import ArtifactIndex

# ── Identity: order-independent key ──────────────────────────────────────────


class TestWorkspaceIndexIdentity:
    def test_service_key_order_independent(self, tmp_path: Path) -> None:
        eng = tmp_path / "eng"
        ent = tmp_path / "ent"
        eng.mkdir()
        ent.mkdir()
        m1 = normalize_mounts([eng, ent])
        m2 = normalize_mounts([ent, eng])
        assert service_key(m1) == service_key(m2)

    def test_normalize_mounts_sorts_by_resolved_path(self, tmp_path: Path) -> None:
        zzz = tmp_path / "zzz"
        aaa = tmp_path / "aaa"
        zzz.mkdir()
        aaa.mkdir()
        mounts = normalize_mounts([zzz, aaa])
        assert mounts[0].root.name == "aaa"
        assert mounts[1].root.name == "zzz"

    def test_combined_scope_uses_shared_view_not_physical_index(self, tmp_path: Path) -> None:
        eng = tmp_path / "engagements" / "live_eng" / "architecture-repository"
        ent = tmp_path / "enterprise-repository"
        eng.mkdir(parents=True)
        ent.mkdir()
        idx1 = shared_artifact_index([eng, ent])
        idx2 = combined_artifact_index(eng, ent)
        assert idx1 is idx2

    def test_get_shared_index_rejects_multi_root_physical_index(self, tmp_path: Path) -> None:
        a = tmp_path / "repo_a"
        b = tmp_path / "repo_b"
        a.mkdir()
        b.mkdir()
        try:
            get_shared_index(ArtifactIndex, [a, b])
        except ValueError:
            pass
        else:
            raise AssertionError("multi-root physical ArtifactIndex construction should be rejected")

    def test_single_root_identity(self, tmp_path: Path) -> None:
        r = tmp_path / "single"
        r.mkdir()
        idx1 = get_shared_index(ArtifactIndex, [r])
        idx2 = get_shared_index(ArtifactIndex, r)
        assert idx1 is idx2


# ── Scope facades ─────────────────────────────────────────────────────────────


class TestScopedFacades:
    def test_engagement_scope_for_engagement_path(self, tmp_path: Path) -> None:
        eng = tmp_path / "engagements" / "fe_proj"
        ent = tmp_path / "enterprise-repository"
        eng.mkdir(parents=True)
        ent.mkdir()
        idx = shared_artifact_index([eng, ent])
        assert idx.scope_for_path(eng / "model" / "req.md") == "engagement"

    def test_enterprise_scope_for_enterprise_path(self, tmp_path: Path) -> None:
        eng = tmp_path / "engagements" / "myproj"
        ent = tmp_path / "enterprise-repository"
        eng.mkdir(parents=True)
        ent.mkdir()
        idx = shared_artifact_index([eng, ent])
        assert idx.scope_for_path(ent / "model" / "req.md") == "enterprise"

    def test_unknown_scope_for_unrelated_path(self, tmp_path: Path) -> None:
        eng = tmp_path / "us_eng"
        eng.mkdir()
        idx = get_shared_index(ArtifactIndex, [eng])
        assert idx.scope_for_path(tmp_path / "other" / "file.md") == "unknown"

    def test_read_write_resolution_consistent_across_orderings(self, tmp_path: Path) -> None:
        eng = tmp_path / "rw_eng"
        ent = tmp_path / "rw_ent"
        eng.mkdir()
        ent.mkdir()
        idx_fwd = shared_artifact_index([eng, ent])
        idx_rev = shared_artifact_index([ent, eng])
        assert idx_fwd is idx_rev
        assert idx_fwd.find_file_by_id("NOTEXIST@0.X.slug") is None


# ── Staging isolation ─────────────────────────────────────────────────────────


class TestStagingIsolation:
    def test_staged_root_gets_isolated_index(self, tmp_path: Path) -> None:
        live = tmp_path / "si_live"
        staged = tmp_path / "si_staged"
        live.mkdir()
        staged.mkdir()
        live_idx = get_shared_index(ArtifactIndex, [live])
        staged_idx = get_shared_index(ArtifactIndex, [staged])
        assert live_idx is not staged_idx

    def test_staging_does_not_affect_live_index_repo_mounts(self, tmp_path: Path) -> None:
        live = tmp_path / "sm_live"
        staged = tmp_path / "sm_staged"
        live.mkdir()
        staged.mkdir()
        live_idx = get_shared_index(ArtifactIndex, [live])
        staged_idx = get_shared_index(ArtifactIndex, [staged])
        live_roots = {m.root for m in live_idx.repo_mounts}
        staged_roots = {m.root for m in staged_idx.repo_mounts}
        assert live_roots.isdisjoint(staged_roots)


@pytest.mark.parametrize("enterprise_name", ["enterprise-repository", "z-shared-model"])
def test_workspace_index_agrees_with_configured_ownership(tmp_path: Path, enterprise_name: str) -> None:
    ent = tmp_path / enterprise_name
    eng = tmp_path / "engagements" / "ENG-TEST" / "architecture-repository"
    ent.mkdir()
    eng.mkdir(parents=True)
    (tmp_path / "arch-workspace.yaml").write_text(
        f"enterprise:\n  local: {enterprise_name}\nengagement:\n  local: {eng.relative_to(tmp_path).as_posix()}\n",
        encoding="utf-8",
    )
    for index in (get_shared_index(ArtifactIndex, ent), shared_artifact_index([ent, eng])):
        try:
            path = ent / "model" / "req.md"
            assert is_enterprise_owned(path, ent)
            assert index.scope_for_path(path) == "enterprise"
        finally:
            index.close()


def test_explicit_combined_mounts_use_their_declared_roles(tmp_path: Path) -> None:
    eng = tmp_path / "enterprise-repository"
    ent = tmp_path / "z-shared-model"
    standalone = get_shared_index(ArtifactIndex, ent)
    try:
        combined = combined_artifact_index(eng, ent)
        try:
            assert combined.scope_for_path(ent) == "enterprise"
            assert combined.scope_for_path(eng) == "engagement"
        finally:
            combined.close()
    finally:
        standalone.close()
