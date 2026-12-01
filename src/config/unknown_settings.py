"""A setting nobody reads is refused, wherever in the settings document it is stated.

A key that is not a setting was ignored, and the default stayed in force without a word: `session_idle_seconds`
for `session_idle_minutes` left a session good for thirty minutes of idleness whatever its author meant,
and `auht:` for `auth:` left a deployment serving without accounts. A misspelt setting is the one mistake
its author cannot see — the document reads as they intended — so it is said at start, by name, with the
setting it most resembles.
"""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar

from src.domain.deployment.layout import DEPLOYMENT_SETTINGS


class SettingsInvalid(ValueError):
    """The settings document states something no part of this product reads."""


#: Set while a command that must work beside a broken document reads it.
_TOLERATED: ContextVar[bool] = ContextVar("tolerating_what_nothing_reads", default=False)


@contextmanager
def tolerating_what_nothing_reads() -> Iterator[None]:
    """Inside this block a setting nobody reads is passed over, as it was before it was refused.

    For the commands that look at or stop a backend that is already running. Whoever misspelt a setting
    while it ran has to be able to stop it: those commands need the place of its record and nothing
    else, say what is wrong with the document, and go on with the defaults for the little they read.
    Starting is never done in here.
    """
    stated = _TOLERATED.set(True)
    try:
        yield
    finally:
        _TOLERATED.reset(stated)


def refusal_of_unknown(where: str, stated: Mapping[str, object], known: Iterable[str]) -> str | None:
    """What to say of the keys `stated` holds that are not among `known`, or None where it holds none.

    `where` names the section as its author wrote it (`auth`, `storage.assurance`), or is empty for the
    document's own sections.
    """
    known = sorted(known)
    unknown = sorted(str(key) for key in stated if key not in known)
    if not unknown or _TOLERATED.get():
        return None

    def said(key: str) -> str:
        named = f"{where}.{key}" if where else key
        nearest = difflib.get_close_matches(key, known, n=1, cutoff=0.7)
        closest = f"{where}.{nearest[0]}" if where and nearest else (nearest[0] if nearest else "")
        return f"{named!r} (did you mean {closest!r}?)" if closest else repr(named)

    what = "setting" if where else "section"
    plural = "s" if len(unknown) > 1 else ""
    return (
        f"The settings state {what}{plural} this product does not read: {', '.join(said(key) for key in unknown)}. "
        f"Nothing is assumed for a {what} that is not one: correct or remove it."
    )


#: The sections that are read by a reader of their own, which refuses what it does not know itself (`auth`,
#: `mail`, `limits`), and the one whose keys are module names (`modules`).
_READ_ELSEWHERE = ("auth", "mail", "limits", "modules")
#: The kinds of repository `repo_init` may state its values for separately.
_REPOSITORY_KINDS = ("engagement", "enterprise")
_DEPLOYMENT = "deployment"


def refuse_what_nothing_reads(data: Mapping[str, object], defaults_of: Mapping[str, Mapping[str, object]]) -> None:
    """Refuse a section of the settings document, or a setting in a section, that is not one. Every
    section in `defaults_of` is held to the keys it has a default for — there is no setting without one."""

    refusals: list[str] = []

    def held(where: str, stated: object, known: Mapping[str, object] | tuple[str, ...]) -> None:
        refusal = refusal_of_unknown(where, stated, known) if isinstance(stated, dict) else None
        if refusal is not None:
            refusals.append(refusal)

    held("", data, (*defaults_of, *_READ_ELSEWHERE, _DEPLOYMENT))
    # Read by the deployment layout, from the same document, before any of the rest is.
    held(_DEPLOYMENT, data.get(_DEPLOYMENT), DEPLOYMENT_SETTINGS)
    for name, defaults in defaults_of.items():
        section = data.get(name)
        if not isinstance(section, dict):
            continue
        if name == "repo_init":
            own = tuple(key for key in defaults if key not in _REPOSITORY_KINDS)
            held(name, section, (*own, *_REPOSITORY_KINDS))
            for kind in _REPOSITORY_KINDS:
                held(f"{name}.{kind}", section.get(kind), own)
            continue
        held(name, section, defaults)
        for part, of_the_part in defaults.items():
            if isinstance(of_the_part, dict):
                held(f"{name}.{part}", section.get(part), of_the_part)
    if refusals:
        # Everything that is wrong with the document at once: it is corrected in one reading.
        raise SettingsInvalid(" ".join(refusals))
