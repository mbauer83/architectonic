"""How one diagram is drawn, as distinct from what it draws: the rendering options its type declares.

A diagram type declares the options it offers — each a name, what it is called and means, the values it
may take, and the one it takes unless the diagram says otherwise — beside the structure of its content,
and is the only place that names them: a generic component carries an option, it never knows one.
A diagram states the values it chooses under `rendering-options:` in its frontmatter; every body drawn
for it is drawn with those values and the defaults for the rest (`resolved_options`), so a refresh, an
edit and a new diagram draw the same picture.

A stated value is a value the type declares, under a name the type declares; anything else is refused
when it is written (`option_problems`) and reported when it is read.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

#: Where a diagram states the values it chooses.
RENDERING_OPTIONS_KEY = "rendering-options"

#: An option's values, each by its option's name: what a renderer is given.
type RenderingChoices = Mapping[str, str]


@dataclass(frozen=True)
class OptionValue:
    """One value an option may take, with the words a reader chooses it by."""

    value: str
    label: str


@dataclass(frozen=True)
class RenderingOption:
    """One way a diagram of this type may be drawn differently, its values, and the one it takes by default."""

    name: str
    label: str
    description: str
    values: tuple[OptionValue, ...]
    default: str

    def __post_init__(self) -> None:
        if self.default not in self.accepted:
            raise ValueError(f"rendering option {self.name!r}: the default {self.default!r} is not one of its values")

    @property
    def accepted(self) -> tuple[str, ...]:
        return tuple(value.value for value in self.values)


def stated_options(frontmatter: Mapping[str, object]) -> dict[str, str]:
    """The values a diagram's frontmatter states, each by its option's name; empty where it states none."""
    stated = frontmatter.get(RENDERING_OPTIONS_KEY)
    if not isinstance(stated, Mapping):
        return {}
    return {str(name): str(value) for name, value in stated.items()}


def option_problems(declared: Sequence[RenderingOption], stated: Mapping[str, object]) -> list[str]:
    """Everything wrong with *stated* against what the type declares, one sentence each; empty when sound."""
    by_name = {option.name: option for option in declared}
    return [problem for name, value in stated.items() if (problem := _problem(by_name, name, value)) is not None]


def _problem(by_name: Mapping[str, RenderingOption], name: str, value: object) -> str | None:
    match by_name.get(name):
        case None:
            offered = ", ".join(sorted(by_name)) or "none"
            return f"rendering option {name!r} is not one this diagram type offers (it offers: {offered})."
        case option if value not in option.accepted:
            return f"rendering option {name!r} takes one of {', '.join(option.accepted)}, not {value!r}."
        case _:
            return None


def resolved_options(declared: Sequence[RenderingOption], stated: Mapping[str, object]) -> dict[str, str]:
    """Every declared option's value for a diagram stating *stated*: its own where it states a sound one, else
    the default. A value the type does not declare is never handed to a renderer."""
    return {
        option.name: value if isinstance(value := stated.get(option.name), str) and value in option.accepted
        else option.default
        for option in declared
    }


def options_as_stored(
    declared: Sequence[RenderingOption], stored: Mapping[str, str], stated: Mapping[str, object] | None,
) -> dict[str, str]:
    """What a write stores: the diagram's stored values with *stated* laid over them, each kept only where it is
    not the default, since a value equal to the default states nothing a later default should not change.

    Raises `ValueError` naming every problem when *stated* names an option or a value the type does not declare.
    """
    if stated is not None and (problems := option_problems(declared, stated)):
        raise ValueError(" ".join(problems))
    merged = {**stored, **{name: str(value) for name, value in (stated or {}).items()}}
    defaults = {option.name: option.default for option in declared}
    return {name: value for name, value in merged.items() if defaults.get(name) != value}
