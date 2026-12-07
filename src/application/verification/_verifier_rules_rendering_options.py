"""What a diagram's stated rendering options get wrong (E374).

**E374** — `rendering-options` names an option its type does not offer, or a value the option does not take.
The write path refuses both, so this is a hand edit, a merge, or a diagram written before its type withdrew
an option; the picture is drawn at the default for what cannot be read, and the message says what is offered.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.verification.artifact_verifier_types import Issue, Severity, VerificationResult
from src.domain.diagrams.rendering_options import RENDERING_OPTIONS_KEY, RenderingOption, option_problems


def check_rendering_options(
    fm: Mapping[str, object], offered: tuple[RenderingOption, ...], result: VerificationResult, loc: str,
) -> None:
    """E374 for each option or value *fm* states that its type does not offer."""
    stated = fm.get(RENDERING_OPTIONS_KEY)
    if stated is None:
        return
    if not isinstance(stated, Mapping):
        result.issues.append(Issue(
            Severity.ERROR, "E374", f"{RENDERING_OPTIONS_KEY} is a mapping of option name to value.", loc,
        ))
        return
    result.issues.extend(
        Issue(Severity.ERROR, "E374", problem, loc)
        for problem in option_problems(offered, {str(name): value for name, value in stated.items()})
    )
