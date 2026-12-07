"""A new assurance record that is given no level is TLP:CLEAR, the 2.0 name of the lowest level.

Every create path — the stores, the application use cases, the REST bodies and the MCP tools —
defaulted to `TLP:WHITE`, the 1.0 name, while the GUI and the documentation name the level
TLP:CLEAR. The stored value was legal (WHITE is an alias of CLEAR) but every analysis created
without a level printed under the retired name. A record already stored under TLP:WHITE stays
readable: it is the same level, and nothing stored is rewritten.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from src.application.assurance import analysis as analysis_use_cases
from src.application.assurance import mutations
from src.application.assurance.ports import ConfidentialAssuranceStore
from src.domain.assurance.classification import TLP_CLEAR, TLP_WHITE, content_rank, normalize_tlp
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_write
from src.infrastructure.rest.routers.assurance._analysis_routes import CreateAnalysisBody
from src.infrastructure.rest.routers.assurance._write import CreateNodeBody
from tests.support.assurance_backends import ASSURANCE_BACKENDS, BACKEND_NAMES


@pytest.fixture(params=BACKEND_NAMES, ids=BACKEND_NAMES)
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Any]:
    yield from ASSURANCE_BACKENDS[request.param](tmp_path)


def _tlp_default(function: Callable[..., object]) -> object:
    return inspect.signature(function).parameters["tlp"].default


class TestEveryStoreDefaultsANewRecordToClear:
    def test_an_analysis_created_without_a_level_is_tlp_clear(self, store: Any) -> None:
        analysis_id = str(store.create_analysis("Brakes", "STPA"))

        record = store.get_analysis(analysis_id)

        assert record is not None
        assert record["tlp"] == TLP_CLEAR

    def test_a_node_created_without_a_level_is_tlp_clear(self, store: Any) -> None:
        node_id = str(store.create_node("hazard", "Vehicle does not stop"))

        record = store.get_node(node_id)

        assert record is not None
        assert record["tlp"] == TLP_CLEAR

    def test_a_record_stored_under_tlp_white_reads_back_as_the_lowest_level(self, store: Any) -> None:
        analysis_id = str(store.create_analysis("Pumps", "FMEA", tlp=TLP_WHITE))

        record = store.get_analysis(analysis_id)

        assert record is not None
        assert record["tlp"] == TLP_WHITE, "nothing stored is rewritten"
        assert normalize_tlp(str(record["tlp"])) == TLP_CLEAR
        assert content_rank(str(record["tlp"])) == content_rank(TLP_CLEAR)


class TestEveryCreatePathDefaultsToClear:
    def test_the_store_port(self) -> None:
        assert _tlp_default(ConfidentialAssuranceStore.create_analysis) == TLP_CLEAR
        assert _tlp_default(ConfidentialAssuranceStore.create_node) == TLP_CLEAR

    def test_the_application_use_cases(self) -> None:
        assert _tlp_default(analysis_use_cases.create_analysis) == TLP_CLEAR
        assert _tlp_default(mutations.create_node) == TLP_CLEAR

    def test_the_rest_bodies(self) -> None:
        assert CreateAnalysisBody(name="Brakes", method="STPA").tlp == TLP_CLEAR
        assert CreateNodeBody(node_type="hazard", name="Vehicle does not stop").tlp == TLP_CLEAR

    def test_the_mcp_tools(self) -> None:
        tools = {tool.name: tool for tool in asyncio.run(mcp_assurance_write.list_tools())}

        for name in ("assurance_create_analysis", "assurance_create_node"):
            assert tools[name].input_schema["properties"]["tlp"]["default"] == TLP_CLEAR, name
