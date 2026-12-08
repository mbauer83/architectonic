"""The data directories a backend owns from startup through shutdown."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from src.config.storage_settings import storage_assurance_store_backend
from src.infrastructure.backend.backend_start_lock import BackendDataInUse, backend_data_lock
from src.infrastructure.backend.backend_state import backend_state_dir
from src.infrastructure.deployment.layout import resolve_manifest


@contextmanager
def hold_serving_data() -> Iterator[None]:
    """Reserve every local data directory before opening any backend resources."""
    directories = dict.fromkeys((backend_state_dir().resolve(), _assurance_data_dir()))
    with ExitStack() as locks:
        for directory in directories:
            if directory is None:
                continue
            try:
                locks.enter_context(backend_data_lock(directory))
            except BackendDataInUse as exc:
                raise SystemExit(str(exc)) from None
            except OSError as exc:
                raise SystemExit(f"Cannot lock backend data directory {directory}: {exc}") from None
        yield


def _assurance_data_dir() -> Path | None:
    manifest = resolve_manifest()
    if not manifest.assurance_enabled:
        return None
    store = manifest.assurance_db_path
    backend = storage_assurance_store_backend()
    if backend == "private-git" and store.source != "compat_default":
        return store.path
    if backend in {"sqlcipher", "private-git"}:
        # The compatibility path is named store.db. Reserve its volume without creating that
        # path as a directory, since it can belong to a SQLCipher installation.
        return store.path.parent
    return None
