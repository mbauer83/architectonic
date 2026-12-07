"""The page a hosting platform shows a cited file on, and the platform an address names."""

from __future__ import annotations

import pytest

from src.domain.hosting_platform import HostedRepository, file_page, hosted_repository
from src.domain.source_evidence.cited_path import CitedPath, LineRange

_REVISION = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("https://github.com/acme/shop.git", HostedRepository("github", ("acme", "shop"))),
        ("git@github.com:acme/shop", HostedRepository("github", ("acme", "shop"))),
        ("https://gitlab.com/acme/retail/shop", HostedRepository("gitlab", ("acme", "retail", "shop"))),
        ("https://dev.azure.com/acme/retail/_git/shop", HostedRepository("azure", ("acme", "retail", "shop"))),
        ("git@ssh.dev.azure.com:v3/acme/retail/shop", HostedRepository("azure", ("acme", "retail", "shop"))),
        ("https://git.example.org/acme/shop", None),
        ("../shop", None),
    ],
)
def test_the_platform_an_address_names(address: str, expected: HostedRepository | None) -> None:
    assert hosted_repository(address) == expected


def test_an_ssh_alias_names_a_platform_only_through_its_resolver() -> None:
    alias = "git@github.com-work:acme/shop.git"

    assert hosted_repository(alias) is None
    assert hosted_repository(alias, resolve_host={"github.com-work": "github.com"}.get) == HostedRepository(
        "github", ("acme", "shop"),
    )


_GITHUB = HostedRepository("github", ("acme", "shop"))
_GITLAB = HostedRepository("gitlab", ("acme", "shop"))
_AZURE = HostedRepository("azure", ("acme", "retail", "shop"))


@pytest.mark.parametrize(
    ("hosted", "cited", "revision", "expected"),
    [
        (_GITHUB, CitedPath("src/a.py"), None, "https://github.com/acme/shop/blob/HEAD/src/a.py"),
        (_GITHUB, CitedPath("src", is_directory=True), _REVISION, f"https://github.com/acme/shop/tree/{_REVISION}/src"),
        (
            _GITHUB, CitedPath("src/a.py", lines=LineRange(3, 9)), _REVISION,
            f"https://github.com/acme/shop/blob/{_REVISION}/src/a.py#L3-L9",
        ),
        (
            _GITLAB, CitedPath("src/a.py", lines=LineRange(3, 9)), _REVISION,
            f"https://gitlab.com/acme/shop/-/blob/{_REVISION}/src/a.py#L3-9",
        ),
        (_GITLAB, CitedPath("src/a.py", lines=LineRange(4, 4)), None, "https://gitlab.com/acme/shop/-/blob/HEAD/src/a.py#L4"),
        (
            _AZURE, CitedPath("src/a.py", lines=LineRange(3, 9)), _REVISION,
            f"https://dev.azure.com/acme/retail/_git/shop?path=%2Fsrc%2Fa.py&version=GC{_REVISION}"
            "&line=3&lineEnd=9&lineStartColumn=1&lineEndColumn=1",
        ),
    ],
)
def test_the_page_a_cited_path_is_shown_on(
    hosted: HostedRepository, cited: CitedPath, revision: str | None, expected: str,
) -> None:
    assert file_page(hosted, cited, revision=revision) == expected
