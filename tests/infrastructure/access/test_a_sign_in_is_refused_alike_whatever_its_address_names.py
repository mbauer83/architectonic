"""A sign-in by e-mail address is refused in the same words whether the address names no account, several,
or one whose password was not typed: the answer is no way to learn which addresses exist. [AC.9]"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.application.identity.accounts import create_account
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, PASSWORD, account, account_sharing_an_address


def _refusal(served: ServedAccounts, login: str, password: str = PASSWORD) -> tuple[int, Any]:
    answer = served.log_in(served.client(), login, password)
    detail = answer.json()["detail"]
    return answer.status_code, (detail["code"], detail["message"], answer.headers.get("set-cookie"))


def test_an_unknown_a_shared_and_a_known_address_with_a_wrong_password_answer_alike(tmp_path: Path) -> None:
    served: ServedAccounts = serving_accounts(tmp_path)
    account(served.identity, "ada")
    create_account(served.identity, login="bo", password=PASSWORD, email="team@example.org", actor="t", now=NOW)
    account_sharing_an_address(served.identity, "cy", "team@example.org")

    answers = {
        _refusal(served, "nobody@example.org"),
        _refusal(served, "team@example.org"),
        _refusal(served, "ada@example.org", "not the password at all"),
    }

    assert len(answers) == 1 and next(iter(answers))[0] == 401, answers
    assert served.log_in(served.client(), "ada@example.org").status_code == 200
