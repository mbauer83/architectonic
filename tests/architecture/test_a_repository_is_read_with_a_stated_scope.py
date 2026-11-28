"""There is no read of the repository that was made without deciding whose eyes it is for. [4.3]

`ArtifactRepository` cannot be constructed without a `VisibilityScope`, so a read without one is not a
runtime mistake waiting for a test: it does not type-check. Code that reads for the system itself says
`scope=UNRESTRICTED`, and every such place is found by searching for it.
"""

from __future__ import annotations

import inspect
import subprocess
from pathlib import Path

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope
from src.domain.repository.groups import UNCATEGORIZED

_ROOT = Path(__file__).resolve().parents[2]
_WITHOUT = """\
from src.application.artifacts.repository import ArtifactRepository
from src.application.ports import ReadableArtifactStore


def read(store: ReadableArtifactStore) -> None:
    ArtifactRepository(store).list_entities()
"""
_PORTS = "from src.application.ports"
_WITH = _WITHOUT.replace(
    _PORTS, f"from src.application.artifacts.visibility import UNRESTRICTED\n{_PORTS}",
).replace("ArtifactRepository(store)", "ArtifactRepository(store, scope=UNRESTRICTED)")


def _type_checked(tmp_path: Path, source: str) -> subprocess.CompletedProcess[str]:
    fixture = tmp_path / "reads_the_repository.py"
    fixture.write_text(source, encoding="utf-8")
    return subprocess.run(
        ["uv", "run", "zuban", "check", str(fixture)], cwd=_ROOT, capture_output=True, text=True, timeout=120,
        check=False,
    )


def test_a_read_without_a_scope_does_not_type_check(tmp_path: Path) -> None:
    checked = _type_checked(tmp_path, _WITHOUT)

    assert checked.returncode != 0
    assert 'Missing named argument "scope"' in checked.stdout


def test_the_same_read_with_one_does(tmp_path: Path) -> None:
    checked = _type_checked(tmp_path, _WITH)

    assert checked.returncode == 0, checked.stdout


def test_the_scope_has_no_default_to_fall_back_on() -> None:
    scope = inspect.signature(ArtifactRepository.__init__).parameters["scope"]

    assert scope.default is inspect.Parameter.empty
    assert scope.kind is inspect.Parameter.KEYWORD_ONLY


class TestWhatAScopeAdmits:
    def test_everything_where_it_is_unrestricted(self) -> None:
        assert UNRESTRICTED.is_unrestricted
        assert UNRESTRICTED.admits("enterprise", "diagram", UNCATEGORIZED)

    def test_the_named_groups_of_a_kind_in_a_tier_and_nothing_else(self) -> None:
        scope = VisibilityScope.of((Readable("engagement", "entity", frozenset({"payments"})),))

        assert scope.admits("engagement", "entity", "payments")
        assert not scope.admits("engagement", "entity", "platform")
        assert not scope.admits("engagement", "diagram", "payments")
        assert not scope.admits("enterprise", "entity", "payments")
        assert not scope.admits("engagement", "entity", UNCATEGORIZED), "content filed in no group is named too"

    def test_content_filed_in_no_group_is_in_the_group_the_index_gives_it(self) -> None:
        scope = VisibilityScope.of((Readable("engagement", "entity", frozenset({UNCATEGORIZED})),))

        assert scope.admits("engagement", "entity", UNCATEGORIZED)
        assert not scope.admits("engagement", "entity", "payments")

    def test_a_whole_kind_of_a_tier(self) -> None:
        scope = VisibilityScope.of((Readable("enterprise", "entity"),))

        assert scope.admits("enterprise", "entity", "anything") and scope.admits("enterprise", "entity", UNCATEGORIZED)
        assert not scope.admits("engagement", "entity", "anything")

    def test_an_empty_scope_admits_nothing(self) -> None:
        assert not VisibilityScope.of(()).admits("engagement", "entity", "payments")
