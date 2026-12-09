"""Workspace-aware repository and scope resolution helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal

from src.domain.ontology_representation.artifact_types import RepoMount, infer_engagement_label
from src.domain.repository.repo_scope import MountScope
from src.domain.repository.repo_scope import infer_repo_scope as scope_from_resolved_path
from src.domain.yaml_documents import parse_yaml

CONFIG_FILENAME = "arch-workspace.yaml"
STATE_DIR = ".arch"
STATE_FILENAME = "init-state.yaml"
RepoScope = Literal["engagement", "enterprise", "unknown"]

_served_roots: ContextVar[tuple[Path | None, Path | None] | None] = ContextVar("served_roots", default=None)


@contextmanager
def using_served_roots(*, engagement_root: Path | None, enterprise_root: Path | None) -> Iterator[None]:
    """Carry the operation's resolved backend roots through its write guards and publication."""
    token = _served_roots.set((engagement_root, enterprise_root))
    try:
        yield
    finally:
        _served_roots.reset(token)


def _validate_repo_spec(spec: object, *, label: str) -> dict:
    if not isinstance(spec, dict):
        raise SystemExit(f"ERROR: {label} must be a YAML mapping")
    has_local = "local" in spec
    has_git = "git" in spec
    if has_local == has_git:
        raise SystemExit(f"ERROR: {label} must specify exactly one of 'local' or 'git'")
    if has_git and not isinstance(spec.get("git"), dict):
        raise SystemExit(f"ERROR: {label}.git must be a YAML mapping")
    if has_local and not _is_named_path(spec.get("local")):
        # `local` reaches `Path()` in `configured_repo_path`, which answers a non-string with a raw
        # TypeError traceback where every other mistake in this file gets a named `ERROR:` line. The
        # blank string is refused for the opposite reason: `Path("")` is `.`, so it resolves to the
        # workspace root and the whole workspace is silently treated as the repository.
        raise SystemExit(f"ERROR: {label}.local must be a non-empty string")
    return spec


def _is_named_path(value: object) -> bool:
    """Whether `value` names a path — the precondition `configured_repo_path` relies on."""
    return isinstance(value, str) and bool(value.strip())


def configured_engagements(config: dict) -> dict[str, dict]:
    engagements = config.get("engagements")
    if not isinstance(engagements, dict):
        return {}
    available = engagements.get("available")
    if not isinstance(available, dict):
        raise SystemExit("ERROR: arch-workspace.yaml key 'engagements.available' must be a YAML mapping")

    out: dict[str, dict] = {}
    for name, spec in available.items():
        if not isinstance(name, str) or not name.strip():
            raise SystemExit("ERROR: engagement names in 'engagements.available' must be non-empty strings")
        out[name] = _validate_repo_spec(spec, label=f"engagements.available.{name}")
    return out


def active_engagement_name(config: dict) -> str | None:
    engagements = config.get("engagements")
    if not isinstance(engagements, dict):
        return None
    active = engagements.get("active")
    if not isinstance(active, str) or not active.strip():
        raise SystemExit("ERROR: arch-workspace.yaml key 'engagements.active' must be a non-empty string")
    return active


def find_workspace_config(start: Path) -> Path | None:
    current = start.resolve()
    while True:
        candidate = current / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
        parent = current.parent
        if parent == current:
            return None
        current = parent


