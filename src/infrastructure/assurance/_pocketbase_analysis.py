"""PocketBase REST persistence for the assurance analysis aggregate.

Free functions over an authenticated PocketBase client; the store adapter
delegates its analysis CRUD here to stay focused and within the size budget.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from typing import TYPE_CHECKING, Any

from src.domain.assurance.classification import TLP_CLEAR
from src.infrastructure.assurance._analysis_records import (
    apply_analysis_update,
    as_analysis_record,
    new_analysis_record,
)
from src.infrastructure.assurance._grouping_records import GROUPS_COLLECTION

FilterFn = Callable[..., dict[str, str]]

#: Collection holding the analysis records. Named here rather than spelled at each use site,
#: because filing (`_pocketbase_grouping`) has to reach the same records to unfile them.
ANALYSES_COLLECTION = "assurance_analyses"


def create(
    client: Any,
    url: str,
    name: str,
    method: str,
    architecture_anchor_id: str = "",
    *,
    tlp: str,
    status: str,
    engagement: str | None = None,
) -> str:
    rec = new_analysis_record(name, method, architecture_anchor_id, tlp=tlp, status=status, engagement=engagement)
    # PocketBase text fields hold no null: an analysis without an engagement is stored with an empty one.
    client.post(url, json={**rec, "engagement": engagement or ""}).raise_for_status()
    return str(rec["analysis_id"])


def get_raw(client: Any, url: str, filter_fn: FilterFn, analysis_id: str) -> dict[str, object] | None:
    """The PocketBase record as PocketBase returns it — collection metadata included.

    For this backend's own use only. ``id`` is the collection's row identity, and the ``PATCH``/
    ``DELETE`` URLs are addressed by it, so update and delete need the unprojected record. Nothing
    outside this module and its grouping sibling may read it: it is a key in one store, not an
    identity in this system.
    """
    resp = client.get(url, params=filter_fn(analysis_id=analysis_id))
    resp.raise_for_status()
    items = resp.json().get("items", [])
    return items[0] if items else None


def list_raw(
    client: Any,
    url: str,
    filter_fn: FilterFn,
    *,
    method: str | None,
    status: str | None,
) -> list[dict[str, object]]:
    """Every matching PocketBase record, unprojected. Same caveat as :func:`get_raw`."""
    bindings: dict[str, str] = {}
    if method:
        bindings["method"] = method
    if status:
        bindings["status"] = status
    params: dict[str, str | int] = {"perPage": 500}
    params.update(filter_fn(**bindings))
    resp = client.get(url, params=params)
    resp.raise_for_status()
    items: list[dict[str, object]] = resp.json().get("items", [])
    return items


def get(client: Any, url: str, filter_fn: FilterFn, analysis_id: str) -> dict[str, object] | None:
    record = get_raw(client, url, filter_fn, analysis_id)
    return None if record is None else as_analysis_record(record)


def list_analyses(
    client: Any,
    url: str,
    filter_fn: FilterFn,
    *,
    method: str | None,
    status: str | None,
) -> list[dict[str, object]]:
    return [
        as_analysis_record(record)
        for record in list_raw(client, url, filter_fn, method=method, status=status)
    ]


def update(client: Any, url: str, record_id: str, attrs: dict[str, object]) -> None:
    payload = apply_analysis_update({}, attrs)
    client.patch(f"{url}/{record_id}", json=payload).raise_for_status()


def delete(client: Any, url: str, record_id: str) -> None:
    client.delete(f"{url}/{record_id}").raise_for_status()


class RestAnalysisStoreMixin:
    """Shared analysis CRUD for PocketBase-style REST assurance stores.

    The host store provides ``_require_unlocked`` (returning the client),
    ``_analysis_url`` and ``_filter``.

    It must also mix in ``RestGroupingStoreMixin``: deleting an analysis has to sweep the
    participation records naming it, and that mixin owns the member collection's URL and filters.
    """

    def _require_unlocked(self) -> Any: ...
    def _analysis_url(self) -> str:
        raise NotImplementedError

    def _node_url(self) -> str:
        raise NotImplementedError

    def _edge_url(self) -> str:
        raise NotImplementedError

    def assign_unassigned(self, engagement: str, *, only: Collection[str] | None = None) -> int:
        client = self._require_unlocked()
        assigned = 0
        for url, key in ((f"/api/collections/{GROUPS_COLLECTION}/records", "group_id"),
                         (self._analysis_url(), "analysis_id"), (self._node_url(), "node_id"),
                         (self._edge_url(), "edge_id")):
            unassigned: list[dict[str, object]] = []
            page = 1
            while True:  # read every page first: patching moves a record out of the filter being paged
                resp = client.get(url, params={**self._filter(engagement=""), "perPage": 500, "page": page})
                resp.raise_for_status()
                items: list[dict[str, object]] = resp.json().get("items", [])
                if not items:
                    break
                unassigned.extend(items)
                page += 1
            for item in unassigned:
                if only is None or str(item.get(key)) in only:
                    client.patch(f"{url}/{item['id']}", json={"engagement": engagement}).raise_for_status()
                    assigned += 1
        return assigned

    def _filter(self, **bindings: str) -> dict[str, str]:
        raise NotImplementedError

    if TYPE_CHECKING:
        # Implemented by the grouping mixin, which sits *after* this one in the host's MRO — so the
        # declaration is type-checking-only. A runtime stub here would shadow the real
        # implementation and silently sweep nothing, which is the bug this method exists to fix.
        def remove_all_analysis_members_of_analysis(self, analysis_id: str) -> None: ...

    def create_analysis(
        self,
        name: str,
        method: str,
        architecture_anchor_id: str = "",
        *,
        tlp: str = TLP_CLEAR,
        status: str = "draft",
        engagement: str | None = None,
    ) -> str:
        return create(
            self._require_unlocked(), self._analysis_url(),
            name, method, architecture_anchor_id, tlp=tlp, status=status, engagement=engagement,
        )

    def get_analysis(self, analysis_id: str) -> dict[str, object] | None:
        return get(self._require_unlocked(), self._analysis_url(), self._filter, analysis_id)

    def list_analyses(
        self,
        *,
        method: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, object]]:
        return list_analyses(
            self._require_unlocked(), self._analysis_url(), self._filter,
            method=method, status=status,
        )

    def update_analysis(self, analysis_id: str, **attrs: object) -> None:
        client = self._require_unlocked()
        # ``get_raw``, not ``get_analysis``: the PATCH URL is addressed by PocketBase's own row id,
        # which the canonical record deliberately does not carry.
        existing = get_raw(client, self._analysis_url(), self._filter, analysis_id)
        if existing is None:
            raise RuntimeError(f"Analysis not found: {analysis_id}")
        update(client, self._analysis_url(), str(existing["id"]), attrs)

    def delete_analysis(self, analysis_id: str) -> None:
        """Delete the analysis record and the participation rows naming it.

        Participation first: interrupted after the analysis record is gone, a retry could not find
        the analysis to know which rows to sweep. This backend has no cascade, so the sweep is the
        whole mechanism. The nodes and their provenance are untouched.
        """
        client = self._require_unlocked()
        existing = get_raw(client, self._analysis_url(), self._filter, analysis_id)
        if existing is None:
            return
        self.remove_all_analysis_members_of_analysis(analysis_id)
        delete(client, self._analysis_url(), str(existing["id"]))
