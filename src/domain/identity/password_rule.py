"""What a password must be to be accepted, following NIST SP 800-63B-4 for a single-factor password.

Length is the rule: at least 15 characters, any characters, no composition requirement and no forced
rotation. A password longer than the accepted maximum is refused rather than truncated, so what was typed
is what is checked. Beyond its length, a password is refused that

- is among the most common passwords: a bundled list (`common_passwords.txt`), a few more that are long
  only by repetition, and any one character repeated;
- contains a word of its context: the account's login name or display name, the product's name, or the
  host name the deployment is reached by — the words an attacker who knows where they are tries first.

Comparisons are case-insensitive. The conditions are stated here once, so a page can say them before
anything is typed (`CONDITIONS`), in the words a refusal uses.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from importlib.resources import files
from typing import Literal

MINIMUM_LENGTH = 15
MAXIMUM_LENGTH = 128
#: The product's own name: a context word for every deployment.
PRODUCT_NAME = "architectonic"
#: A context word shorter than this is not looked for inside a password: a two-letter login would refuse
#: nearly every passphrase, and finding it there says nothing about how guessable the password is.
SHORTEST_CONTEXT_WORD = 4

COMMON_CONDITION = "Not one of the most common passwords."
CONTEXT_CONDITION = "Not containing your login name, your display name, the product's name or this site's host name."
#: What a password must be beyond its length, as a page states it under the field.
CONDITIONS = (COMMON_CONDITION, CONTEXT_CONDITION)

RefusalCode = Literal["password_unacceptable", "password_common", "password_contains_context_word"]

#: Long enough to pass the length rule, common enough to be tried first, and not in the bundled list.
_TRIED_FIRST = frozenset({
    "password1234567",
    "password12345678",
    "correcthorsebatterystaple",
    "correct horse battery staple",
    "iloveyouiloveyou",
    "letmeinletmeinletmein",
    "changemechangeme",
    "administrator123",
})


@dataclass(frozen=True, slots=True)
class PasswordContext:
    """The words of one account and one deployment that a password of that account may not contain."""

    login: str
    display_name: str | None = None
    #: The host name the deployment is reached by; None where it states none.
    host: str | None = None


@dataclass(frozen=True, slots=True)
class PasswordRefusal:
    code: RefusalCode
    message: str


@functools.cache
def _common() -> frozenset[str]:
    text = files("src.domain.identity").joinpath("common_passwords.txt").read_text(encoding="utf-8")
    return _TRIED_FIRST | frozenset(line for line in text.splitlines() if line and not line.startswith("#"))


def _words_of(text: str | None) -> frozenset[str]:
    """`text` whole and each run of letters and digits in it, case-folded, those long enough to look for."""
    folded = (text or "").strip().casefold()
    return frozenset(word for word in {folded, *re.findall(r"\w+", folded)} if len(word) >= SHORTEST_CONTEXT_WORD)


def _context_word_in(folded: str, context: PasswordContext) -> str | None:
    """What of the context `folded` contains, as a refusal names it; None where it contains none of it."""
    named = (
        ("your login name", context.login),
        ("your display name", context.display_name),
        ("the product's name", PRODUCT_NAME),
        ("this site's host name", context.host),
    )
    return next((what for what, text in named if any(word in folded for word in _words_of(text))), None)


def password_refusal(password: str, context: PasswordContext) -> PasswordRefusal | None:
    """Why `password` is not accepted for the account `context` describes, or None when it is."""
    if len(password) < MINIMUM_LENGTH:
        return PasswordRefusal("password_unacceptable", f"A password has at least {MINIMUM_LENGTH} characters.")
    if len(password) > MAXIMUM_LENGTH:
        return PasswordRefusal("password_unacceptable", f"A password has at most {MAXIMUM_LENGTH} characters.")
    folded = password.casefold()
    if len(set(folded)) == 1 or folded in _common():
        return PasswordRefusal("password_common", "This password is among the most common ones; choose another.")
    if (what := _context_word_in(folded, context)) is not None:
        return PasswordRefusal("password_contains_context_word", f"A password does not contain {what}.")
    return None
