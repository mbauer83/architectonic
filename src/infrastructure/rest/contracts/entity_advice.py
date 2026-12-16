"""Response contracts for the advice about one element, as the entity reads serve it.

The findings here are typed where ``VerificationIssueResponse`` is open: an element's advice is raised
by two rules of the core verifier only (``advice_report.element_advice``), both through
``advice_issue``, so what their ``details`` hold is known and is declared. A derived relationship's
advice (A127) carries that relationship as data — its type, its other end, and what it stands for as
steps — so a client says it in its own words instead of reading the prose ``message`` back.

The findings and their kinds are served by the entity read and by the promotion dry run alike, and the
dry run states its nulls, so they keep the permissive wire default (``Closed``): an unset optional may
arrive absent or null. Only what the entity read alone serves omits its nulls.
"""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.wire_nulls import NullsOmitted
from src.infrastructure.rest.contracts.wire_shape import Closed


class AdviceKindReading(Closed):
    """One kind of open advice on the element: its code, how many findings, and the line that says so."""

    code: str
    count: int
    title: str
    #: The count in a plain sentence, from the advice catalogue — "3 relationships stand for chains of
    #: direct ones".
    summary: str


class AdviceRouteStep(Closed):
    """One relationship of a route, walked from the element towards the relationship's other end."""

    connection_type: str
    #: The element type the step arrives at.
    reaches: str
    #: False where the route walks this relationship against its own direction.
    forward: bool


class AdviceOtherEnd(Closed):
    """The element at the far end of the relationship the advice is about."""

    artifact_id: str
    name: str


class DerivedRelationshipReading(Closed):
    """A stored derived relationship, as data: what it is, where it leads, and what it stands for."""

    connection_type: str
    other_end: AdviceOtherEnd
    #: True where the model also holds one of the routes; ``routes`` is then that route alone.
    held: bool
    #: Each route a chain of steps from the element to the other end, shortest first.
    routes: list[list[AdviceRouteStep]]


class AdviceFindingDetails(Closed):
    """What an advice finding records about the element it is about."""

    artifact_id: str
    #: The element's name, so a list of advice about several elements — a promotion's — says which each is about.
    name: str
    status: str
    parts: list[str]
    relationship: DerivedRelationshipReading | None = None


class AdviceFinding(Closed):
    """One open advice on the element. ``message`` is the rule's prose, as MCP and the verifier say it."""

    severity: Literal["advice"]
    code: str
    message: str
    location: str | None = None
    details: AdviceFindingDetails


class AcceptedAdviceReading(NullsOmitted):
    """An advice the element acknowledged: its code, what the code is about, and the stated reason."""

    code: str
    title: str
    reason: str


class EntityAdvice(NullsOmitted):
    """The advice about one element: what is open, and what it has acknowledged.

    How prominently ``open`` is shown follows the element's ``status`` — a marker on a draft, listed
    with its reason on an active element. Neither blocks anything. ``kinds`` summarises ``open`` one
    line per code, in the order the codes were first raised, so a reader sees the kinds before the items.
    """

    #: How ``open`` is shown, decided by the server from the element's status: ``marker`` — a small
    #: mark and a count, no banner — or ``listed``, each with its reason.
    presentation: Literal["marker", "listed"]
    kinds: list[AdviceKindReading]
    open: list[AdviceFinding]
    accepted: list[AcceptedAdviceReading]
