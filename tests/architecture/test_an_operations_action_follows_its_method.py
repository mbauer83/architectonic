"""What an operation is decided as follows from its HTTP method, unless a reviewed register says otherwise.

An operation's action group — read, write or administer — is declared in the operation catalog, and a
declaration can be wrong. A changing operation declared `read` would be open to every reader. The method
is a structural fact nobody has to remember to state, so it is the default:

* `GET` reads (or administers); it is never decided as a write, and never changes anything;
* every other method writes (or administers), unless the operation is in the register of write-shaped
  operations that change nothing — a preview, a plan, a query sent as a body. Entering that register is
  the reviewed act; declaring `read` beside a `POST` is not enough by itself.
"""

from __future__ import annotations

from src.infrastructure.rest.route_policy import BY_KEY
from src.infrastructure.rest.routers.rest_mutation_manifest import (
    NON_MUTATING_ASSURANCE_REST_OPERATIONS,
    NON_MUTATING_REST_OPERATIONS,
)


def test_a_get_is_never_decided_as_a_write_and_declares_no_mutation() -> None:
    wrong = sorted(
        row.operation_id for (method, _), row in BY_KEY.items()
        if method == "GET" and (row.operation.action == "write" or row.mutation_domain != "none")
    )

    assert wrong == []


def test_any_other_method_is_decided_as_a_write_unless_registered_as_changing_nothing() -> None:
    registered = NON_MUTATING_REST_OPERATIONS | NON_MUTATING_ASSURANCE_REST_OPERATIONS
    read_by_declaration_alone = sorted(
        row.operation_id for (method, _), row in BY_KEY.items()
        if method != "GET" and row.operation.action == "read" and row.operation_id not in registered
    )

    assert read_by_declaration_alone == []


def test_the_assurance_exceptions_are_still_served_and_still_reads() -> None:
    """An entry that became a write, or left the surface, has to leave."""
    served = {row.operation_id: row for row in BY_KEY.values()}
    stale = sorted(
        operation_id for operation_id in NON_MUTATING_ASSURANCE_REST_OPERATIONS
        if operation_id not in served or served[operation_id].operation.action != "read"
    )

    assert stale == []
