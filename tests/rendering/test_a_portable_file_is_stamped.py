"""A portable file says when it was made, from where, by which product, and where that is on record.

The foot of the file reads "Exported <UTC time> from <repository>, version <product version>", and its
metadata states the same and the id of the decision-log entry that records the export. Where accounts are
served, the foot names the exporter by display name — never login, address or id — unless the deployment
turns that off (`exchange.portable_file_names_exporter: false`); a single-user installation names nobody and
keeps no log. The foot and the metadata are text someone typed, written escaped (XC7).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.deployment.layout import ENV_SETTINGS_PATH
from src.domain.diagrams.portable_reading import PortableReading, PortableStamp, stamp_line
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.picture_reading.portable_file import ReaderBundle, portable_file, stamp_metadata
from src.infrastructure.product_version import product_version
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams import _portable
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.api_app import build_api_app
from tests.support.identity_fixtures import account
from tests.support.rendered_pictures import RenderedModel, copy_rendered_model, plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_HOSTILE = '</footer><img src=x onerror=alert(1)>'
_META = re.compile(r'<meta name="architectonic:([a-z-]+)" content="([^"]*)">')
_FOOT = re.compile(r'<footer class="pr-stamp">(.*?)</footer>', re.DOTALL)


def test_the_foot_reads_when_from_where_and_which_version() -> None:
    stamp = PortableStamp("2026-12-09T10:00:00Z", "ENG-A", "0.14.0", None, "17")

    assert stamp_line(stamp) == "Exported 2026-12-09T10:00:00Z from ENG-A, version 0.14.0."
    assert dict(_META.findall(stamp_metadata(stamp))) == {
        "exported-at": "2026-12-09T10:00:00Z", "exported-from": "ENG-A", "product-version": "0.14.0",
        "decision-log-entry": "17",
    }


def test_a_named_exporter_and_a_repository_name_are_written_as_text() -> None:
    """XC7: the foot and the metadata are typed text, so neither may open markup."""
    stamp = PortableStamp("2026-12-09T10:00:00Z", _HOSTILE, "0.14.0", _HOSTILE, None)

    assert stamp_line(stamp).startswith(f"Exported by {_HOSTILE}, 2026-12-09T10:00:00Z from ")
    assert "<img" not in stamp_metadata(stamp) and "&lt;img" in stamp_metadata(stamp)


def test_the_foot_of_a_file_is_written_as_text() -> None:
    """XC7, in the file: a display name or a repository name spelled as markup stays text at the foot."""
    stamp = PortableStamp("2026-12-09T10:00:00Z", _HOSTILE, "0.14.0", _HOSTILE, "3")
    reading = PortableReading("ARC@1.x.v", "View", "archimate-layered", None, stamp, (), (), {}, None)

    document = portable_file(reading, "<svg/>", ReaderBundle(script="/* r */", style="/* s */"))

    foot = _FOOT.search(document)
    assert foot is not None and "&lt;img" in foot.group(1)
    assert "<img" not in document and "</footer><img" not in document


@pytest.fixture(autouse=True)
def _a_built_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_portable, "reader_bundle", lambda: ReaderBundle(script="/* r */", style="/* s */"))


@pytest.fixture
def served(rendered_model_original: RenderedModel, tmp_path: Path) -> Iterator[tuple[ServedAccounts, RenderedModel]]:
    model = copy_rendered_model(rendered_model_original, tmp_path / "workspace")
    s.init_state(ArtifactRepository(shared_artifact_index([model.repo]), scope=UNRESTRICTED), model.repo, None,
                 name=ENGAGEMENT)
    try:
        yield serving_accounts(tmp_path / "deployment"), model
    finally:
        reset_state_for_test()


def _names(text: str, value: str) -> bool:
    """Whether *text* states *value* as a value of its own, not as part of a longer word: a short login such as
    "ada" occurs inside "metadata" in every file."""
    return re.search(rf"(?<![\w@.-]){re.escape(value)}(?![\w@.-])", text) is not None


def _exported(served: tuple[ServedAccounts, RenderedModel]) -> tuple[str, str, dict[str, str]]:
    """The file a reader named Ada exports, its foot, and its metadata."""
    accounts, model = served
    ada = account(accounts.identity, "ada")
    browser = accounts.client()
    assert accounts.log_in(browser, "ada").status_code == 200
    answer = browser.get(f"/api/diagrams/{model.scenes['top-to-bottom'].path.stem}/portable")
    assert answer.status_code == 200, answer.text
    foot = _FOOT.search(answer.text)
    assert foot is not None
    for withheld in (ada.login, ada.id, str(ada.email)):
        assert not _names(answer.text, withheld), "only the display name is named"
    return answer.text, foot.group(1), dict(_META.findall(answer.text))


def test_an_export_names_its_exporter_by_display_name_and_its_entry_in_the_log(
    served: tuple[ServedAccounts, RenderedModel],
) -> None:
    _, foot, metadata = _exported(served)

    when = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
    assert re.fullmatch(rf"Exported by Ada, {when} from {ENGAGEMENT}, version {re.escape(product_version())}\.", foot)
    assert metadata["exported-by"] == "Ada"
    assert (metadata["exported-from"], metadata["product-version"]) == (ENGAGEMENT, product_version())
    log = served[0].access.decision_log
    assert log is not None
    [entry] = [
        entry for entry in log.decisions().items if entry.operation_id == "diagrams_export_portable_diagram"
    ]
    assert metadata["decision-log-entry"] == entry.entry_id


def test_a_deployment_may_turn_the_exporters_name_off(
    served: tuple[ServedAccounts, RenderedModel], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = tmp_path / "settings.yaml"
    settings.write_text("exchange:\n  portable_file_names_exporter: false\n", encoding="utf-8")
    monkeypatch.setenv(ENV_SETTINGS_PATH, str(settings))

    text, foot, metadata = _exported(served)

    assert re.match(r"Exported \d{4}-", foot)
    assert "Ada" not in text and "exported-by" not in metadata
    assert metadata["decision-log-entry"], "the export is on record whether or not the file names its exporter"


def test_a_single_user_installation_names_nobody_and_points_at_no_log(rendered_model: RenderedModel) -> None:
    s.init_state(ArtifactRepository(shared_artifact_index([rendered_model.repo]), scope=UNRESTRICTED),
                 rendered_model.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            answer = client.get(f"/api/diagrams/{rendered_model.scenes['top-to-bottom'].path.stem}/portable")
    finally:
        reset_state_for_test()

    assert answer.status_code == 200, answer.text
    metadata = dict(_META.findall(answer.text))
    assert set(metadata) == {"exported-at", "exported-from", "product-version"}
    foot = _FOOT.search(answer.text)
    assert foot is not None and re.match(r"Exported \d{4}-", foot.group(1))
