"""Write the image's statement of where the source of each binary it carries is.

The release workflow publishes the built image, so the project conveys what is in it: Graphviz (EPL-1.0), the
Java runtime cut from Debian's JDK (GPL-2.0 with the Classpath Exception), the PlantUML jar (GPL-3.0-or-later),
and every Debian package of the runtime stage, git among them. Each of those licences asks the distributor to say
where the corresponding source is. This writes that statement into the image at build time, from what the build
used: the Graphviz release and digest `get-diagram-runtime` pins and verifies, the PlantUML version
`get-plantuml` pins, the Debian package the runtime's Java was cut from (recorded in the builder stage, where
that package is installed), and the source package and version of every Debian package the runtime stage holds.
The statement also names the release asset that carries a copy of every one of those sources
(`image_source_bundle` assembles it from the same reading, `read_image_sources`).

    python -m src.infrastructure.bootstrap.image_source_notice jdk-origin --output /opt/java/DEBIAN-SOURCE
    python -m src.infrastructure.bootstrap.image_source_notice write --jdk-origin /opt/java/DEBIAN-SOURCE \\
        --output /app/licenses/CORRESPONDING-SOURCE.md

The first runs in the builder stage, the second in the runtime stage.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from src.application.software_update.release import image_source_asset_name
from src.infrastructure.bootstrap.get_diagram_runtime import (
    GRAPHVIZ_RELEASE_URL,
    GRAPHVIZ_TAR_XZ_SHA256,
    GRAPHVIZ_TAR_XZ_URL,
    GRAPHVIZ_VERSION,
)
from src.infrastructure.bootstrap.get_plantuml import (
    PLANTUML_RELEASE_URL,
    PLANTUML_SOURCE_SHA256,
    PLANTUML_SOURCE_URL,
    PLANTUML_VERSION,
)
from src.infrastructure.product_version import product_version

#: Where `dpkg-query` is asked for each installed package's source package and version, one per line.
DPKG_SOURCE_FORMAT = "${source:Package}\t${source:Version}\n"


@dataclass(frozen=True, order=True)
class DebianSource:
    """A Debian source package at one version: what a binary package was built from."""

    package: str
    version: str

    @property
    def url(self) -> str:
        """The package's source at that version in Debian's permanent archive."""
        return f"https://snapshot.debian.org/package/{quote(self.package)}/{quote(self.version, safe='')}/"


@dataclass(frozen=True)
class ImageSources:
    """The Debian sources of an image: the package its Java runtime was cut from, and those of its runtime stage."""

    jdk: DebianSource
    runtime: tuple[DebianSource, ...]

    @property
    def debian(self) -> list[DebianSource]:
        """Every Debian source package the image carries a build of, once each, sorted."""
        return sorted({self.jdk, *self.runtime})


def parse_sources(listing: str) -> list[DebianSource]:
    """The distinct source packages in *listing*, `dpkg-query` output in `DPKG_SOURCE_FORMAT`, sorted."""
    sources = set()
    for line in listing.splitlines():
        package, _, version = line.strip().partition("\t")
        if package and version:
            sources.add(DebianSource(package, version))
    return sorted(sources)


def format_sources(sources: Iterable[DebianSource]) -> str:
    """*sources* in the form `parse_sources` reads: the form `dpkg-query` answers in `DPKG_SOURCE_FORMAT`."""
    return "".join(f"{one.package}\t{one.version}\n" for one in sources)


def render(sources: ImageSources, *, version: str) -> str:
    """The statement for an image of product *version* holding *sources*."""
    asset = image_source_asset_name(version)
    lines = [
        "# Corresponding source",
        "",
        "This image carries the third-party binaries below, unmodified. Each entry names the source they were "
        "built from. `THIRD-PARTY-NOTICES.md` states each component's licence terms, and the licence texts are "
        "in `licenses/texts/`. This file was written when the image was built.",
        "",
        "## A copy with each release",
        "",
        f"The project publishes an image only together with a copy of every source named below. It is the asset "
        f"`{asset}` of the GitHub release `v{version}`, in the repository the image's "
        "`org.opencontainers.image.source` label names. It holds this file, Debian's source packages as the "
        "archive serves them (each `.dsc` signed by its maintainer, with the archives it lists), and the Graphviz "
        "and PlantUML source archives as their upstreams publish them. The Dockerfile that built the image is in "
        f"that repository at the tag `v{version}`.",
        "",
        "To check the copy: the release's `SHA256SUMS` states its digest, and `gh attestation verify` checks the "
        "build-provenance attestation the release carries for it. Inside it, `dscverify` checks each `.dsc` "
        "against Debian's keyrings, the `.dsc` states the digest of every archive it lists, and the Graphviz "
        "and PlantUML archives have the digests given below.",
        "",
        f"## Graphviz {GRAPHVIZ_VERSION} (EPL-1.0)",
        "",
        "Built during the image build from the upstream release source:",
        "",
        f"- release: {GRAPHVIZ_RELEASE_URL}",
        f"- source archive: {GRAPHVIZ_TAR_XZ_URL}",
        f"- SHA-256 of that archive, verified by the build: `{GRAPHVIZ_TAR_XZ_SHA256}`",
        "",
        "## Java runtime under /opt/java (GPL-2.0 with the Classpath Exception)",
        "",
        "Cut by `jlink` from the JDK of the Debian package below, keeping the modules PlantUML uses:",
        "",
        f"- {sources.jdk.package} {sources.jdk.version}: {sources.jdk.url}",
        "",
        f"## PlantUML {PLANTUML_VERSION} (GPL-3.0-or-later)",
        "",
        "The jar published to Maven Central for this release:",
        "",
        f"- release: {PLANTUML_RELEASE_URL}",
        f"- source archive of its tag: {PLANTUML_SOURCE_URL}",
        f"- SHA-256 of that archive: `{PLANTUML_SOURCE_SHA256}`",
        "",
        "## Debian packages",
        "",
        "Every Debian package installed in the image, by the source package and version it was built from. "
        "Debian keeps each in its archive at the address given.",
        "",
        "| Source package | Version | Source |",
        "|---|---|---|",
    ]
    lines.extend(f"| {one.package} | {one.version} | {one.url} |" for one in sources.debian)
    return "\n".join(lines) + "\n"


def read_image_sources(jdk_origin: Path) -> ImageSources:  # pragma: no cover — reads the image's package database
    """The sources of the image this runs in: *jdk_origin*, as `jdk-origin` recorded it, and the installed packages.

    The one reading of what an image carries a build of. The statement is written from it, and the release's copy
    of the sources is assembled and checked against it.
    """
    jdk = parse_sources(jdk_origin.read_text(encoding="utf-8"))
    if len(jdk) != 1:
        raise SystemExit(f"{jdk_origin} names {len(jdk)} source packages, not one")
    return ImageSources(jdk=jdk[0], runtime=tuple(_dpkg_sources()))


def _dpkg_sources(*packages: str) -> list[DebianSource]:  # pragma: no cover — subprocess dpkg-query
    """The source packages of *packages*, or of every installed package when none is named."""
    listing = subprocess.run(
        ["dpkg-query", "--show", f"--showformat={DPKG_SOURCE_FORMAT}", *packages],
        check=True, capture_output=True, text=True,
    ).stdout
    return parse_sources(listing)


def _package_owning(path: Path) -> str:  # pragma: no cover — subprocess dpkg-query
    """The installed Debian package that holds *path*, symlinks resolved."""
    owner = subprocess.run(
        ["dpkg-query", "--search", str(path.resolve())], check=True, capture_output=True, text=True,
    ).stdout
    return owner.split(":", 1)[0].strip()


def main(argv: list[str] | None = None) -> int:  # pragma: no cover — reads the image's package database
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    origin = steps.add_parser("jdk-origin", help="record the Debian source package of the JDK whose jlink is on PATH")
    origin.add_argument("--output", type=Path, required=True)
    write = steps.add_parser("write", help="write the statement for the image being built")
    write.add_argument("--jdk-origin", type=Path, required=True, help="what the jdk-origin step recorded")
    write.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.step == "jdk-origin":
        jlink = shutil.which("jlink")
        if jlink is None:
            parser.error("no jlink on PATH")
        recorded = _dpkg_sources(_package_owning(Path(jlink)))
        args.output.write_text(format_sources(recorded), encoding="utf-8")
        return 0
    args.output.write_text(render(read_image_sources(args.jdk_origin), version=product_version()), encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
