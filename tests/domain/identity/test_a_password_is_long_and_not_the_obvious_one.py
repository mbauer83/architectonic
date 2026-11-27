"""The password rule: length, not composition; and not one of the few everybody tries first."""

from __future__ import annotations

import pytest

from src.domain.identity.password_rule import MAXIMUM_LENGTH, MINIMUM_LENGTH, password_refusal


def test_a_long_passphrase_of_plain_words_is_accepted() -> None:
    assert password_refusal("seven grey herons at dawn", account_name="ada") is None


def test_no_composition_is_demanded() -> None:
    assert password_refusal("abcdefghijklmnopqrs", account_name="ada") is None


@pytest.mark.parametrize("length", [0, 1, MINIMUM_LENGTH - 1])
def test_a_short_one_is_refused(length: int) -> None:
    assert password_refusal("ab" * 20, account_name="ada") is None
    assert password_refusal(("ab" * 20)[:length], account_name="ada") is not None


def test_one_at_the_minimum_is_accepted() -> None:
    assert password_refusal("a1b2c3d4e5f6g7h"[:MINIMUM_LENGTH], account_name="ada") is None


def test_one_beyond_the_maximum_is_refused_not_truncated() -> None:
    assert password_refusal("ab" * (MAXIMUM_LENGTH // 2), account_name="ada") is None
    assert password_refusal("ab" * (MAXIMUM_LENGTH // 2) + "c", account_name="ada") is not None


@pytest.mark.parametrize(
    "password", ["PasswordPassword", "123456789012345", "aaaaaaaaaaaaaaaaaaaa", "ChangeMeChangeMe"],
)
def test_one_anybody_would_try_first_is_refused(password: str) -> None:
    assert password_refusal(password, account_name="ada") is not None


@pytest.mark.parametrize("password", ["ada.lovelace@x.io", "ADA.LOVELACE@X.IOada.lovelace@x.io"])
def test_the_accounts_own_name_is_refused(password: str) -> None:
    assert password_refusal(password, account_name="ada.lovelace@x.io") is not None
