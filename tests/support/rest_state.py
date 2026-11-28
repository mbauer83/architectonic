"""Reset the REST layer's process state between tests.

What a backend serves is process state: `arch_backend.main()` and every router test set it through
`init_state`. Part of it is whether the engagement is served in admin mode or read-only: a test that
initialises with `admin_mode=True` would leave the *whole process* in admin mode, so a later test
asserting that an enterprise write is refused would get a 200 and pass for the wrong reason.

All of that state is held by `routers/_served.py`, and resetting it is serving nothing.
`tests/architecture/test_rest_state_reset_covers_every_global.py` holds that there is no other: a
module global added to `state.py`, or a second one to `_served.py`, fails there rather than leaking
into whichever test runs next on the same worker.
"""

from __future__ import annotations

from src.infrastructure.rest.routers import _served


def reset_state_for_test() -> None:
    """Return the REST layer to serving nothing."""
    _served.serve_none()
