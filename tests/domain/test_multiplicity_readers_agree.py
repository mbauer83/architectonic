"""The server reads a multiplicity as the client does: both readers are held to one fixture.

`tests/fixtures/multiplicities.json` is read by `parse_multiplicity` here and by `parseMultiplicity` in
`tools/gui/src/domain/__tests__/multiplicity.test.ts`. The connection forms each kept a pattern of their own
that accepted `5..2`, which the write path refuses.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.domain.multiplicity import Multiplicity, parse_multiplicity

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "multiplicities.json"
_CASES: list[dict[str, Any]] = json.loads(_FIXTURE.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", _CASES, ids=[repr(case["text"]) for case in _CASES])
def test_the_server_reads_each_case_as_the_fixture_states(case: dict[str, Any]) -> None:
    bounds = case["bounds"]

    assert parse_multiplicity(case["text"]) == (Multiplicity(bounds["lower"], bounds["upper"]) if bounds else None)
