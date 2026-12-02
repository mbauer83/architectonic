"""Reads the architecture model to describe a prospective signal anchor.

The adapter behind the ``AnchorReader`` port. The dependency runs assurance →
architecture, which is the direction the codebase already establishes: assurance
reads and references architecture through ports (``ArchitectureEntityCreator`` in
model-and-bind, the one-way arch references); architecture never depends on
assurance.

Resolution goes through the index's own canonical-id handling, so either anchor id
form resolves — the same normalization ``anchor_key`` applies on the storage side.
The index spans BOTH repositories where an enterprise repo is configured, so an
anchor promoted to enterprise still resolves.

A promoted element has one identity, its original (enterprise) id: the proxy its
engagement holds for it describes the enterprise element it stands for, so a
snapshot anchored by the proxy id is the element's own. What a proxy stands for is
read by its one owner, `modeling.enterprise_reference`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from src.application.modeling.enterprise_reference import (
    EntityLookup,
    ReferenceListing,
    proxied_target,
    proxied_targets,
)
from src.application.security_signals.anchor_element import anchored_element
from src.domain.assurance.security_signal_snapshot import AnchorDescriptor, anchor_key


class AnchorModel(EntityLookup, ReferenceListing, Protocol):
    """The two reads of the model an anchor needs: the entity an id names, and the proxies it holds."""


class IndexAnchorReader:
    """Describes anchors from an artifact index."""

    def __init__(self, index: AnchorModel) -> None:
        self._index = index

    def proxies_of(self, entity_id: str) -> list[str]:
        """The proxies standing for the element `entity_id` names, by their own ids."""
        key = anchor_key(entity_id)
        return sorted(proxy for proxy, element in proxied_targets(self._index).items() if anchor_key(element) == key)

    def describe_anchor(self, entity_id: str) -> AnchorDescriptor | None:
        named = self._index.get_entity(entity_id)
        target = proxied_target(named)
        entity = named if target is None else self._index.get_entity(target)
        if entity is None:
            return None
        return AnchorDescriptor(
            entity_id=str(entity.artifact_id),
            artifact_type=str(entity.artifact_type),
            specialization=str(getattr(entity, "specialization", "") or ""),
        )


class UnavailableAnchorReader:
    """Used when no architecture index can be resolved.

    Reports every anchor as unknown, so an ingest FAILS rather than silently
    skipping validation. Degrading to "allow everything" when the model cannot be
    consulted would make the check advisory exactly when it is least verifiable.
    """

    def describe_anchor(self, entity_id: str) -> AnchorDescriptor | None:
        return None

    def proxies_of(self, entity_id: str) -> list[str]:
        return []


def signal_anchor(entity_id: str) -> str:
    """The anchor a per-anchor signal request addresses: `entity_id`, or the element its proxy stands for
    (`anchored_element`), read in the model this process serves."""
    return anchored_element(entity_id, anchor_reader_for())


def element_proxies(entity_id: str) -> list[str]:
    """The proxies standing for the element `entity_id` names, in the model this process serves: the other ids a
    record about the element may have been kept under before an anchor was read as its element (`signal_anchor`)."""
    return anchor_reader_for().proxies_of(entity_id)


def _served_model() -> AnchorModel | None:
    """The model the current unit of work is about, as the system reads it; None where nothing is served.

    Imported defensively, as `architecture_basis` does: the assurance servers are startable without the GUI."""
    try:
        from src.infrastructure.rest.routers import state  # noqa: PLC0415
    except ImportError:
        return None
    return state.whole_repo()


def anchor_reader_for(repo_root: Path | None = None) -> IndexAnchorReader | UnavailableAnchorReader:
    """Build the reader for the repository this process is serving.

    **The engagement the work is about, where one is served.** A backend serving several
    engagements serves each over its own repository, and a proxy is its engagement's: the
    model asked is the one the request addressed, as every other read of "the repository"
    asks it. The resolution below is for work with nothing served — a script, or an MCP
    server run standalone.

    Prefers the combined engagement+enterprise index, matching what every other
    read surface resolves against.

    **Which repository, resolved the way the server resolved it.** This used to ask
    `resolve_workspace_repo_roots(Path.cwd())` and nothing else — so the *configured*
    roots were ignored, and the model consulted was whatever workspace happened to lie
    at or above the working directory. `--repo-root` and `ARCH_REPO_ROOT` exist exactly
    so the roots need not be relative to cwd, and they are the only seams a container
    has; this reader honoured neither.

    A deployment that runs from its workspace was unaffected, which is why it went
    unnoticed: `WORKDIR /app` plus the entrypoint's default `/app/arch-workspace.yaml`
    puts a marker at cwd. It bit two configurations, and they failed differently.

    *Roots configured, no workspace config* — a mode `docker/entrypoint.sh` supports
    explicitly ("relying on ARCH_REPO_ROOT/ARCH_ENTERPRISE_ROOT"). Nothing at or above
    cwd, so `resolve_workspace_repo_roots` answered None and `UnavailableAnchorReader`
    reported every anchor unknown — deliberately, so an ingest fails rather than
    skipping validation. Every ingest refused, naming entities that plainly existed.

    *cwd holding a different workspace* — the worse one, and the one that surfaced
    this. A fixture backend served `/tmp/arch-fixture-…` while its cwd was the source
    tree, which does have a marker: so the check resolved successfully against the
    **developer's** model and refused an entity belonging to the repository it was
    serving. Not a failure to resolve, but a resolution of the wrong model.

    `resolve_server_roots` is asked rather than the environment being read here,
    because it is where the precedence — explicit argument, then environment, then
    arch-init state — is already defined, and a second copy of a precedence rule is a
    second thing to drift. Its answer is what `arch-backend` served, so the anchors
    this validates against are the entities that backend would return.

    cwd-based discovery stays as the last resort: a developer running from inside a
    workspace with nothing configured still gets the workspace they are standing in.
    """
    from src.config.workspace_paths import resolve_workspace_repo_roots  # noqa: PLC0415
    from src.infrastructure.artifact_index import (  # noqa: PLC0415
        combined_artifact_index,
        shared_artifact_index,
    )
    from src.infrastructure.backend.server_roots import resolve_server_roots  # noqa: PLC0415

    served = _served_model() if repo_root is None else None
    if served is not None:
        return IndexAnchorReader(served)
    configured_engagement, configured_enterprise = resolve_server_roots(
        str(repo_root) if repo_root is not None else None, None
    )
    if configured_engagement is not None:
        if configured_enterprise is not None:
            return IndexAnchorReader(
                combined_artifact_index(configured_engagement, configured_enterprise)
            )
        return IndexAnchorReader(shared_artifact_index(configured_engagement))

    roots = resolve_workspace_repo_roots(repo_root or Path.cwd())
    if roots is None:
        if repo_root is None:
            return UnavailableAnchorReader()
        return IndexAnchorReader(shared_artifact_index(repo_root))
    engagement, enterprise = roots
    return IndexAnchorReader(combined_artifact_index(engagement, enterprise))
