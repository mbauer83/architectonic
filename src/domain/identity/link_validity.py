"""How long a link that sets a password may stay usable: a range for each kind of link, and its default.

A link is a credential in a mailbox for as long as it lasts, so neither kind may last long; and one that
ends before its holder can read their mail is no use. A reset is asked for by its holder, who is waiting
for it: minutes to hours. An invitation goes to a new colleague, who may not open their mail the same
day: hours to a week.

The deployment's settings give a value in the range; a system administrator may change it, within the
same range, without a restart. Both are held to the ranges here and nowhere else.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ValidityUnit = Literal["minutes", "hours"]

_SECONDS: dict[ValidityUnit, int] = {"minutes": 60, "hours": 3600}


def _spoken(seconds: int) -> str:
    """A duration as a reader says it: in the largest whole unit of minutes, hours and days."""
    count, unit = next(
        (seconds // size, name) for size, name in ((86_400, "day"), (3600, "hour"), (60, "minute"))
        if seconds % size == 0
    )
    return f"{count} {unit}{'' if count == 1 else 's'}"


@dataclass(frozen=True, slots=True)
class ValidityRange:
    #: What the link is called where a refusal names it.
    called: str
    unit: ValidityUnit
    minimum: int
    maximum: int
    default: int

    def seconds(self, value: int) -> int:
        return value * _SECONDS[self.unit]

    @property
    def spoken(self) -> str:
        """The range as a reader says it: "from 5 minutes to 12 hours"."""
        return f"from {_spoken(self.seconds(self.minimum))} to {_spoken(self.seconds(self.maximum))}"

    def refusal(self, value: int) -> str | None:
        """Why `value`, in this range's unit, is not accepted, naming the range; None when it is."""
        if self.minimum <= value <= self.maximum:
            return None
        return f"{self.called} stays usable {self.spoken}, given in {self.unit}; {value} is outside that."


RESET_LINK = ValidityRange("A reset link", "minutes", minimum=5, maximum=12 * 60, default=60)
INVITATION_LINK = ValidityRange("An invitation link", "hours", minimum=1, maximum=7 * 24, default=72)
