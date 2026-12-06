"""Response contract for the assurance store's structural verification, with the references it reports.

Its own module because ``assurance_queries`` and ``assurance_nodes`` are at the module-size limit, and
because the verification answers two things: findings about the assurance graph, and the references from
that graph into the architecture model which no longer resolve. Both are computed over what this reader
may see (``AssuranceExposurePolicy``).
"""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.assurance_nodes import AssuranceArchRefRecord
from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class AssuranceVerificationIssue(Closed):
    """One finding from the structural checks, in the form ``AssuranceIssue`` serialises to.

    ``witness`` and ``subject_name`` are always present, empty where the finding's source cannot supply
    them — the producer says why: a reader must not have to tell "nothing to show" from "this response
    predates the field".
    """

    severity: Literal["error", "warning", "info"]
    code: str
    #: The key of this finding's message in the page's ``messages``: one sentence per rule, stated once.
    message_key: str
    #: The assurance node the finding is about; empty when the subject is the store itself.
    node_id: str
    #: The facts the finding rests on, so a claim about the graph is checkable rather than asserted.
    witness: list[str]
    #: The subject's reader-facing name; empty when the architecture model cannot name it.
    subject_name: str


class AssuranceProxiedArchRef(AssuranceArchRefRecord):
    """A reference that resolves, but to a promoted element's proxy rather than the element itself."""

    #: The enterprise element the proxy stands for: the id a reference made now records.
    enterprise_id: str


class AssuranceArchitectureReferences(Closed):
    """The references from visible assurance nodes into the architecture model that need attention.

    ``dangling_refs`` name an artifact that no longer exists: re-target them to the element that replaced
    it, or remove them. ``proxied_refs`` resolve through a promoted element's proxy. Only the references of
    nodes the reader may see are checked or counted, since a reference names its node.
    """

    store: Literal["locked", "unlocked"]
    checked: int
    dangling: int
    dangling_refs: list[AssuranceArchRefRecord]
    proxied: int
    proxied_refs: list[AssuranceProxiedArchRef]


class AssuranceVerifyResponse(PageEnvelope):
    """One page of the structural verification, as far as this reader may see.

    Every field describes the *visible* subgraph. The issues are filtered by exposure first and the
    counts and ``valid`` are then derived from what survived, so the response cannot disclose through a
    number what it withheld from the list, nor claim ``valid: false`` with no visible error to point at.
    ``visibility_limited`` is how a reader knows the answer is partial. ``valid`` and the counts describe
    every visible finding, not the page; ``total`` counts the findings the pages walk.
    """

    #: No visible error. Under a ceiling this is "nothing wrong that you may see", which is why it
    #: never travels without ``visibility_limited``.
    valid: bool
    error_count: int
    warning_count: int
    info_count: int
    items: list[AssuranceVerificationIssue]
    #: Each message key the page's findings use, and its sentence.
    messages: dict[str, str]
    #: True when the reader's ceiling is below the store's maximum, so something may be withheld.
    visibility_limited: bool
    #: The references of the visible nodes that dangle or name a proxy; null when no architecture model is
    #: loaded beside the store, so nothing could be looked up. The same on every page.
    architecture_references: AssuranceArchitectureReferences | None
