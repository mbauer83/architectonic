"""Assemble the corresponding source of the image as one release asset, and check that it is complete.

The release workflow publishes the image only after it has attached a copy of the source of every third-party
binary in it to the GitHub release. This builds that copy, inside the image it is for, from the same reading the
image's statement was written from (`image_source_notice.read_image_sources`):

- every Debian source package the image carries a build of, at the installed version, fetched through `apt-get
  source`, so each file is checked against the archive's signed index on the way in;
- the Graphviz source archive, against the SHA-256 `get-diagram-runtime` pins and the build verified;
- the source archive of the PlantUML release tag, against the SHA-256 `get-plantuml` pins.

The files are kept as they were served. The bundle also holds the image's own statement, which must be what
the statement's writer produces for this image now, and `sources.tsv`, the list it was assembled against. The
check (`verify`) reads only the bundle: every listed source package has its `.dsc` and every archive that `.dsc`
lists, at the digest it states; the Graphviz and PlantUML archives have their pinned digests; nothing else is
in it.

    docker run --rm --user root --entrypoint python --volume "$PWD/release:/release" IMAGE \\
        -m src.infrastructure.bootstrap.image_source_bundle produce --output /release
    python -m src.infrastructure.bootstrap.image_source_bundle verify release/architectonic-image-source-X.tar

Debian packages installed from the base image can be older than the archive's current index holds. Docker's
Debian images record the snapshot they were built from in their apt sources, and the source of a version the
current index no longer has is fetched from that snapshot, checked against its own signed index.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import tarfile
import tempfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from src.application.software_update.release import image_source_asset_name
from src.infrastructure.bootstrap.asset_download import download_verified
from src.infrastructure.bootstrap.get_diagram_runtime import GRAPHVIZ_TAR_XZ_SHA256, GRAPHVIZ_TAR_XZ_URL
from src.infrastructure.bootstrap.get_plantuml import PLANTUML_SOURCE_SHA256, PLANTUML_SOURCE_URL
from src.infrastructure.bootstrap.image_source_notice import (
    DebianSource,
    format_sources,
    parse_sources,
    read_image_sources,
    render,
)
from src.infrastructure.product_version import product_version

#: Where the image's statement of its sources is, and the jdk-origin record it was written from.
IMAGE_STATEMENT = Path("/app/licenses/CORRESPONDING-SOURCE.md")
IMAGE_JDK_ORIGIN = Path("/opt/java/DEBIAN-SOURCE")

STATEMENT = IMAGE_STATEMENT.name
SOURCES = "sources.tsv"
README = "README.md"
DEBIAN = "debian"
#: The upstream archives, by bundle path, with the digest each must have.
UPSTREAM = {
    f"graphviz/{PurePosixPath(GRAPHVIZ_TAR_XZ_URL).name}": (GRAPHVIZ_TAR_XZ_URL, GRAPHVIZ_TAR_XZ_SHA256),
    f"plantuml/plantuml-{PurePosixPath(PLANTUML_SOURCE_URL).name.removeprefix('v')}": (
        PLANTUML_SOURCE_URL,
        PLANTUML_SOURCE_SHA256,
    ),
}

_APT_SOURCES = Path("/etc/apt/sources.list.d")
_SNAPSHOT_COMMENT = re.compile(r"^#\s*(https?://snapshot\.debian\.org/archive/\S+)\s*$")


# ── Debian's own file formats ────────────────────────────────────────────────


def dsc_name(source: DebianSource) -> str:
    """The `.dsc` file name Debian gives *source*: the version without its epoch."""
    return f"{source.package}_{source.version.partition(':')[2] or source.version}.dsc"


def dsc_files(text: str) -> dict[str, str]:
    """The files a `.dsc` lists in its `Checksums-Sha256` field, by name, with their SHA-256."""
    files: dict[str, str] = {}
    lines = iter(text.splitlines())
    for line in lines:
        if line.rstrip() == "Checksums-Sha256:":
            break
    for line in lines:
        if not line.startswith(" "):
            break
        digest, _size, name = line.split()
        files[name] = digest.lower()
    return files


def source_stanzas(deb822: str) -> tuple[str, str]:
    """`deb-src` stanzas for the archives *deb822* installs from: as they are now, and at their recorded snapshot.

    *deb822* is an apt `.sources` file. Each `Types: deb` stanza is answered with a `deb-src` stanza for the same
    URIs, suites and components; a stanza Docker's Debian images annotate with a snapshot.debian.org address
    (`# http://snapshot.debian.org/archive/debian/20261123T000000Z`) is also answered with one for that snapshot,
    whose index has long expired and is read without its validity window. The second is empty when no stanza
    records a snapshot.
    """
    current: list[str] = []
    snapshot: list[str] = []
    for stanza in re.split(r"\n\s*\n", deb822.strip()):
        fields = [line for line in stanza.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        if not any(re.fullmatch(r"Types:\s*(.*\s)?deb(\s.*)?", line) for line in fields):
            continue
        kept = [line for line in fields if not line.startswith(("Types:", "URIs:"))]
        uris = next((line for line in fields if line.startswith("URIs:")), None)
        if uris is None:
            continue
        current.append("\n".join(["Types: deb-src", uris, *kept]))
        recorded = [m.group(1) for line in stanza.splitlines() if (m := _SNAPSHOT_COMMENT.match(line.strip()))]
        if recorded:
            address = recorded[0].replace("http://", "https://", 1)
            snapshot.append("\n".join(["Types: deb-src", f"URIs: {address}", *kept, "Check-Valid-Until: no"]))
    return _joined(current), _joined(snapshot)


def _joined(stanzas: list[str]) -> str:
    return "\n\n".join(stanzas) + "\n" if stanzas else ""


# ── The bundle ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Verification:
    """What checking a bundle found: the sources it covers and every way it falls short."""

    sources: tuple[DebianSource, ...]
    files: int
    problems: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.problems


def readme(version: str) -> str:
    """The bundle's own account of what it is."""
    return (
        f"# Corresponding source of the architectonic {version} image\n"
        "\n"
        "The source of every third-party binary the image published with this release carries, as each upstream "
        f"serves it. `{STATEMENT}` is the image's own statement of those sources, the same file as "
        f"`{IMAGE_STATEMENT}` in the image.\n"
        "\n"
        f"- `{DEBIAN}/`: each Debian source package `{SOURCES}` lists, at the version the image installed: its "
        "`.dsc`, signed by its maintainer, and the archives the `.dsc` lists with their SHA-256. `dscverify` "
        "checks a `.dsc` against Debian's keyrings, and `dpkg-source -x` unpacks it.\n"
        + "".join(f"- `{path}`: {url}, SHA-256 `{digest}`\n" for path, (url, digest) in UPSTREAM.items())
        + "\n"
        f"The Dockerfile that built the image, and so the scripts that built Graphviz from its source and cut the "
        f"Java runtime from the Debian JDK, is in the project's repository at the tag `v{version}`.\n"
    )


