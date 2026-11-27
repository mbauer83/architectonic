"""What a password must be to be accepted, following NIST SP 800-63B-4 for a single-factor password.

Length is the rule: at least 15 characters, any characters, no composition requirement and no forced
rotation. A long password that is one of the few everybody tries first is refused, as is one built from
the account's own name. A password longer than the accepted maximum is refused rather than truncated, so
what was typed is what is checked.
"""

from __future__ import annotations

MINIMUM_LENGTH = 15
MAXIMUM_LENGTH = 128

#: Long enough to pass the length rule, common enough to be tried first. Compared case-insensitively.
_TRIED_FIRST = frozenset({
    "passwordpassword",
    "password1234567",
    "password12345678",
    "123456789012345",
    "1234567890123456",
    "qwertyuiopasdfgh",
    "qwertyuiopasdfghjkl",
    "correcthorsebatterystaple",
    "correct horse battery staple",
    "iloveyouiloveyou",
    "letmeinletmeinletmein",
    "changemechangeme",
    "administrator123",
    "architectonic123",
})


def password_refusal(password: str, *, account_name: str) -> str | None:
    """Why `password` is not accepted for the account, or None when it is."""
    if len(password) < MINIMUM_LENGTH:
        return f"A password has at least {MINIMUM_LENGTH} characters."
    if len(password) > MAXIMUM_LENGTH:
        return f"A password has at most {MAXIMUM_LENGTH} characters."
    folded = password.casefold()
    if len(set(folded)) == 1 or folded in _TRIED_FIRST:
        return "This password is among the first anyone would try; choose another."
    name = account_name.strip().casefold()
    if name and folded.replace(name, "") == "":
        return "A password is not the account's name."
    return None
