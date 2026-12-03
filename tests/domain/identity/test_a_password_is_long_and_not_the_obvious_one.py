"""The password rule: length, not composition; and not one of the few everybody tries first."""

from __future__ import annotations

import pytest

from src.domain.identity.password_rule import (
    MAXIMUM_LENGTH,
    MINIMUM_LENGTH,
    PRODUCT_NAME,
    PasswordContext,
    password_refusal,
)

ADA = PasswordContext(login="ada")


def test_a_long_passphrase_of_plain_words_is_accepted() -> None:
    assert password_refusal("seven grey herons at dawn", ADA) is None


def test_no_composition_is_demanded() -> None:
    assert password_refusal("abcdefghijklmnopqrs", ADA) is None


@pytest.mark.parametrize("length", [0, 1, MINIMUM_LENGTH - 1])
def test_a_short_one_is_refused(length: int) -> None:
    assert password_refusal("ab" * 20, ADA) is None
    assert password_refusal(("ab" * 20)[:length], ADA) is not None


def test_one_at_the_minimum_is_accepted() -> None:
    assert password_refusal("a1b2c3d4e5f6g7h"[:MINIMUM_LENGTH], ADA) is None


def test_one_beyond_the_maximum_is_refused_not_truncated() -> None:
    assert password_refusal("ab" * (MAXIMUM_LENGTH // 2), ADA) is None
    assert password_refusal("ab" * (MAXIMUM_LENGTH // 2) + "c", ADA) is not None


@pytest.mark.parametrize(
    "password", ["PasswordPassword", "123456789012345", "aaaaaaaaaaaaaaaaaaaa", "ChangeMeChangeMe"],
)
def test_one_anybody_would_try_first_is_refused(password: str) -> None:
    assert password_refusal(password, ADA) is not None


@pytest.mark.parametrize("password", ["ada.lovelace@x.io", "ADA.LOVELACE@X.IOada.lovelace@x.io"])
def test_the_accounts_own_name_is_refused(password: str) -> None:
    assert password_refusal(password, PasswordContext(login="ada.lovelace@x.io")) is not None


@pytest.mark.parametrize("password", ["Momsanaladventure", "PolniyPizdec0211", "1qaz2wsx3edc4rfv"])
def test_one_of_the_most_common_is_refused_from_the_bundled_list(password: str) -> None:
    refusal = password_refusal(password, ADA)

    assert refusal is not None and refusal.code == "password_common"


_LOVELACE = PasswordContext(login="ada.lovelace", display_name="Ada King Lovelace", host="arch.example.org")


@pytest.mark.parametrize(
    ("password", "word"),
    [
        ("seven LOVELACE herons at dawn", "your login name"),
        ("ada.lovelace and seven herons", "your login name"),
        ("herons of the king at dawn", "your display name"),
        (f"my {PRODUCT_NAME.upper()} passphrase", "the product's name"),
        ("seven grey herons at example", "this site's host name"),
        ("arch.example.org grey herons", "this site's host name"),
    ],
)
def test_a_password_containing_a_word_of_its_context_is_refused_and_says_which(password: str, word: str) -> None:
    refusal = password_refusal(password, _LOVELACE)

    assert refusal is not None and refusal.code == "password_contains_context_word"
    assert refusal.message.endswith(f"{word}.")


def test_a_context_word_too_short_to_say_anything_is_not_looked_for() -> None:
    """`ada`, `org` and `arch` stated alone: only `arch` is long enough to be looked for."""
    context = PasswordContext(login="ada", display_name="Ada", host="arch.example.org")

    assert password_refusal("seven grey herons adorned", context) is None
    assert password_refusal("seven grey herons arch", context) is not None
