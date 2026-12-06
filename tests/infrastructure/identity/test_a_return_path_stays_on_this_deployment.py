"""Where a single sign-on returns the browser to is a path of this deployment, by one rule. [E10]

The path is written into a link by whoever sends it, and the browser follows it from a `meta refresh`,
dropping a tab or a line break first: `/\\t/evil.example` became `//evil.example`, another site. The rule —
one leading `/`, no backslash, no whitespace, no control character — is the GUI's too
(`returnPath.ts`), and both are held to the same cases.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.infrastructure.identity.oidc_client import safe_next

_CASES = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures" / "return_paths.json").read_text(encoding="utf-8"),
)


@pytest.mark.parametrize("path", _CASES["accepted"])
def test_a_path_of_this_deployment_is_followed(path: str) -> None:
    assert safe_next(path) == path


@pytest.mark.parametrize("path", _CASES["refused"])
def test_anything_else_is_the_start_page(path: str) -> None:
    assert safe_next(path) == "/"


def test_no_path_is_the_start_page() -> None:
    assert safe_next(None) == "/"
