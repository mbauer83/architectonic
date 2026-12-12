"""Shared test fixtures and session-scoped cleanup for tools tests."""

from collections.abc import Iterator

import pytest


@pytest.fixture(scope="module", autouse=True)
def _no_plantuml_call_per_write() -> Iterator[None]:
    """Writes in this directory's tests do not have PlantUML draw the diagram to check it.

    These tests are about file content and registry consistency, and there are thousands of writes in
    them. Drawing is also what the rendered picture's rules (W37x–W39x) read, so they are off with it: a
    test here that is about the check or the picture asks for both with `plantuml_syntax_check`.

    Held for a module of this directory and taken back after it. It was set in `os.environ` when this file
    was imported and never taken back, so it reached every test the same xdist worker ran afterwards,
    whichever directory it was in — and a test about the picture outside this directory passed or failed
    by which worker it shared. `tests/architecture/test_the_syntax_check_is_skipped_only_where_asked.py`
    holds that no test file sets it for the process again.
    """
    with pytest.MonkeyPatch.context() as held:
        held.setenv("ARCH_SKIP_PUML_SYNTAX", "1")
        yield


@pytest.fixture(autouse=True)
def clear_mcp_context_caches():
    """Clear all MCP context caches between tests to prevent cross-test pollution.

    The registry and repo LRU caches are keyed on repo root paths.  Tests that
    provide an isolated tmp_path repo can otherwise share cache entries with
    tests that previously loaded the real workspace repos from init-state.
    The init-state module-level flag must also be reset so the real workspace
    enterprise repo isn't silently loaded into subsequent isolated-repo tests.
    """
    import src.infrastructure.mcp.artifact_mcp.context as ctx
    from src.infrastructure.mcp.artifact_mcp.write_queue import shutdown as shutdown_write_queue

    shutdown_write_queue(wait=True)
    ctx.whole_repo_cached.cache_clear()
    ctx.registry_cached.cache_clear()
    ctx._init_state = None
    ctx._init_state_loaded = False
    yield
    shutdown_write_queue(wait=True)
    ctx.whole_repo_cached.cache_clear()
    ctx.registry_cached.cache_clear()
    ctx._init_state = None
    ctx._init_state_loaded = False