def parse_workspace_config(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = parse_yaml(fh)
    if not isinstance(data, dict):
        raise SystemExit(f"ERROR: {path} must be a YAML mapping")

    normalized = dict(data)
    enterprise = data.get("enterprise")
    if enterprise is None:
        raise SystemExit(f"ERROR: {path} is missing required key 'enterprise'")
    normalized["enterprise"] = _validate_repo_spec(enterprise, label="enterprise")

    engagement_spec = data.get("engagement")
    if engagement_spec is not None:
        normalized["engagement"] = _validate_repo_spec(engagement_spec, label="engagement")

    available = configured_engagements(data)
    active = active_engagement_name(data)
    if active is not None:
        if active not in available:
            raise SystemExit(
                f"ERROR: arch-workspace.yaml key 'engagements.active' references unknown engagement '{active}'"
            )
        selected = available[active]
        if engagement_spec is not None and normalized["engagement"] != selected:
            raise SystemExit(
                "ERROR: top-level 'engagement' conflicts with the active entry in 'engagements.available'"
            )
        normalized["engagement"] = selected

    if "engagement" not in normalized:
        raise SystemExit(f"ERROR: {path} is missing required key 'engagement' or 'engagements'")
    return normalized


def load_workspace_config(start: Path | None = None) -> tuple[Path, dict] | None:
    config_path = find_workspace_config((start or Path.cwd()).resolve())
    if config_path is None:
        return None
    return config_path.parent.resolve(), parse_workspace_config(config_path)


def load_workspace_state(start: Path | None = None) -> dict | None:
    """The arch-init state of the workspace that contains `start`, if that workspace has one.

    The search ends at the nearest workspace, whichever of its two files marks it: a directory that
    declares `arch-workspace.yaml` without an init state is a workspace of its own, and its answer is
    "no state", never an enclosing workspace's. A git worktree nested in a checkout
    (`.claude/worktrees/<name>`) is exactly that: it carries the tracked declaration but not the
    gitignored `.arch/`, and walking past it adopted the enclosing checkout's roots and state
    directory — so its backend served the other checkout's repository, and a start found that
    checkout's backend on the shared port and took it for its own.
    """
    current = (start or Path.cwd()).resolve()
    while True:
        candidate = current / STATE_DIR / STATE_FILENAME
        if candidate.is_file():
            with open(candidate, encoding="utf-8") as fh:
                return parse_yaml(fh)
        if (current / CONFIG_FILENAME).is_file():
            return None
        parent = current.parent
        if parent == current:
            return None
        current = parent


def configured_repo_path(spec: dict, workspace_root: Path) -> Path:
    """The repository root a validated repo spec names.

    Expects a spec that has been through `_validate_repo_spec`, which every path into this module
    goes through — so `local` is known to name a path and is not re-checked here. Restating that
    check would put one rule in two places, where the copies drift and the weaker one fails open.
    """
    if "local" in spec:
        local = Path(spec["local"])
        return (local if local.is_absolute() else workspace_root / local).resolve()
    if "git" in spec:
        git = spec["git"]
        clone_path = git.get("path")
        if not clone_path:
            raise SystemExit("ERROR: git repo config is missing required key 'path'")
        dest = Path(clone_path)
        return (dest if dest.is_absolute() else workspace_root / dest).resolve()
    raise SystemExit("ERROR: repo config must specify either 'local' or 'git'")


def resolve_workspace_repo_roots(start: Path | None = None) -> tuple[Path, Path] | None:
    state = load_workspace_state(start)
    if state and "engagement_root" in state and "enterprise_root" in state:
        return (
            Path(str(state["engagement_root"])).resolve(),
            Path(str(state["enterprise_root"])).resolve(),
        )

    loaded = load_workspace_config(start)
    if loaded is None:
        return None
    workspace_root, cfg = loaded
    return (
        configured_repo_path(cfg["engagement"], workspace_root),
        configured_repo_path(cfg["enterprise"], workspace_root),
    )


def infer_repo_scope(path: Path, *, start: Path | None = None) -> MountScope:
    """Resolve the tier from served roots, workspace configuration, or the standalone convention."""
    resolved = path.resolve()
    served = _served_roots.get()
    if served is not None and (scope := _mounted_scope(resolved, *served)) is not None:
        return scope
    roots = resolve_workspace_repo_roots(start or resolved)
    if roots is not None:
        return _mounted_scope(resolved, *roots) or "engagement"
    return scope_from_resolved_path(resolved)


def _mounted_scope(path: Path, engagement: Path | None, enterprise: Path | None) -> MountScope | None:
    tiers: tuple[tuple[Path | None, MountScope], ...] = ((enterprise, "enterprise"), (engagement, "engagement"))
    for root, scope in tiers:
        if root is None:
            continue
        try:
            path.relative_to(root)
        except ValueError:
            continue
        return scope
    return None


def resolve_mount(root: Path, *, scope: MountScope | None = None) -> RepoMount:
    """Resolve the tier from an explicit role or the repository's enclosing workspace."""
    resolved = root.expanduser().resolve()
    scope = scope if scope is not None else infer_repo_scope(resolved)
    return RepoMount(resolved, scope, infer_engagement_label(resolved, scope=scope))
