"""The confidential-diagram viewer decides per reader, not only per store (7.1, SC15).

A confidential assurance diagram has no image on disk (G-f) and is rendered on demand in memory. It is
shown only while the store is unlocked, and only to a reader whose ceiling — clearance, deployment and
transport — admits its classification. Asking only whether the store was unlocked showed every reader of
the repository a diagram the store withholds from them. A lensed download renders too, so it is held to
the same gate.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException

from src.application.access.clearance import AssuranceReach
from src.application.assurance.reader_reach import reaching_with
from src.infrastructure.rest.routers.diagrams import _serving as serving

_AMBER_BOWTIE = "BOWTIE@1.aaaaaa.x"


def _write_bowtie(tmp_path: Path, artifact_id: str, tlp: str) -> Path:
    p = tmp_path / f"{artifact_id}.puml"
    p.write_text(
        f"---\nartifact-id: {artifact_id}\nartifact-type: diagram\nname: X\n"
        f"diagram-type: bowtie\ntlp: {tlp}\nversion: 0.1.0\nstatus: draft\n"
        "last-updated: '2026-06-16'\n---\n@startuml\n@enduml\n",
        encoding="utf-8",
    )
    return p


class _Context:
    max_classification = "TLP:RED"

    def __init__(self, *, unlocked: bool) -> None:
        self._unlocked = unlocked

    def is_available(self) -> bool:
        return self._unlocked


@pytest.fixture()
def amber_bowtie(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    p = _write_bowtie(tmp_path, _AMBER_BOWTIE, "TLP:AMBER")

    class _Diag:
        artifact_id = _AMBER_BOWTIE
        diagram_type = "bowtie"
        path = p

    class _Repo:
        def get_diagram(self, _id: str) -> object:
            return _Diag()

    monkeypatch.setattr(serving.s, "maybe_engagement_root", lambda: tmp_path)
    monkeypatch.setattr(serving.s, "get_repo", lambda: _Repo())
    return p


def _store(monkeypatch: pytest.MonkeyPatch, *, unlocked: bool) -> None:
    import src.infrastructure.mcp.assurance_mcp.context as ctx

    monkeypatch.setattr(ctx, "get_assurance_context", lambda: _Context(unlocked=unlocked))


def _reader(ceiling: str | None) -> AssuranceReach:
    return AssuranceReach(ceiling=ceiling, clearance=ceiling)


def test_a_locked_store_yields_403(amber_bowtie: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _store(monkeypatch, unlocked=False)

    with pytest.raises(HTTPException) as refused:
        serving.get_diagram_svg(_AMBER_BOWTIE)

    assert refused.value.status_code == 403


@pytest.mark.parametrize("ceiling", [None, "TLP:GREEN"], ids=["no clearance", "cleared for green"])
def test_an_unlocked_store_still_refuses_a_reader_not_cleared_for_the_diagram(
    amber_bowtie: Path, monkeypatch: pytest.MonkeyPatch, ceiling: str | None,
) -> None:
    _store(monkeypatch, unlocked=True)

    with reaching_with(lambda: _reader(ceiling)), pytest.raises(HTTPException) as refused:
        serving.get_diagram_svg(_AMBER_BOWTIE)

    assert refused.value.status_code == 403
    assert "clearance" in str(refused.value.detail)


def test_a_reader_cleared_for_the_diagram_passes_the_gate(amber_bowtie: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _store(monkeypatch, unlocked=True)

    with reaching_with(lambda: _reader("TLP:AMBER")):
        serving._refuse_unless_cleared(amber_bowtie, "bowtie")


def test_an_unclassified_assurance_diagram_needs_the_top_clearance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    unclassified = tmp_path / "BOWTIE@1.cccccc.z.puml"
    unclassified.write_text(
        "---\nartifact-id: BOWTIE@1.cccccc.z\nartifact-type: diagram\nname: Z\ndiagram-type: bowtie\n"
        "version: 0.1.0\nstatus: draft\nlast-updated: '2026-06-16'\n---\n@startuml\n@enduml\n",
        encoding="utf-8",
    )
    _store(monkeypatch, unlocked=True)

    with reaching_with(lambda: _reader("TLP:AMBER")), pytest.raises(HTTPException):
        serving._refuse_unless_cleared(unclassified, "bowtie")
    with reaching_with(lambda: _reader("TLP:RED")):
        serving._refuse_unless_cleared(unclassified, "bowtie")


def test_a_publishable_assurance_diagram_is_not_gated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    green = _write_bowtie(tmp_path, "BOWTIE@1.bbbbbb.y", "TLP:GREEN")
    _store(monkeypatch, unlocked=False)

    with reaching_with(lambda: _reader(None)):
        serving._refuse_unless_cleared(green, "bowtie")


def test_a_lensed_download_of_a_confidential_diagram_is_held_to_the_same_gate(
    amber_bowtie: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lensed download renders the diagram, so it is a viewer as much as the SVG route is."""
    _store(monkeypatch, unlocked=True)

    with reaching_with(lambda: _reader("TLP:GREEN")), pytest.raises(HTTPException) as refused:
        serving.download_diagram(_AMBER_BOWTIE, format="svg", legend=True)

    assert refused.value.status_code == 403
