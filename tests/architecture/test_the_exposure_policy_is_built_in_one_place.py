"""Every assurance read takes its exposure policy from `exposure_policy_of`, the one place it is built.

That function binds the request's one ceiling (the deployment's `max_classification`, the principal's
clearance and the transport cap) and the engagements the principal reads (7.5). A policy constructed
anywhere else from `max_classification` alone reads past both: the batched node-records read did, after
it and the clearance work met in one merge, and served another engagement's and an above-clearance
node to anyone who could reach the route.
"""

from __future__ import annotations

import re
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"
_OWNER = _SRC / "application" / "assurance" / "exposure.py"
_CONSTRUCTED = re.compile(r"\bAssuranceExposurePolicy\(")


def test_no_module_but_the_owner_constructs_an_exposure_policy() -> None:
    offenders = sorted(
        str(path.relative_to(_SRC.parent))
        for path in _SRC.rglob("*.py")
        if path != _OWNER and _CONSTRUCTED.search(path.read_text(encoding="utf-8"))
    )
    assert offenders == [], f"build the policy with exposure_policy_of(), not directly: {offenders}"
