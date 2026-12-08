"""XC8: every portable export is on record by name, though it only reads.

Allowed reads are counted per principal, cell and day, not listed. A portable file leaves every control the
product has, so its operation is `recorded`: an allowed export is kept in full, as a write is, and a refused
one as every refusal is. Nothing else about the read path changes.
"""

from __future__ import annotations

from pathlib import Path

from src.application.access.authorization import Denied, Permitted
from src.application.access.decision_log import log_decision
from src.application.operations import CATALOG
from src.domain.identity.principal import LOCAL_USER
from src.domain.operation_resource import RepositoryResource
from src.infrastructure.access.sqlite_decision_log import SqliteDecisionLog

_EXPORT = CATALOG.by_id["diagrams_export_portable_diagram"]
_SVG = CATALOG.by_id["diagrams_read_diagram_svg"]


def _resource() -> RepositoryResource:
    return RepositoryResource(scope="engagement", kind="diagram", artifact_id="ARC@1.x.view")


def test_the_export_is_a_recorded_read() -> None:
    assert (_EXPORT.action, _EXPORT.recorded) == ("read", True)
    assert not _SVG.recorded


def test_an_allowed_export_is_kept_in_full(tmp_path: Path) -> None:
    log = SqliteDecisionLog(tmp_path / "decisions.sqlite3")

    kept = log_decision(log, LOCAL_USER, _EXPORT, _resource, Permitted(("reads",)), engagement="ENG-A", now=1_000)

    [entry] = log.decisions().items
    assert kept is not None and entry.entry_id == kept, "the file names the entry the log lists"
    assert (entry.operation_id, entry.outcome, entry.principal_id, entry.at) == (
        "diagrams_export_portable_diagram", "allow", LOCAL_USER.id, 1_000,
    )
    assert not log.read_counts(since_day=0).items


def test_a_refused_export_is_kept_as_every_refusal_is(tmp_path: Path) -> None:
    log = SqliteDecisionLog(tmp_path / "decisions.sqlite3")

    log_decision(log, LOCAL_USER, _EXPORT, _resource, Denied("not_permitted", "no"), engagement="ENG-A", now=1_000)

    assert [entry.outcome for entry in log.decisions().items] == ["deny"]


def test_an_ordinary_read_is_still_counted_not_listed(tmp_path: Path) -> None:
    log = SqliteDecisionLog(tmp_path / "decisions.sqlite3")

    kept = log_decision(log, LOCAL_USER, _SVG, _resource, Permitted(("reads",)), engagement="ENG-A", now=1_000)

    assert kept is None
    assert not log.decisions().items
    assert [count.count for count in log.read_counts(since_day=0).items] == [1]