def _members(root: Path) -> Iterator[Path]:
    yield from sorted(path for path in root.rglob("*") if path.is_file())


def _write_tar(root: Path, output: Path) -> None:
    """*root* as an uncompressed tar of plain files under its own name: its members are archives already."""

    def normalised(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        info.mtime = 0
        info.mode = 0o644 if info.isfile() else 0o755
        return info

    with tarfile.open(output, "w", format=tarfile.PAX_FORMAT) as archive:
        for path in _members(root):
            archive.add(path, arcname=f"{root.name}/{path.relative_to(root).as_posix()}", filter=normalised)


def verify(bundle: Path) -> Verification:
    """Check *bundle* against the list it carries: every source present, every digest as stated, nothing more."""
    top = bundle.name.removesuffix(".tar")
    problems: list[str] = []
    digests: dict[str, str] = {}
    texts: dict[str, str] = {}
    with tarfile.open(bundle) as archive:
        for member in archive:
            if not member.isfile():
                continue
            root, _, inner = member.name.partition("/")
            if root != top:
                problems.append(f"{member.name} is outside {top}/")
                continue
            extracted = archive.extractfile(member)
            assert extracted is not None
            digest = hashlib.sha256()
            kept = inner.endswith(".dsc") or "/" not in inner
            held = bytearray()
            for chunk in iter(lambda: extracted.read(1 << 20), b""):
                digest.update(chunk)
                if kept:
                    held.extend(chunk)
            digests[inner] = digest.hexdigest()
            if kept:
                texts[inner] = held.decode("utf-8", errors="replace")
    sources = parse_sources(texts.get(SOURCES, ""))
    if not sources:
        problems.append(f"{SOURCES} lists no source package")
    expected: dict[str, str | None] = {STATEMENT: None, README: None, SOURCES: None}
    for source in sources:
        dsc = f"{DEBIAN}/{dsc_name(source)}"
        expected[dsc] = None
        listed = dsc_files(texts.get(dsc, ""))
        if dsc in texts and not listed:
            problems.append(f"{dsc} lists no files")
        expected.update({f"{DEBIAN}/{name}": digest for name, digest in listed.items()})
    expected.update({path: digest for path, (_url, digest) in UPSTREAM.items()})
    for path, digest in expected.items():
        if path not in digests:
            problems.append(f"{path} is missing")
        elif digest is not None and digests[path] != digest:
            problems.append(f"{path} does not have the SHA-256 {digest}")
    problems.extend(f"{path} is not part of any listed source" for path in sorted(set(digests) - set(expected)))
    return Verification(sources=tuple(sources), files=len(digests), problems=tuple(problems))


# ── Producing it, inside the image ───────────────────────────────────────────


def _apt(*args: str, cwd: Path | None = None) -> bool:  # pragma: no cover — subprocess apt
    return subprocess.run(["apt-get", "-q", *args], cwd=cwd, check=False).returncode == 0


def _enable_sources(text: str) -> None:  # pragma: no cover — writes the image's apt configuration
    (_APT_SOURCES / "image-source.sources").write_text(text, encoding="utf-8")
    if not _apt("update"):
        raise SystemExit("apt-get update failed for the source indexes")


def _fetch_debian(sources: Iterable[DebianSource], into: Path) -> None:  # pragma: no cover — subprocess apt
    """Download each of *sources* through apt, from the current archive and, for what it no longer has, the
    snapshot the base image was built from."""
    deb822 = "\n\n".join(path.read_text(encoding="utf-8") for path in sorted(_APT_SOURCES.glob("*.sources")))
    current, snapshot = source_stanzas(deb822)

    def fetched(one: DebianSource) -> bool:
        return _apt("source", "--download-only", f"{one.package}={one.version}", cwd=into)

    _enable_sources(current)
    missing = [one for one in sources if not fetched(one)]
    if missing and snapshot:
        _enable_sources(current + "\n" + snapshot)
        missing = [one for one in missing if not fetched(one)]
    if missing:
        raise SystemExit("no source found for " + ", ".join(f"{one.package} {one.version}" for one in missing))


def produce(  # pragma: no cover — runs apt and downloads, inside the image
    output: Path, *, statement: Path = IMAGE_STATEMENT, jdk_origin: Path = IMAGE_JDK_ORIGIN
) -> Path:
    """Assemble the bundle for the image this runs in, into *output*. `main` checks it, and removes it if short."""
    version = product_version()
    sources = read_image_sources(jdk_origin)
    if statement.read_text(encoding="utf-8") != render(sources, version=version):
        raise SystemExit(f"{statement} does not state this image's sources: the image changed after it was written")
    bundle = output / image_source_asset_name(version)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / bundle.name.removesuffix(".tar")
        (root / DEBIAN).mkdir(parents=True)
        _fetch_debian(sources.debian, root / DEBIAN)
        for path, (url, digest) in UPSTREAM.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(download_verified(url, expected_sha256=digest, label=path))
        (root / STATEMENT).write_bytes(statement.read_bytes())
        (root / SOURCES).write_text(format_sources(sources.debian), encoding="utf-8")
        (root / README).write_text(readme(version), encoding="utf-8")
        output.mkdir(parents=True, exist_ok=True)
        _write_tar(root, bundle)
    return bundle


def _report(bundle: Path, result: Verification) -> int:
    for problem in result.problems:
        print(f"  {problem}")
    verdict = "complete" if result.ok else f"INCOMPLETE ({len(result.problems)} problems)"
    with bundle.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    print(
        f"{bundle.name}: {verdict}; {len(result.sources)} Debian source packages and {len(UPSTREAM)} upstream "
        f"archives, {result.files} files, {bundle.stat().st_size:,} bytes, SHA-256 {digest}"
    )
    return 0 if result.ok else 1


def main(argv: list[str] | None = None) -> int:  # pragma: no cover — command line
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    make = steps.add_parser("produce", help="assemble the bundle for the image this runs in, then check it")
    make.add_argument("--output", type=Path, required=True, help="directory the bundle is written into")
    check = steps.add_parser("verify", help="check a bundle is complete against the list it carries")
    check.add_argument("bundle", type=Path)
    args = parser.parse_args(argv)
    bundle = produce(args.output) if args.step == "produce" else args.bundle
    result = verify(bundle)
    status = _report(bundle, result)
    if args.step == "produce" and not result.ok:
        bundle.unlink()
    return status


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
