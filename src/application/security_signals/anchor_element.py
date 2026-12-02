"""Which element a security-signal anchor id names: one identity for a promoted element.

Promotion moves an element to the enterprise repository under its original id and leaves its engagement a proxy
with an id of its own. An anchor may be named by either, and the signal stores key by the id they are given, so
the proxy's id and the original's would hold two postures for one element. The anchor is the element the model
describes (`AnchorReader.describe_anchor`), which for a proxy is the enterprise element it stands for, and it is
keyed by that element's stable id whichever spelling of it was given.
"""

from __future__ import annotations

from src.application.security_signals.ports import AnchorReader
from src.domain.assurance.security_signal_snapshot import anchor_key


def anchored_element(entity_id: str, reader: AnchorReader) -> str:
    """The key a per-anchor signal read or write uses for `entity_id`: the stable key (`anchor_key`) of the element
    the model describes where that is another element (a proxy's), else of `entity_id`.

    One element is one key in every spelling: a snapshot ingested by the short id and a VEX revision recorded by the
    full id (as the GUI records one) name the same anchor. An id the model does not know is keyed as given: a
    snapshot stored under it is still the caller's to read or delete.
    """
    described = reader.describe_anchor(entity_id)
    return anchor_key(entity_id if described is None else described.entity_id)
