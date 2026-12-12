"""A perspective's id is its framework's id and its name, spelled in `[a-z0-9.-]`: it is passed in URLs, query
parameters and tool arguments, and an apostrophe in one ("parts-as-each-other's-environment") had to be escaped
everywhere it went. The apostrophe is dropped; a space becomes a hyphen.
"""

from __future__ import annotations

import re

from src.domain.repository.repo_default_stress_perspectives import STRESS_PERSPECTIVES, declared_framework

_PLAIN = re.compile(r"[a-z0-9.-]+")


def test_no_shipped_perspective_id_holds_anything_outside_the_plain_alphabet() -> None:
    spelled = [one.id for framework in STRESS_PERSPECTIVES for one in framework.perspectives]

    assert spelled
    assert [one for one in spelled if not _PLAIN.fullmatch(one)] == []


def test_a_declared_name_with_an_apostrophe_derives_the_id_without_it() -> None:
    framework = declared_framework("local", "Local", ("Each other's limits", "What if one part starves another?"))

    assert [one.id for one in framework.perspectives] == ["local.each-others-limits"]
    assert framework.perspectives[0].name == "Each other's limits"
