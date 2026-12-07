"""Where an element's address-valued attributes lead: into the repository, out of it, or nowhere.

An attribute declared `"format": "uri"` holds an address, and so does each entry of `Source Paths`, which
names a file in the repository `Source Repository` cites. A reader shown either wants to follow it, so
each is answered in one of three states:

* **internal** — it resolves to an artifact of this repository, by the one reading of what a link
  reaches, `resolve_artifact_links`; it is followed through the product's own pages;
* **external** — it is an address on the web, or a repository on a platform whose pages are known
  (`src.domain.hosting_platform`), and following it leaves the product;
* **unresolvable** — it leads nowhere a reader can be sent, and says why. For a relative address that
  is the fact W155 reports of a link in prose: it resolves to nothing in the repository.

The answer is the server's, because only the server can open the file a relative address names.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from src.application.artifacts.parsing import decode_entity_properties, parse_entity_content_sections
from src.application.artifacts.schema import compute_effective_attribute_schema
from src.application.document_links import ArtifactLinkKind, is_absolute_href, resolve_artifact_links
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.hosting_platform import file_page, hosted_repository
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.remote_url import read_remote_url
from src.domain.source_evidence.block import SOURCE_PATHS, SOURCE_REPOSITORY, SOURCE_REVISION, stated_paths
from src.domain.source_evidence.cited_path import UnreadableCitation, read_cited_path

LinkState = Literal["internal", "external", "unresolvable"]

_URI_FORMAT = "uri"
_WEB_SCHEMES = frozenset({"http", "https", "mailto"})


@dataclass(frozen=True)
class AttributeLink:
    """One address an attribute holds, and where following it leads.

    `href` is set for an external address, `artifact_id` and `kind` for an internal one, and `reason` for
    one that leads nowhere.
    """

    attribute: str
    text: str
    state: LinkState
    href: str | None = None
    artifact_id: str | None = None
    kind: ArtifactLinkKind | None = None
    reason: str | None = None

    def as_payload(self) -> dict[str, object]:
        payload: dict[str, object] = {"attribute": self.attribute, "text": self.text, "state": self.state}
        optional = {"href": self.href, "artifact_id": self.artifact_id, "kind": self.kind, "reason": self.reason}
        return payload | {key: value for key, value in optional.items() if value is not None}


def _unresolvable(attribute: str, text: str, reason: str) -> AttributeLink:
    return AttributeLink(attribute, text, "unresolvable", reason=reason)


def uri_link(attribute: str, text: str, *, written_in: Path) -> AttributeLink:
    """Where the address *text*, held by *attribute* of the artifact at *written_in*, leads."""
    address = text.strip()
    if not address:
        return _unresolvable(attribute, text, "the address is empty")
    hosted = hosted_repository(address)
    if hosted is not None:
        return AttributeLink(attribute, text, "external", href=hosted.home_page)
    if is_absolute_href(address):
        return _unresolvable(attribute, text, "it names a place on one machine, not in the repository")
    scheme = urlsplit(address).scheme.lower() if "://" in address or address.startswith("mailto:") else ""
    if scheme in _WEB_SCHEMES:
        return AttributeLink(attribute, text, "external", href=address)
    if scheme or read_remote_url(address) is not None:
        return _unresolvable(attribute, text, "no web page is known for this address")
    if any(character.isspace() for character in address):
        return _unresolvable(attribute, text, "a relative address may not hold whitespace")
    resolved = resolve_artifact_links(written_in, f"[]({address})")
    if not resolved:
        return _unresolvable(attribute, text, "it resolves to nothing in this repository")
    target = resolved[0]
    return AttributeLink(attribute, text, "internal", artifact_id=target.artifact_id, kind=target.kind)


def _cited_path_links(values: Mapping[str, object]) -> Iterable[AttributeLink]:
    repository = values.get(SOURCE_REPOSITORY)
    revision = values.get(SOURCE_REVISION)
    hosted = hosted_repository(repository) if isinstance(repository, str) else None
    for text in stated_paths(values):
        cited = read_cited_path(text)
        if isinstance(cited, UnreadableCitation):
            yield _unresolvable(SOURCE_PATHS, text, f"it is not a cited path: {cited.reason}")
        elif not isinstance(repository, str) or not repository.strip():
            yield _unresolvable(SOURCE_PATHS, text, f"no '{SOURCE_REPOSITORY}' says where it is")
        elif hosted is None:
            yield _unresolvable(SOURCE_PATHS, text, "no web page is known for the cited repository")
        else:
            page = file_page(hosted, cited, revision=revision if isinstance(revision, str) else None)
            yield AttributeLink(SOURCE_PATHS, text, "external", href=page)


def _declares_uri(declaration: object) -> bool:
    return isinstance(declaration, Mapping) and declaration.get("format") == _URI_FORMAT


def attribute_links(
    values: Mapping[str, object], declarations: Mapping[str, object], *, written_in: Path,
) -> list[AttributeLink]:
    """Every address *values* hold: each attribute *declarations* declares a `uri`, then each cited path.

    A `uri` attribute holding a list of addresses is answered address by address.
    """
    links: list[AttributeLink] = []
    for attribute, value in values.items():
        declaration = declarations.get(attribute)
        items = declaration.get("items") if isinstance(declaration, Mapping) else None
        if _declares_uri(declaration) and isinstance(value, str):
            links.append(uri_link(attribute, value, written_in=written_in))
        elif _declares_uri(items) and isinstance(value, list | tuple):
            links.extend(uri_link(attribute, str(one), written_in=written_in) for one in value)
    links.extend(_cited_path_links(values))
    return links


def element_attribute_links(
    entity: EntityRecord, repo_root: Path | None, catalogs: RuntimeCatalogs,
) -> list[AttributeLink]:
    """Every address *entity*'s Properties hold, read by the schema the verifier checks them against.

    Without a repository root there is no schema, and only the cited paths are answered.
    """
    schema: Mapping[str, object] | None = None
    if repo_root is not None:
        schema, _conflicts = compute_effective_attribute_schema(
            repo_root, entity.artifact_type, list(entity.specializations) or [""],
            specialization_catalog=catalogs.specializations, profile_registry=catalogs.profiles,
        )
    declared = (schema or {}).get("properties")
    declarations: Mapping[str, object] = declared if isinstance(declared, Mapping) else {}
    raw = parse_entity_content_sections(entity.content_text)["properties"]
    attribute_types = entity.extra.get("attribute-types")
    values = decode_entity_properties(
        raw, {name: dict(one) for name, one in declarations.items() if isinstance(one, Mapping)},
        {str(k): str(v) for k, v in attribute_types.items()} if isinstance(attribute_types, Mapping) else {},
    )
    return attribute_links(values, declarations, written_in=entity.path)
