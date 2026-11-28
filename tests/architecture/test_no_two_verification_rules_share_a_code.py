"""A diagnostic code names one rule.

A finding is known by its code: suppressions, documentation, tests and people refer to `W047`, not to
the sentence beside it. Two rules under one code make every such reference ambiguous, and nothing
stopped it — a rule about spaces and a rule about activity diagrams both carried `W047` for a while,
each registered correctly in its own place.

This walks every verification contribution the product registers — the repository-wide ones and each
diagram type's own, for diagrams and for the repository — and holds that a code is declared by one
rule. A rule is its class: the same class registered for several diagram types is one rule.

It covers the rules that declare their codes (`diagnostic_codes` on a contribution). Rules written inline
in the verifier state a code only where they raise it, and are not found here.
"""

from __future__ import annotations

from collections import defaultdict

from src.application.verification._verifier_contribution_runner import GENERIC_REPOSITORY_CONTRIBUTIONS
from src.infrastructure.app_bootstrap import complete_diagram_type_catalog


def _rules_by_code() -> dict[str, set[str]]:
    declared: dict[str, set[str]] = defaultdict(set)
    contributions = list(GENERIC_REPOSITORY_CONTRIBUTIONS)
    for module in complete_diagram_type_catalog().all_diagram_types().values():
        contributions += [*module.diagram_verification_contributions(), *module.repository_verification_contributions()]
    for contribution in contributions:
        rule = type(contribution)
        for code in getattr(contribution, "diagnostic_codes", ()):
            declared[code].add(f"{rule.__module__}.{rule.__qualname__}")
    return declared


def test_the_walk_finds_the_rules() -> None:
    declared = _rules_by_code()

    assert len(declared) >= 15, sorted(declared)
    assert "W047" in declared, "the code whose collision this test was written after"


def test_each_code_is_declared_by_one_rule() -> None:
    shared = {code: sorted(rules) for code, rules in _rules_by_code().items() if len(rules) > 1}

    assert shared == {}
