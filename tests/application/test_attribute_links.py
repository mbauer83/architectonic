"""An address an attribute holds leads into the repository, out of it, or nowhere — and says which."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.application.artifacts.attribute_links import AttributeLink, attribute_links, uri_link

_REVISION = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture()
def element(tmp_path: Path) -> Path:
    """An element file, and an ADR it can address relatively."""
    model = tmp_path / "model" / "application" / "application-component"
    model.mkdir(parents=True)
    adr = tmp_path / "docs" / "adr" / "ADR@1700000001.AdrAAA.choose-a-store.md"
    adr.parent.mkdir(parents=True)
    adr.write_text(
        "---\nartifact-id: ADR@1700000001.AdrAAA.choose-a-store\nartifact-type: document\ndoc-type: adr\n"
        "title: Choose a store\n---\n\nBody.\n",
        encoding="utf-8",
    )
    path = model / "APP@1700000002.AppAAA.shop.md"
    path.write_text("---\nartifact-id: APP@1700000002.AppAAA.shop\n---\n", encoding="utf-8")
    return path


class TestOneAddress:
    def test_an_artifact_of_this_repository_is_internal(self, element: Path) -> None:
        link = uri_link("Decision", "../../../docs/adr/ADR@1700000001.AdrAAA.choose-a-store.md", written_in=element)

        assert (link.state, link.artifact_id, link.kind) == (
            "internal", "ADR@1700000001.AdrAAA.choose-a-store", "document",
        )

    def test_a_relative_address_that_reaches_nothing_is_unresolvable(self, element: Path) -> None:
        link = uri_link("Decision", "../../../docs/adr/gone.md", written_in=element)

        assert link.state == "unresolvable"
        assert link.reason == "it resolves to nothing in this repository"

    @pytest.mark.parametrize(
        ("text", "href"),
        [
            ("https://example.org/runbook", "https://example.org/runbook"),
            ("git@github.com:acme/shop.git", "https://github.com/acme/shop"),
            ("https://github.com/acme/shop.git", "https://github.com/acme/shop"),
        ],
    )
    def test_a_web_address_or_a_known_platform_is_external(self, element: Path, text: str, href: str) -> None:
        assert uri_link("Source Repository", text, written_in=element) == AttributeLink(
            "Source Repository", text, "external", href=href,
        )

    @pytest.mark.parametrize(
        "text", ["git@git.internal:acme/shop.git", "/srv/git/shop", "file:///srv/git/shop", "ftp://x/y", ""],
    )
    def test_an_address_no_page_is_known_for_is_unresolvable(self, element: Path, text: str) -> None:
        link = uri_link("Source Repository", text, written_in=element)

        assert link.state == "unresolvable"
        assert link.reason


class TestAnElementsAttributes:
    declarations = {"Runbook": {"type": "string", "format": "uri"}, "Owner": {"type": "string"}}

    def test_only_declared_addresses_and_cited_paths_are_answered(self, element: Path) -> None:
        links = attribute_links(
            {
                "Owner": "https://not-an-address-attribute.example",
                "Runbook": "https://example.org/runbook",
                "Source Repository": "https://github.com/acme/shop",
                "Source Revision": _REVISION,
                "Source Paths": json.dumps(["src/shop/", "src/a.py#L3-L9", "src/*.py"]),
            },
            {**self.declarations, "Source Repository": {"type": "string", "format": "uri"}},
            written_in=element,
        )

        assert [(link.attribute, link.state, link.href) for link in links] == [
            ("Runbook", "external", "https://example.org/runbook"),
            ("Source Repository", "external", "https://github.com/acme/shop"),
            ("Source Paths", "external", f"https://github.com/acme/shop/tree/{_REVISION}/src/shop"),
            ("Source Paths", "external", f"https://github.com/acme/shop/blob/{_REVISION}/src/a.py#L3-L9"),
            ("Source Paths", "unresolvable", None),
        ]

    def test_paths_in_a_repository_without_known_pages_are_unresolvable(self, element: Path) -> None:
        links = attribute_links(
            {"Source Repository": "git@git.internal:acme/shop.git", "Source Paths": ["src/"]}, {},
            written_in=element,
        )

        assert [(link.attribute, link.state, link.reason) for link in links] == [
            ("Source Paths", "unresolvable", "no web page is known for the cited repository"),
        ]

    def test_paths_without_a_repository_are_unresolvable(self, element: Path) -> None:
        (link,) = attribute_links({"Source Paths": ["src/"]}, {}, written_in=element)

        assert link.state == "unresolvable"
