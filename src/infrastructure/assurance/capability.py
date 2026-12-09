"""Confidential-store capability sentinel (adapter-agnostic after SC-1).

Adding this sentinel to `registered_names` before the assurance ontology module
is evaluated allows `is_module_enabled` to satisfy
`requires: ["confidential_store"]` — a pure name-based capability signal.

The sentinel's `enabled` property probes whether the configured backend is
available (key/credentials present + store file/endpoint reachable). If either
condition fails, the capability is unavailable and the assurance module will not
be registered (fail-closed).
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

_SERVICE_NAME = "arch-assurance"


def _store_available(store_path: Path) -> bool:
    """Return whether the configured backend appears ready to unlock."""
    try:
        from src.config.storage_settings import storage_assurance_store_backend  # noqa: PLC0415

        backend = storage_assurance_store_backend()
    except (ValueError, Exception):  # noqa: BLE001
        return False

    if backend == "sqlcipher":
        return _sqlcipher_available(store_path)
    if backend == "pocketbase":
        return _pocketbase_available()
    if backend == "private-git":
        return _private_git_available(store_path)
    return False


def _sqlcipher_available(db_path: Path) -> bool:
    """The database the manifest names — not a filename re-derived from a workspace root.

    It was `workspace_root / ".arch-assurance" / "store.db"`, which is the default *and* the reason a
    deployment that moved its store had its capability probed at the old address. The credential account
    is scoped to this path too, so getting it wrong asks the wrong question twice.
    """
    try:
        # Use the credential-store abstraction (not raw keyring) so the same backend the
        # store was initialised with is consulted — e.g. the headless Fernet vault on CI,
        # where a raw keyring/SecretService probe would fail on a missing session D-Bus.
        from src.infrastructure.assurance import _credential_accounts as accounts  # noqa: PLC0415

        if not accounts.present(accounts.DB_KEY, db_path):
            return False
    except Exception:  # noqa: BLE001
        return False
    return db_path.exists()


def _pocketbase_available() -> bool:
    import os  # noqa: PLC0415

    return bool(os.getenv("ARCH_POCKETBASE_URL"))


def _private_git_available(repo_path: Path) -> bool:
    try:
        from src.infrastructure.assurance import _credential_accounts as accounts  # noqa: PLC0415

        return repo_path.is_dir() and accounts.present(accounts.GIT_KEY, repo_path)
    except Exception:  # noqa: BLE001
        return False


class _ConfidentialStoreCapability:
    """Synthetic 'module' that satisfies the confidential_store capability dep.

    Not an OntologyModule — never registered as one. Only its `.name` and
    `.enabled` are consumed by `is_module_enabled` during bootstrap.
    """

    name = "confidential_store"
    requires: list[str] = []

    def __init__(self, db_path: Path, workspace_root: Path) -> None:
        self._db_path = db_path
        self._workspace_root = workspace_root
        self._available: bool | None = None

    @property
    def db_path(self) -> Path:
        """The store this sentinel is about. Readable so a caller can log or assert what was resolved."""
        return self._db_path

    @property
    def workspace_root(self) -> Path:
        return self._workspace_root

    @property
    def enabled(self) -> bool:
        if self._available is None:
            self._available = _store_available(self._db_path)
            if not self._available:
                logger.info(
                    "confidential_store: unavailable for configured backend at %s. "
                    "Run `arch-assurance init` to enable.",
                    self._db_path,
                )
        return self._available


@lru_cache(maxsize=None)
def make_capability(db_path: Path, workspace_root: Path) -> _ConfidentialStoreCapability:
    """Construct the capability sentinel for a resolved store path and its bundle's workspace.

    Cached per `db_path` for the process's lifetime: the underlying probe
    (`_store_available`) can shell out to a real credential backend (e.g. the WSL2 DPAPI
    bridge spawns `powershell.exe`), which is both expensive and, under many concurrent
    callers (parallel test workers each building a fresh `ModuleRegistry`), prone to
    transient failures — without this cache, two probes in the very same process could
    legitimately disagree, which is what made `build_module_registry()`'s confidential_store
    detection appear flaky under `pytest -n auto`. `get_module_registry()` already caches
    the whole registry the same way for the long-running backend process; this brings ad
    hoc `build_module_registry()` callers (tests, one-off CLI probes) in line with that.
    """
    return _ConfidentialStoreCapability(db_path, workspace_root)


def capability_for_deployment() -> _ConfidentialStoreCapability:
    """The sentinel for the store selected by the deployment manifest."""
    from src.infrastructure.deployment.layout import resolve_manifest  # noqa: PLC0415
    from src.infrastructure.mcp.assurance_mcp.context import assurance_workspace_root  # noqa: PLC0415

    return make_capability(resolve_manifest().assurance_db_path.path, assurance_workspace_root())
