"""How principals, actions and resources are named to the policy engine — one model, defined once.

Policies are written against these names, the schema is generated from them, and every request and every
grid cell is expressed in them. The hierarchy is

    Deployment ⊇ Repository ⊇ Space ⊇ Collection        Deployment ⊇ AssuranceStore ⊇ Analysis
                                                        Deployment ⊇ EnterpriseReview
    Space (the deployment's) ⊇ Space (its part of one repository)
                 Repository ⊇ Configuration
                 Repository ⊇ AttributeProfile

A `Collection` is a kind of artifact — and, where known, a type — within a space or a repository: the unit
the scope mask is computed over, and the only resource whose attributes a policy may condition on. An
individual artifact is decided as the collection it belongs to.

A request that names both tiers is decided on the engagement repository; what it then shows of the
enterprise baseline is the read scope's to narrow.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal, TypedDict

from src.domain.assurance.classification import TLP_ALIASES, TLP_ORDER
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import PrincipalId
from src.domain.operation_resource import (
    AssuranceResource,
    AssuranceStoreItem,
    ConfigurationResource,
    Deployment,
    EnterpriseReview,
    RepositoryResource,
    ResourceReference,
)

USER: Final = "User"
GROUP: Final = "Group"
DEPLOYMENT: Final = "Deployment"
REPOSITORY: Final = "Repository"
SPACE: Final = "Space"
COLLECTION: Final = "Collection"
CONFIGURATION: Final = "Configuration"
#: A named set of attributes an entity type carries. A resource of its own, so that who may edit a
#: profile, and later who may see its values, can be said in a policy without a change of schema. Nothing
#: is decided on it yet: no operation addresses a profile.
ATTRIBUTE_PROFILE: Final = "AttributeProfile"
ASSURANCE_STORE: Final = "AssuranceStore"
ANALYSIS: Final = "Analysis"
#: What engagements propose to the enterprise repository, as one resource: who reviews it is a role given
#: on the deployment, and no ordinary role reaches it.
ENTERPRISE_REVIEW: Final = "EnterpriseReview"
ARTIFACT_KIND: Final = "ArtifactKind"
ACTION: Final = "Action"

#: The one deployment, the one assurance store, the enterprise repository, and the system administrators' group.
THE_DEPLOYMENT: Final = "deployment"
THE_STORE: Final = "store"
THE_REVIEW: Final = "review"
ENTERPRISE: Final = "enterprise"
SYSTEM_ADMINISTRATORS: Final = "system-administrators"

#: The level the store is asked about where no record is: an operation is decided on whether the principal
#: reads the store at all, and what it then shows them is the clearance's to narrow.
LEAST_SENSITIVE: Final = TLP_ORDER[0]

ActionGroupName = Literal["read", "write", "administer"]


class EntityUid(TypedDict):
    type: str
    id: str


class Entity(TypedDict):
    uid: EntityUid
    attrs: dict[str, object]
    parents: list[EntityUid]


def uid(entity_type: str, entity_id: str) -> EntityUid:
    return {"type": entity_type, "id": entity_id}


def entity(of: EntityUid, *parents: EntityUid, **attrs: object) -> Entity:
    return {"uid": of, "attrs": dict(attrs), "parents": list(parents)}


def principal_entities(principal_id: PrincipalId, groups: Sequence[str], *, system_administrator: bool) -> list[Entity]:
    """The principal and the groups it is a current member of; a system administrator is in their group."""
    memberships = [uid(GROUP, group) for group in groups]
    if system_administrator:
        memberships.append(uid(GROUP, SYSTEM_ADMINISTRATORS))
    return [entity(uid(USER, principal_id), *memberships), *(entity(group) for group in memberships)]


def scope_uid(scope: GrantScope) -> EntityUid:
    """The resource a grant on `scope` is a grant on."""
    if scope.space is not None:
        # The space wherever its content is filed, or its part of one engagement.
        return uid(SPACE, f"{scope.engagement}/{scope.space}" if scope.engagement else scope.space)
    if scope.engagement is None:
        return uid(DEPLOYMENT, THE_DEPLOYMENT)
    return uid(REPOSITORY, scope.engagement)


@dataclass(frozen=True, slots=True)
class ResourceEntities:
    """The resource of one request, and every entity above it that a policy's `in` may name."""

    resource: EntityUid
    entities: tuple[Entity, ...]


