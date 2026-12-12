"""The one reading of "a place on the server's disk" in text told to a caller (`server_locations`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.server_locations import ELSEWHERE, RELATIVE, without_locations
from src.application.verification._issue_serialization import diagnostic_text

ROOT = Path("/srv/deploy/engagements/ENG-A")
INNER = ROOT / "nested"


@pytest.mark.parametrize("text", [
    "Cloning into '/tmp/x/y'...",
    "fatal: could not create work tree dir '/var/lib/a': Permission denied",
    "open file:///etc/passwd now",
    "key at ~/.ssh/id_ed25519.",
    r"at C:\Users\someone\repo, failed",
])
def test_an_absolute_path_no_named_location_holds_is_replaced(text: str) -> None:
    told = without_locations(text, {})
    assert ELSEWHERE in told
    assert not any(part in told for part in ("/tmp", "/var", "/etc", ".ssh", "Users"))


@pytest.mark.parametrize("text", [
    "see https://example.com/a/b and git@host:org/repo.git",
    "pulled origin/main, 3/4 done; ratio 1/2",
    "a / b",
])
def test_what_is_not_a_place_on_disk_is_left_as_written(text: str) -> None:
    assert without_locations(text, {}) == text


def test_a_named_location_is_named_by_what_it_is_and_a_path_inside_stays_relative_to_it() -> None:
    told = without_locations(f"{ROOT}/docs/a.md changed; {INNER} too.", {ROOT: "engagement", INNER: "inner"})
    assert told == "engagement/docs/a.md changed; inner too."


def test_a_named_location_is_recognised_as_resolved(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    assert without_locations(f"in {real}/x", {link: "engagement"}) == "in engagement/x"


def test_a_location_named_relative_shows_a_path_inside_it_relative_to_it() -> None:
    told = without_locations(f"{ROOT}/docs/a.md refers to {ROOT}; {ROOT}2/x is elsewhere", {ROOT: RELATIVE})
    assert told == f"docs/a.md refers to .; {ELSEWHERE} is elsewhere"


def test_a_diagnostic_names_no_absolute_path_outside_the_repositories() -> None:
    """Old behaviour: the verifier's prose had the repository roots stripped and nothing else, so a finding that
    quoted a file elsewhere — a temporary staging folder, the user's home — reached the caller as written."""
    told = diagnostic_text(f"{ROOT}/docs/a.md links to /home/someone/notes.md and {ROOT}/b.md", [ROOT])
    assert told == f"docs/a.md links to {ELSEWHERE} and b.md"


def test_an_address_the_caller_can_reach_is_kept_and_a_path_elsewhere_is_not() -> None:
    """A refusal that says where to go instead names a route, not a place on the disk (P2 item 15)."""
    told = without_locations(
        "use POST /api/candidates/<id>/apply, or read /admin/api/server-info; not /srv/x", {},
        addresses=("/api/", "/admin/api/"),
    )
    assert told == f"use POST /api/candidates/<id>/apply, or read /admin/api/server-info; not {ELSEWHERE}"


def test_a_refusal_quoting_a_write_tells_its_paths_as_every_answer_does() -> None:
    """`WriteResult.refused_because` is where a refusal quotes a write's words: errors by code, or its warnings."""
    from src.infrastructure.write.artifact_write.types import WriteResult

    root = Path("/srv/deploy/engagement")
    refused = WriteResult(False, root / "model" / "x.md", "X", None, [f"wrote nothing to {root}/model/x.md"], {
        "issues": [{"severity": "error", "code": "E001", "message": f"{root}/model/x.md is malformed"},
                   {"severity": "warning", "code": "W001", "message": "an aside"}],
    })
    warned = WriteResult(False, root / "model" / "x.md", "X", None, [f"wrote nothing to {root}/model/x.md"], None)

    assert refused.refused_because([root]) == "E001: model/x.md is malformed"
    assert warned.refused_because([root]) == "wrote nothing to model/x.md"


def test_a_result_answered_whole_tells_its_warnings() -> None:
    from dataclasses import dataclass

    from src.application.verification._issue_serialization import said_if_any, told_answer

    @dataclass(frozen=True)
    class Said:
        rows: int
        warnings: tuple[str, ...]

    root = Path("/srv/deploy/engagement")

    assert told_answer(Said(2, (f"read {root}/a.md",)), [root]) == {"rows": 2, "warnings": ["read a.md"]}
    assert said_if_any(None, [root]) is None
    assert said_if_any(f"{root}/a.md failed", [root]) == "a.md failed"
