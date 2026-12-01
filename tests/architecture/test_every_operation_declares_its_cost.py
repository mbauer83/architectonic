"""Every operation declares what a call costs, once, in the operation catalog, and the REST rows agree with it.

Old behaviour: the request limits read "heavy" from the REST manifest row (`timeout_class == "derived-graph"`),
so the operations served only on MCP — viewpoint queries, verification, the witness chain, the assurance
completeness checks — were never heavy, whatever they cost. The cost is now the catalog's (`Operation.cost`),
read by the limiter for REST and MCP alike; a row's timeout class is the client's concern and must say the
same thing, so the two cannot drift into two truths.
"""

from __future__ import annotations

import pytest

from src.application.operations import CATALOG
from src.application.operations.entry import Operation, named_tool
from src.application.operations.resolvers import deployment
from src.infrastructure.rest.rate_limits import demand_of_operation
from src.infrastructure.rest.route_policy import BY_OPERATION, ROUTE_POLICY


def test_an_operation_cannot_be_made_without_a_cost() -> None:
    with pytest.raises(TypeError, match="cost"):
        Operation("costless", "read", deployment)  # type: ignore[call-arg]
    with pytest.raises(TypeError, match="cost"):
        named_tool("costless", "read", deployment)  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="invalid cost"):
        Operation("costly", "read", deployment, cost="expensive")  # type: ignore[arg-type]


def test_every_operation_in_the_catalog_states_light_or_heavy() -> None:
    assert {operation.cost for operation in CATALOG.by_id.values()} == {"light", "heavy"}


def test_a_rest_row_has_the_long_timeout_exactly_when_its_operation_is_heavy() -> None:
    disagreeing = sorted(
        f"{row.operation_id}: cost {row.operation.cost}, timeout class {row.timeout_class}"
        for row in ROUTE_POLICY
        if (row.operation.cost == "heavy") != (row.timeout_class == "derived-graph")
    )
    assert disagreeing == []


def test_the_limiter_holds_an_operation_served_only_on_mcp_to_its_declared_cost() -> None:
    mcp_only = [operation for operation in CATALOG.by_id.values() if operation.operation_id not in BY_OPERATION]
    assert mcp_only, "the catalog carries operations no REST row serves"
    assert {o.operation_id for o in mcp_only if demand_of_operation(o).heavy} == {
        o.operation_id for o in mcp_only if o.cost == "heavy"
    }
    assert any(o.cost == "heavy" for o in mcp_only)