def _repository(name: str) -> tuple[EntityUid, Entity]:
    tier = "enterprise" if name == ENTERPRISE else "engagement"
    of = uid(REPOSITORY, name)
    return of, entity(of, uid(DEPLOYMENT, THE_DEPLOYMENT), tier=tier)


def collection(repository: str, space: str | None, kind: str, artifact_type: str = "") -> ResourceEntities:
    """The collection of `kind` (and `artifact_type`, where known) in a space, or in a repository as a whole."""
    repository_uid, repository_entity = _repository(repository)
    parents: list[Entity] = [repository_entity, entity(uid(DEPLOYMENT, THE_DEPLOYMENT))]
    parent = repository_uid
    if space is not None:
        # A space's part of this repository is in the repository and in the space itself, which is the
        # deployment's: a role on either reaches the collection.
        parent, everywhere = uid(SPACE, f"{repository}/{space}"), uid(SPACE, space)
        parents += [entity(parent, repository_uid, everywhere), entity(everywhere)]
    of = uid(COLLECTION, "/".join((repository, space or "-", kind, artifact_type or "*")))
    this = entity(of, parent, kind=dict(__entity=uid(ARTIFACT_KIND, kind)), type=artifact_type)
    return ResourceEntities(of, (this, *parents))


def resource_entities(reference: ResourceReference, engagement: str | None) -> ResourceEntities:
    """`reference` as the policy engine is asked about it, for a request to the engagement this address serves."""
    deployment = entity(uid(DEPLOYMENT, THE_DEPLOYMENT))
    match reference:
        case Deployment():
            return ResourceEntities(deployment["uid"], (deployment,))
        case RepositoryResource(scope=scope, kind=kind, space_id=space):
            name = ENTERPRISE if scope == "enterprise" else (engagement or "")
            if kind is not None:
                return collection(name, space, kind)
            repository_uid, repository_entity = _repository(name)
            if space is not None:
                # No kind: the space's part of this repository, as a grant on it names it.
                of, everywhere = uid(SPACE, f"{name}/{space}"), uid(SPACE, space)
                parts = (entity(of, repository_uid, everywhere), entity(everywhere), repository_entity, deployment)
                return ResourceEntities(of, parts)
            return ResourceEntities(repository_uid, (repository_entity, deployment))
        case ConfigurationResource(scope=scope, family=family):
            name = ENTERPRISE if scope == "enterprise" else (engagement or "")
            repository_uid, repository_entity = _repository(name)
            of = uid(CONFIGURATION, f"{name}/{family}")
            return ResourceEntities(of, (entity(of, repository_uid, family=family), repository_entity, deployment))
        case AssuranceResource(analysis_id=analysis, tlp=tlp) if analysis:
            store, level = uid(ASSURANCE_STORE, THE_STORE), _level(tlp)
            of = uid(ANALYSIS, analysis)
            parts = (entity(of, store, tlp=level), entity(store, deployment["uid"], tlp=level), deployment)
            return ResourceEntities(of, parts)
        case AssuranceResource(tlp=tlp):
            return assurance_store(_level(tlp))
        case AssuranceStoreItem():
            return assurance_store(LEAST_SENSITIVE)
        case EnterpriseReview():
            of = uid(ENTERPRISE_REVIEW, THE_REVIEW)
            return ResourceEntities(of, (entity(of, deployment["uid"]), deployment))


def _level(tlp: str | None) -> str:
    """The level a policy is asked about, by its name in the order: an alias (TLP:WHITE) is its level's."""
    return TLP_ALIASES.get(tlp, tlp) if tlp else LEAST_SENSITIVE


def assurance_store(tlp: str) -> ResourceEntities:
    """The assurance store as read at classification `tlp`: a clearance is a permission to read it at a level."""
    deployment, store = entity(uid(DEPLOYMENT, THE_DEPLOYMENT)), uid(ASSURANCE_STORE, THE_STORE)
    return ResourceEntities(store, (entity(store, deployment["uid"], tlp=tlp), deployment))
