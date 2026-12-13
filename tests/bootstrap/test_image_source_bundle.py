"""The release's copy of the image's sources is complete against the list it carries, or it is refused.

`image_source_bundle` writes the bundle and checks it. These tests build bundles with the same writer, so the
writer and the checker are tested as a pair, and then take each kind of file away or change it.
"""

from __future__ import annotations

import hashlib
import tarfile
from pathlib import Path

import pytest

from src.infrastructure.bootstrap import image_source_bundle as bundle
from src.infrastructure.bootstrap.image_source_notice import DebianSource, format_sources

_GIT = DebianSource("git", "1:2.47.3-0+deb13u1")
_ZLIB = DebianSource("zlib", "1:1.3.dfsg+really1.3.1-1+deb13u1")
_BASE = DebianSource("base-passwd", "3.6.7")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dsc(files: dict[str, bytes]) -> str:
    listed = "".join(f" {_sha(data)} {len(data)} {name}\n" for name, data in files.items())
    return (
        "-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA512\n\nFormat: 3.0 (quilt)\nSource: x\n"
        f"Checksums-Sha1:\n 0000000000000000000000000000000000000000 1 ignored\nChecksums-Sha256:\n{listed}"
        "Files:\n d41d8cd98f00b204e9800998ecf8427e 1 ignored\n-----BEGIN PGP SIGNATURE-----\n\nxx\n"
    )


def _tree(root: Path, sources: list[DebianSource]) -> Path:
    """A complete bundle directory for *sources*, with the upstream archives the test pins."""
    top = root / bundle.image_source_asset_name("9.9.9").removesuffix(".tar")
    (top / bundle.DEBIAN).mkdir(parents=True)
    for source in sources:
        bare = source.version.split(":", 1)[-1]
        files = {
            f"{source.package}_{bare.rsplit('-', 1)[0]}.orig.tar.xz": f"orig {source}".encode(),
            f"{source.package}_{bare}.debian.tar.xz": f"debian {source}".encode(),
        }
        for name, data in files.items():
            (top / bundle.DEBIAN / name).write_bytes(data)
        (top / bundle.DEBIAN / bundle.dsc_name(source)).write_text(_dsc(files), encoding="utf-8")
    for path in bundle.UPSTREAM:
        (top / path).parent.mkdir(parents=True, exist_ok=True)
        (top / path).write_bytes(path.encode())
    (top / bundle.STATEMENT).write_text("# Corresponding source\n", encoding="utf-8")
    (top / bundle.SOURCES).write_text(format_sources(sources), encoding="utf-8")
    (top / bundle.README).write_text(bundle.readme("9.9.9"), encoding="utf-8")
    return top


@pytest.fixture(autouse=True)
def _pinned_upstream(monkeypatch: pytest.MonkeyPatch) -> None:
    """The upstream archives' pins, for files this test writes: their path is their content."""
    monkeypatch.setattr(
        bundle, "UPSTREAM", {path: (url, _sha(path.encode())) for path, (url, _) in bundle.UPSTREAM.items()}
    )


def _written(top: Path) -> Path:
    output = top.parent / f"{top.name}.tar"
    bundle._write_tar(top, output)
    return output


def test_a_complete_bundle_verifies(tmp_path: Path) -> None:
    result = bundle.verify(_written(_tree(tmp_path, [_GIT, _ZLIB, _BASE])))
    assert result.ok, result.problems
    assert set(result.sources) == {_GIT, _ZLIB, _BASE}
    assert result.files == 3 * 3 + len(bundle.UPSTREAM) + 3


def test_the_writer_stores_plain_files_under_the_bundle_name_and_no_build_metadata(tmp_path: Path) -> None:
    written = _written(_tree(tmp_path, [_BASE]))
    with tarfile.open(written) as archive:
        members = archive.getmembers()
    assert all(member.name.startswith("architectonic-image-source-9.9.9/") for member in members)
    assert all(member.isfile() and member.mtime == 0 and member.uid == 0 for member in members)
    assert [member.name for member in members] == sorted(member.name for member in members)


