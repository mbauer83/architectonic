"""PocketBase REST persistence for the architecture cross-references of assurance nodes.

Split from `_pocketbase_store` as a mixin, as the grouping and analysis collections are. Expects the host
store to expose `_require_unlocked()` returning an HTTP client and `_filter(**bindings)` building a
parameterized filter.
"""

from __future__ import annotations

from typing import Any

from src.domain.assurance.arch_ref_identity import refs_to_retarget
from src.domain.clock import utc_now_iso
from src.infrastructure.assurance._edge_records import as_arch_ref_records


class RestArchRefMixin:
    """Architecture cross-references in their PocketBase collection."""

    def _require_unlocked(self) -> Any:
        raise NotImplementedError("provided by the host store")

    def _filter(self, **bindings: str) -> dict[str, str]:
        raise NotImplementedError("provided by the host store")

    def _ref_url(self) -> str:
        return "/api/collections/arch_refs/records"

    def register_arch_ref(self, assurance_node_id: str, arch_artifact_id: str, ref_type: str) -> None:
        client = self._require_unlocked()
        existing = self._raw_arch_refs(
            assurance_node_id=assurance_node_id, arch_artifact_id=arch_artifact_id
        )
        if any(r.get("ref_type") == ref_type for r in existing):
            return
        payload = {
            "assurance_node_id": assurance_node_id,
            "arch_artifact_id": arch_artifact_id,
            "ref_type": ref_type,
            "resolved_at": "",
        }
        client.post(self._ref_url(), json=payload).raise_for_status()

    def mark_arch_ref_resolved(self, assurance_node_id: str, arch_artifact_id: str, ref_type: str) -> None:
        client = self._require_unlocked()
        refs = self._raw_arch_refs(
            assurance_node_id=assurance_node_id, arch_artifact_id=arch_artifact_id
        )
        for ref in refs:
            if ref.get("ref_type") == ref_type:
                pb_id = str(ref["id"])
                client.patch(
                    f"{self._ref_url()}/{pb_id}",
                    json={"resolved_at": utc_now_iso()},
                ).raise_for_status()
                return

    def remove_arch_ref(self, assurance_node_id: str, arch_artifact_id: str, ref_type: str) -> None:
        client = self._require_unlocked()
        refs = self._raw_arch_refs(assurance_node_id=assurance_node_id, arch_artifact_id=arch_artifact_id)
        for ref in refs:
            if ref.get("ref_type") == ref_type:
                client.delete(f"{self._ref_url()}/{str(ref['id'])}").raise_for_status()

    def retarget_arch_refs(self, *, new_arch_artifact_id: str) -> int:
        """Patch every ref naming this artifact under an older slug; `resolved_at` is left as it is."""
        client = self._require_unlocked()
        moved = 0
        for ref in refs_to_retarget(self._raw_arch_refs(), new_arch_artifact_id=new_arch_artifact_id):
            client.patch(
                f"{self._ref_url()}/{str(ref['id'])}",
                json={"arch_artifact_id": new_arch_artifact_id},
            ).raise_for_status()
            moved += 1
        return moved

    def _raw_arch_refs(
        self,
        *,
        assurance_node_id: str | None = None,
        arch_artifact_id: str | None = None,
    ) -> list[dict[str, object]]:
        """PocketBase's own reference records, row id included — for this adapter's use only.

        ``mark_arch_ref_resolved`` PATCHes a reference at its collection row id, and
        ``register_arch_ref`` checks for an existing one before writing. Neither is a caller of the
        port, and the canonical record deliberately carries no backend key.
        """
        client = self._require_unlocked()
        bindings: dict[str, str] = {}
        if assurance_node_id:
            bindings["assurance_node_id"] = assurance_node_id
        if arch_artifact_id:
            bindings["arch_artifact_id"] = arch_artifact_id
        params: dict[str, str | int] = {"perPage": 500}
        params.update(self._filter(**bindings))
        resp = client.get(self._ref_url(), params=params)
        resp.raise_for_status()
        items: list[dict[str, object]] = resp.json().get("items", [])
        return items

    def list_arch_refs(
        self,
        *,
        assurance_node_id: str | None = None,
        arch_artifact_id: str | None = None,
    ) -> list[dict[str, object]]:
        return as_arch_ref_records(
            self._raw_arch_refs(
                assurance_node_id=assurance_node_id, arch_artifact_id=arch_artifact_id
            )
        )
