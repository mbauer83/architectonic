"""A viewpoint application a diagram write states: read through the verifier's grammar, and refused where
its styled output must not be persisted.

Create applies one on every write that names it; edit only where the caller states one, because an
application already stored is the verifier's concern, not the write's.
"""

from __future__ import annotations

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.viewpoints.viewpoint_application_parsing import normalize_viewpoint_frontmatter


def applied_viewpoint(stated: object, *, artifact_id: str, verifier: ArtifactVerifier) -> dict | None:
    """*stated* as the diagram's `viewpoint` frontmatter, normalised through the same parse/serialize
    grammar the verifier reads back; raises ValueError for a signal-sourced viewpoint."""
    application = normalize_viewpoint_frontmatter(stated, target_kind="diagram", target_id=artifact_id)
    refuse_signal_viewpoint_persistence(application, verifier)
    return application


def refuse_signal_viewpoint_persistence(viewpoint_fm: dict | None, verifier: ArtifactVerifier) -> None:
    """Signal-styled output is classification-bearing and ephemeral: a viewpoint
    that DECLARES a security-signal source may never be applied to a
    git-persisted diagram (refusal is semantic, not value-dependent). The
    stamped export endpoint is the sanctioned way to take styled output out."""
    if not viewpoint_fm:
        return
    slug = str(viewpoint_fm.get("slug") or "")
    if not slug:
        return
    from src.domain.viewpoints.viewpoint_derived_attribute_deferral import declares_signal_source  # noqa: PLC0415

    catalog = getattr(getattr(verifier, "_runtime_catalogs", None), "viewpoints", None)
    definition = catalog.get(slug) if catalog is not None else None
    if definition is not None and declares_signal_source(definition):
        raise ValueError(
            f"viewpoint '{slug}' declares a security-signal source; its styled output is "
            "classification-bearing and must not be persisted into a git-tracked diagram — "
            "use the ephemeral render and the stamped export instead"
        )