@pytest.mark.parametrize(
    ("damage", "complaint"),
    [
        (
            lambda top: (top / "debian" / "git_2.47.3-0+deb13u1.dsc").unlink(),
            "debian/git_2.47.3-0+deb13u1.dsc is missing",
        ),
        (lambda top: (top / "debian" / "git_2.47.3.orig.tar.xz").unlink(), "debian/git_2.47.3.orig.tar.xz is missing"),
        (
            lambda top: (top / "debian" / "base-passwd_3.6.7.debian.tar.xz").write_bytes(b"changed"),
            "debian/base-passwd_3.6.7.debian.tar.xz does not have the SHA-256",
        ),
        (lambda top: (top / "debian" / "stray_1.0.tar.xz").write_bytes(b"x"), "debian/stray_1.0.tar.xz is not part"),
        (lambda top: next(iter(top.glob("graphviz/*"))).unlink(), "graphviz/"),
        (lambda top: next(iter(top.glob("plantuml/*"))).write_bytes(b"changed"), "plantuml/"),
        (lambda top: (top / bundle.STATEMENT).unlink(), "CORRESPONDING-SOURCE.md is missing"),
        (lambda top: (top / bundle.SOURCES).write_text("", encoding="utf-8"), "sources.tsv lists no source package"),
    ],
)
def test_each_way_a_bundle_falls_short_is_refused(tmp_path: Path, damage, complaint: str) -> None:
    top = _tree(tmp_path, [_GIT, _BASE])
    damage(top)
    result = bundle.verify(_written(top))
    assert not result.ok
    assert any(complaint in problem for problem in result.problems), result.problems


def test_a_member_outside_the_bundle_directory_is_refused(tmp_path: Path) -> None:
    written = _written(_tree(tmp_path, [_BASE]))
    with tarfile.open(written, "a") as archive:
        archive.add(written.parent / "architectonic-image-source-9.9.9" / bundle.README, arcname="elsewhere/README.md")
    assert any("outside" in problem for problem in bundle.verify(written).problems)


def test_the_dsc_name_drops_the_epoch_as_debian_does() -> None:
    assert bundle.dsc_name(_GIT) == "git_2.47.3-0+deb13u1.dsc"
    assert bundle.dsc_name(_BASE) == "base-passwd_3.6.7.dsc"


def test_the_dsc_reader_takes_the_sha256_field_only() -> None:
    files = {"a.orig.tar.xz": b"a", "a.debian.tar.xz": b"b"}
    assert bundle.dsc_files(_dsc(files)) == {name: _sha(data) for name, data in files.items()}
    assert bundle.dsc_files("Format: 3.0\n") == {}


_DOCKER_DEBIAN_SOURCES = """\
Types: deb
# http://snapshot.debian.org/archive/debian/20261123T000000Z
URIs: http://deb.debian.org/debian
Suites: trixie trixie-updates
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp

Types: deb
# http://snapshot.debian.org/archive/debian-security/20261123T000000Z
URIs: http://deb.debian.org/debian-security
Suites: trixie-security
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp
"""


def test_source_indexes_follow_the_archives_the_image_installs_from_and_their_snapshot() -> None:
    current, snapshot = bundle.source_stanzas(_DOCKER_DEBIAN_SOURCES)
    assert current == (
        "Types: deb-src\nURIs: http://deb.debian.org/debian\nSuites: trixie trixie-updates\nComponents: main\n"
        "Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp\n\n"
        "Types: deb-src\nURIs: http://deb.debian.org/debian-security\nSuites: trixie-security\nComponents: main\n"
        "Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp\n"
    )
    assert snapshot.count("Types: deb-src") == 2
    snapshot_uri = "URIs: https://snapshot.debian.org/archive/debian/20261123T000000Z"
    assert f"{snapshot_uri}\nSuites: trixie trixie-updates" in snapshot
    assert "URIs: https://snapshot.debian.org/archive/debian-security/20261123T000000Z\n" in snapshot
    assert snapshot.count("Check-Valid-Until: no") == 2
    assert snapshot.count("Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp") == 2


def test_without_a_recorded_snapshot_only_the_current_archive_is_read() -> None:
    plain = "\n".join(line for line in _DOCKER_DEBIAN_SOURCES.splitlines() if not line.startswith("#"))
    current, snapshot = bundle.source_stanzas(plain)
    assert current.count("Types: deb-src") == 2
    assert snapshot == ""


def test_a_source_only_stanza_is_not_answered_twice() -> None:
    current, _ = bundle.source_stanzas("Types: deb-src\nURIs: http://example.invalid/debian\nSuites: x\n")
    assert current == ""


def test_the_readme_names_the_upstream_archives_and_where_the_build_scripts_are() -> None:
    text = bundle.readme("9.9.9")
    assert all(path in text for path in bundle.UPSTREAM)
    assert "the tag `v9.9.9`" in text
