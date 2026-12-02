"""Which element a security-signal anchor id names: one identity for a promoted element.

Promotion moves an element to the enterprise repository under its original id and leaves its engagement a proxy
with an id of its own. An anchor may be named by either, and the signal stores key by the id they are given, so
the proxy's id and the original's would hold two postures for one element. The anchor is the element the model
describes (`AnchorReader.describe_anchor`), which for a proxy is the enterprise element it stands for.
"""

from __future__ import annotations

from src.application.security_signals.ports import AnchorReader
from src.domain.assurance.security_signal_snapshot import anchor_key


def anchored_element(entity_id: str, reader: AnchorReader) -> str:
    """The id a per-anchor signal read or write uses for `entity_id`: the element the model describes where that
    is another element (a proxy's), else `entity_id` in the form it was given.

    The given form is kept for an ordinary id because VEX revisions are recorded under the id as given; only a
    proxy's id changes, to the element it stands for. An id the model does not know is kept: a snapshot stored
    under it is still the caller's to read or delete.
    """
    described = reader.describe_anchor(entity_id)
    if described is None or anchor_key(described.entity_id) == anchor_key(entity_id):
        return entity_id
    return described.entity_id
