"""Resolve bound identity arguments without opening either repository or the assurance store."""

from collections.abc import Callable, Mapping
from pathlib import PurePath

from src.domain.artifact_id import canonical_reference_key, connection_id
from src.domain.operation_resource import (
    AssuranceResource,
    AssuranceStoreItem,
    ConfigurationResource,
    Deployment,
    RepositoryResource,
    RepositoryScope,
    ResourceReference,
)
from src.domain.repository.artifact_location import ArtifactKindName, artifact_kind

type Arguments = Mapping[str, object]
type Resolver = Callable[[Arguments], ResourceReference]


def _text(args: Arguments, *keys: str) -> str:
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value:
            return value
    raise ValueError(f"Expected an identity in {keys!r}")


def _scope(args: Arguments, default: RepositoryScope, parameter: str | None) -> RepositoryScope:
    value = args.get(parameter) if parameter else None
    if value is None:
        return default
    if parameter == "scope":
        # REST collection filters call the enterprise tier "global".
        return "enterprise" if value == "global" else "engagement" if value == "engagement" else "both"
    if value == "enterprise":
        return "enterprise"
    if value == "engagement":
        return "engagement"
    if value == "both" and parameter == "repo_scope":
        return "both"
    raise ValueError(f"Invalid repository selection {value!r}")


def repository(
    kind: ArtifactKindName | None = None,
    *identity: str,
    tier: RepositoryScope = "engagement",
    selection: str | None = None,
) -> Resolver:
    def resolve(args: Arguments) -> RepositoryResource:
        return RepositoryResource(
            _scope(args, tier, selection), kind, canonical_reference_key(_text(args, *identity)) if identity else None
        )

    return resolve


def rows(*, tier: RepositoryScope = "both", selection: str | None = None) -> Resolver:
    """A read answered from the index's rows, of whichever kinds: see `RepositoryResource.across_rows`."""

    def resolve(args: Arguments) -> RepositoryResource:
        return RepositoryResource(_scope(args, tier, selection), across_rows=True)

    return resolve


def configuration(family: str, *keys: str) -> Resolver:
    def resolve(args: Arguments) -> ConfigurationResource:
        return ConfigurationResource("engagement", family, tuple(_text(args, key) for key in keys))

    return resolve


def deployment(args: Arguments) -> Deployment:
    return Deployment()


def store(args: Arguments) -> AssuranceResource:
    return AssuranceResource()


def analysis(args: Arguments) -> AssuranceResource:
    return AssuranceResource(analysis_id=_text(args, "analysis_id"))


def analysis_or_store(args: Arguments) -> AssuranceResource:
    return analysis(args) if args.get("analysis_id") else store(args)


def node(args: Arguments) -> AssuranceResource:
    return AssuranceResource(node_id=_text(args, "node_id", "assurance_node_id"))


def participant(args: Arguments) -> AssuranceResource:
    return AssuranceResource(_text(args, "analysis_id"), _text(args, "node_id"))


def store_item(kind: str, *keys: str) -> Resolver:
    def resolve(args: Arguments) -> AssuranceStoreItem:
        return AssuranceStoreItem(kind, _text(args, *keys))

    return resolve


def connection(args: Arguments) -> RepositoryResource:
    identity = (
        _text(args, "connection_id")
        if "connection_id" in args
        else connection_id(_text(args, "source_entity"), _text(args, "target_entity"), _text(args, "connection_type"))
    )
    return RepositoryResource("engagement", "connection", canonical_reference_key(identity))


def group(args: Arguments) -> ConfigurationResource:
    slug = args.get("target")
    axis = _text(args, "kind")
    return ConfigurationResource("engagement", "group", (axis, slug) if isinstance(slug, str) else (axis,))


def snapshot_or_anchor(args: Arguments) -> AssuranceStoreItem:
    if args.get("snapshot_id"):
        return AssuranceStoreItem("snapshot", _text(args, "snapshot_id"))
    return AssuranceStoreItem("architecture-anchor", _text(args, "anchor_entity_id"))


def viewpoint_query(args: Arguments) -> ResourceReference:
    if args.get("action") == "execute":
        return rows(selection="repo_scope")(args)
    return ConfigurationResource(_scope(args, "both", "repo_scope"), "viewpoint")


def viewpoint_edit(args: Arguments) -> ConfigurationResource:
    definition = args.get("definition")
    slug = definition.get("slug") if isinstance(definition, Mapping) else args.get("slug")
    return ConfigurationResource("engagement", "viewpoint", (slug,) if isinstance(slug, str) else ())


def findings(args: Arguments) -> ResourceReference:
    anchor = args.get("assessed_entity_id")
    return AssuranceStoreItem("architecture-anchor", anchor) if isinstance(anchor, str) and anchor else store(args)


def reindex(args: Arguments) -> RepositoryResource:
    if args.get("scope") == "entity":
        return RepositoryResource("engagement", "entity", canonical_reference_key(_text(args, "short_id")))
    return RepositoryResource("engagement")


def rendered_diagram(args: Arguments) -> RepositoryResource:
    identifier = artifact_kind("diagram").file_identity(PurePath(_text(args, "filename")))
    return RepositoryResource("engagement", "diagram", canonical_reference_key(identifier))
