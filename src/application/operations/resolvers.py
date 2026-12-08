"""Resolve bound identity arguments without opening either repository or the assurance store."""

from collections.abc import Callable, Mapping
from pathlib import PurePath

from src.domain.artifact_id import canonical_reference_key, connection_id
from src.domain.operation_resource import (
    AssuranceResource,
    AssuranceStoreItem,
    ConfigurationResource,
    Deployment,
    EnterpriseReview,
    RepositoryResource,
    RepositoryScope,
    ResourceReference,
)
from src.domain.repository.artifact_location import ArtifactKindName, artifact_kind

type Arguments = Mapping[str, object]
type Resolver = Callable[[Arguments], ResourceReference]


def _text(args: Arguments, *keys: str) -> str:
    found = _given(args, *keys)
    if found is None:
        raise ValueError(f"Expected an identity in {keys!r}")
    return found


def _given(args: Arguments, *keys: str) -> str | None:
    """The first identity of `keys` the arguments carry, or None where they carry none.

    An operation whose arguments do not name its item is about every item it could name: the kind's
    collection, the store. That is the widest thing a call of it could be about, and what a tool listing
    decides it on — so a principal is listed a tool exactly where some call of it would be decided their way.
    """
    return next((value for key in keys if isinstance(value := args.get(key), str) and value), None)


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
        named = _given(args, *identity)
        return RepositoryResource(
            _scope(args, tier, selection), kind, canonical_reference_key(named) if named is not None else None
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


def enterprise_review(args: Arguments) -> EnterpriseReview:
    return EnterpriseReview()


def store(args: Arguments) -> AssuranceResource:
    return AssuranceResource()


# An assurance operation that names no item is about the store as a whole, never the engagement repository,
# which a principal with no clearance may read.


def analysis(args: Arguments) -> AssuranceResource:
    return AssuranceResource(analysis_id=_given(args, "analysis_id"))


def node(args: Arguments) -> AssuranceResource:
    return AssuranceResource(node_id=_given(args, "node_id", "assurance_node_id"))


def participant(args: Arguments) -> AssuranceResource:
    return AssuranceResource(_given(args, "analysis_id"), _given(args, "node_id"))


def store_item(kind: str, *keys: str) -> Resolver:
    def resolve(args: Arguments) -> AssuranceStoreItem | AssuranceResource:
        identifier = _given(args, *keys)
        return AssuranceStoreItem(kind, identifier) if identifier is not None else AssuranceResource()

    return resolve


def connection(args: Arguments) -> RepositoryResource:
    ends = (_given(args, "source_entity"), _given(args, "target_entity"), _given(args, "connection_type"))
    match (_given(args, "connection_id"), ends):
        case (str() as identity, _):
            return RepositoryResource("engagement", "connection", canonical_reference_key(identity))
        case (None, (str() as source, str() as target, str() as kind)):
            identity = connection_id(source, target, kind)
            return RepositoryResource("engagement", "connection", canonical_reference_key(identity))
        case _:
            return RepositoryResource("engagement", "connection")


def group(args: Arguments) -> ConfigurationResource:
    slug = args.get("target")
    axis = _text(args, "kind")
    return ConfigurationResource("engagement", "group", (axis, slug) if isinstance(slug, str) else (axis,))


def snapshot_or_anchor(args: Arguments) -> AssuranceStoreItem | AssuranceResource:
    if args.get("snapshot_id"):
        return AssuranceStoreItem("snapshot", _text(args, "snapshot_id"))
    anchor = _given(args, "anchor_entity_id")
    return AssuranceStoreItem("architecture-anchor", anchor) if anchor is not None else AssuranceResource()


def viewpoint_query(args: Arguments) -> ResourceReference:
    if args.get("action") == "execute":
        return rows(selection="repo_scope")(args)
    return ConfigurationResource(_scope(args, "both", "repo_scope"), "viewpoint")


def viewpoint_edit(args: Arguments) -> ConfigurationResource:
    definition = args.get("definition")
    slug = definition.get("slug") if isinstance(definition, Mapping) else args.get("slug")
    return ConfigurationResource("engagement", "viewpoint", (slug,) if isinstance(slug, str) else ())


findings: Resolver = store_item("architecture-anchor", "assessed_entity_id")


def reindex(args: Arguments) -> RepositoryResource:
    if args.get("scope") == "entity":
        return RepositoryResource("engagement", "entity", canonical_reference_key(_text(args, "short_id")))
    return RepositoryResource("engagement")


def rendered_diagram(args: Arguments) -> RepositoryResource:
    identifier = artifact_kind("diagram").file_identity(PurePath(_text(args, "filename")))
    return RepositoryResource("engagement", "diagram", canonical_reference_key(identifier))
