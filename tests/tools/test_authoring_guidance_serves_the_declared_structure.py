"""MCP serves a diagram type's declared structure as the canvas reads it (plan §3.3, moved to canvas stage 3).

`artifact_authoring_guidance(diagram_type=…)` carries a `structure` block: exactly what `GET /api/diagram-types/
{type}/structure` serves, so an agent composing `diagram.part.*` commands reads the same rules the canvas evaluates
its offers from and the write path enforces. REST's `/api/authoring-guidance` shares the builder (parity).
"""

from __future__ import annotations

import pytest

from src.infrastructure.app_bootstrap import build_module_registry
from src.infrastructure.mcp.artifact_mcp.write.entity import artifact_authoring_guidance
from src.infrastructure.rest.contracts.authoring_guidance import AuthoringGuidanceResponse
from src.infrastructure.rest.contracts.diagram_structure import DiagramStructureResponse, structure_payload

_MODULES = build_module_registry(complete_vocabulary=True).all_diagram_types()


@pytest.mark.parametrize("name", ["activity", "sequence", "datatype", "archimate-application", "c4-container"])
def test_the_guidance_for_a_diagram_type_states_its_structure_as_the_catalogue_serves_it(name: str) -> None:
    module = next(module for key, module in _MODULES.items() if str(key) == name)

    guidance = artifact_authoring_guidance(diagram_type=name)

    block = guidance["diagram_type_guidance"]
    assert isinstance(block, dict)
    assert block["structure"] == structure_payload(name, module.structure, module.rendering_options)
    assert DiagramStructureResponse.model_validate(block["structure"]).model_dump(mode="json") == block["structure"]


def test_the_rest_contract_keeps_the_structure_s_nulls_where_the_block_omits_its_own() -> None:
    """`role: null` is an unplaced bound, not an absent field: the block omits nulls, the structure must not."""
    guidance = artifact_authoring_guidance(diagram_type="activity")

    wire = AuthoringGuidanceResponse.model_validate(guidance).model_dump(mode="json", exclude_none=True)

    facets = wire["diagram_type_guidance"]["structure"]["facets"]
    assert any(facet.get("facet") == "end-bound" and facet["role"] is None for facet in facets)
