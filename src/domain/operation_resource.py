"""Identities addressable by an operation, before repository or store lookup."""

from dataclasses import dataclass
from typing import Literal

from src.domain.repository.artifact_location import ArtifactKindName

RepositoryScope = Literal["engagement", "enterprise", "both"]


@dataclass(frozen=True, slots=True)
class Deployment:
    """The running installation and its process-local services."""


@dataclass(frozen=True, slots=True)
class RepositoryResource:
    """A repository selection, space, kind collection or individual artifact.

    A read across both tiers can name an artifact before its owner is looked up.
    Group slugs are not space identities.
    """

    scope: RepositoryScope
    kind: ArtifactKindName | None = None
    artifact_id: str | None = None
    repository_id: str | None = None
    space_id: str | None = None
    #: True for a read answered from the rows of the index, whichever kinds they are: a search, a count,
    #: a viewpoint. It is of every space at once, and each reader is shown their own rows. A resource of
    #: no kind without it is the repository as one thing — its history, its working tree — which no space
    #: holds a part of.
    across_rows: bool = False


@dataclass(frozen=True, slots=True)
class ConfigurationResource:
    scope: RepositoryScope
    family: str
    key: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AssuranceResource:
    """The configured store, an analysis, or a node possibly addressed within an analysis."""

    analysis_id: str | None = None
    node_id: str | None = None
    #: The classification asked about: whether the store may be read *at this level*, which is how a
    #: principal's clearance is found. None asks about the store as such, at its least sensitive level —
    #: what an operation is decided on, before any record of it is read.
    tlp: str | None = None


@dataclass(frozen=True, slots=True)
class EnterpriseReview:
    """What engagements propose to the enterprise repository, waiting for someone with authority over it."""


@dataclass(frozen=True, slots=True)
class AssuranceStoreItem:
    """A store-owned item outside the analysis/node hierarchy, e.g. a signal snapshot."""

    kind: str
    identifier: str


type ResourceReference = (
    Deployment | RepositoryResource | ConfigurationResource | AssuranceResource | AssuranceStoreItem
    | EnterpriseReview
)
