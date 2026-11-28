"""An application that nothing uses any more is released.

A process serves one application, so nothing in the product ever notices one that cannot be collected.
A test run builds one per test, and each holds some fifteen megabytes of routes and validators: one
endpoint that closed over its application kept every application ever built reachable from the
framework's memo of endpoint functions, and a full run grew its workers past two gigabytes each until
the machine stalled.

Held by reference, not by size: each application built here is watched through a weak reference, and
after it is dropped and collected none may remain. A size would pass on a small leak and fail on a busy
machine.
"""

from __future__ import annotations

import gc
import weakref
from pathlib import Path

from fastapi import FastAPI

from tests.support.access_fixtures import serving_accounts
from tests.support.identity_fixtures import account

_BUILT = 4


def _used_and_dropped(directory: Path) -> weakref.ReferenceType[FastAPI]:
    """Build an application, use every part of it a request reaches, and keep only a weak reference."""
    served = serving_accounts(directory)
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    assert browser.get("/api/access/me").status_code == 200
    assert browser.get("/admin/api/access/accounts").status_code == 200
    for documentation in ("/docs/architecture", "/openapi/assurance.json"):
        assert browser.get(documentation).status_code == 200, documentation
    browser.close()
    return weakref.ref(served.app)


def test_no_application_outlives_its_last_user(tmp_path: Path) -> None:
    watched = [_used_and_dropped(tmp_path / f"deployment-{number}") for number in range(_BUILT)]

    gc.collect()

    alive = [reference for reference in watched if reference() is not None]
    assert alive == [], (
        f"{len(alive)} of {_BUILT} applications are still reachable after their last user dropped them; "
        f"held by: {_holders(alive[0]()) if alive else ''}"
    )


def _holders(application: object) -> list[str]:
    """What still refers to an application, to say so in the failure."""
    return sorted({
        f"{type(holder).__name__} {getattr(holder, '__qualname__', '')}".strip()
        for holder in gc.get_referrers(application)
    })[:8]


def test_the_section_views_take_their_application_from_the_request() -> None:
    """The endpoints of the documentation views are made once, and the same ones serve every application."""
    from src.infrastructure.rest.routers import _docs_views  # noqa: PLC0415

    first, second = FastAPI(title="First"), FastAPI(title="Second")
    _docs_views.install_docs_views(first)
    _docs_views.install_docs_views(second)

    def endpoints(application: FastAPI) -> set[int]:
        return {id(route.endpoint) for route in application.routes if "/openapi/" in getattr(route, "path", "")}

    assert endpoints(first) == endpoints(second) != set()
