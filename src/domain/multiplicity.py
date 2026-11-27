"""A UML multiplicity — `n`, `n..m`, `n..*` or `*` — read in one place.

Two readers needed it: the connection-file verifier (E125), which had its own pattern and accepted
`5..2`, and the data-type structure rule on relation ends (D12), which also needs the bounds
(a composite end's upper bound is at most one, D11). UML 2.5.1 §7.8.8 adds what the pattern could
not say: the lower bound is non-negative and the upper is not below it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

_FORM: Final = re.compile(r"\A(?:(?P<lower>\d+)(?:\.\.(?P<upper>\d+|\*))?|(?P<many>\*))\Z")


@dataclass(frozen=True)
class Multiplicity:
    """Bounds of a multiplicity; `upper` is None for `*`."""

    lower: int
    upper: int | None


def parse_multiplicity(text: str) -> Multiplicity | None:
    """The bounds `text` states, or None where it is not a multiplicity (or its upper is below its lower)."""
    match = _FORM.match(text.strip())
    if match is None:
        return None
    if match.group("many"):
        return Multiplicity(0, None)
    lower = int(match.group("lower"))
    upper_text = match.group("upper")
    if upper_text is None:
        return Multiplicity(lower, lower)
    upper = None if upper_text == "*" else int(upper_text)
    return Multiplicity(lower, upper) if upper is None or upper >= lower else None
