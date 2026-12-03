"""A personal access token's text: what the writer mints, the reader accepts, and nothing else.

The pair is tested over what the form permits — any 64 hex characters with their checksum — not only
over what `mint_token_text` happens to produce.
"""

from __future__ import annotations

import zlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.domain.identity.token_text import TOKEN_PREFIX, is_token_text, mint_token_text, token_texts_in

_hex64 = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)


def _well_formed(middle: str) -> str:
    body = f"{TOKEN_PREFIX}{middle}"
    return f"{body}_{zlib.crc32(body.encode()):08x}"


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
def test_a_minted_token_is_read_as_one() -> None:
    minted = mint_token_text()

    assert is_token_text(minted)
    assert token_texts_in(f"see {minted} here") == (minted,)


def test_two_mints_differ() -> None:
    assert mint_token_text() != mint_token_text()


@given(_hex64)
def test_every_form_the_syntax_permits_reads_back(middle: str) -> None:
    text = _well_formed(middle)

    assert is_token_text(text)
    assert token_texts_in(f"token: {text}\n") == (text,)


@given(_hex64, st.integers(min_value=0, max_value=81))
def test_one_changed_character_is_no_token(middle: str, position: int) -> None:
    text = _well_formed(middle)
    replacement = "0" if text[position] != "0" else "1"
    damaged = f"{text[:position]}{replacement}{text[position + 1:]}"

    assert not is_token_text(damaged)
    assert token_texts_in(damaged) == ()


def test_prose_naming_the_format_carries_no_token() -> None:
    assert token_texts_in("Tokens look like arch_pat_<random>_<crc> and start with arch_pat_.") == ()


def test_a_token_inside_other_text_is_not_itself_a_token() -> None:
    minted = mint_token_text()

    assert not is_token_text(f" {minted}")
    assert not is_token_text(f"Bearer {minted}")


def test_every_token_in_a_content_is_found() -> None:
    first, second = mint_token_text(), mint_token_text()

    assert token_texts_in(f"a={first}\nb={second}") == (first, second)
