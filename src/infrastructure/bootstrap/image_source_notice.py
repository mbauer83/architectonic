"""Write the image's statement of where the source of each binary it carries is.

The release workflow publishes the built image, so the project conveys what is in it: Graphviz (EPL-1.0), the
Java runtime cut from Debian's JDK (GPL-2.0 with the Classpath Exception), the PlantUML jar (GPL-3.0-or-later),
and every Debian package of the runtime stage, git among them. Each of those licences asks the distributor to say
where the corresponding source is. This writes that statement into the image at build time, from what the build
used: the Graphviz release and digest `get-diagram-runtime` pins and verifies, the PlantUML version
`get-plantuml` pins, the Debian package the runtime's Java was cut from (recorded in the builder stage, where
that package is installed), and the source package and version of every Debian package the runtime stage holds.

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

from src.infrastructure.bootstrap.get_diagram_runtime import (
    GRAPHVIZ_TAR_XZ_SHA256,
    GRAPHVIZ_TAR_XZ_URL,
    GRAPHVIZ_VERSION,
)
from src.infrastructure.bootstrap.get_plantuml import PLANTUML_VERSION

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


def render(*, jdk: DebianSource, debian: Iterable[DebianSource]) -> str:
    """The statement, for a runtime cut from *jdk* in an image holding the Debian packages built from *debian*."""
    lines = [
        "# Corresponding source",
        "",
        "This image carries the third-party binaries below, unmodified. Each entry names the source they were "
        "built from. `THIRD-PARTY-NOTICES.md` states each component's licence terms, and the licence texts are "
        "in `licenses/texts/`. This file was written when the image was built.",
        "",
        f"## Graphviz {GRAPHVIZ_VERSION} (EPL-1.0)",
        "",
        "Built during the image build from the upstream release source:",
        "",
        f"- release: https://gitlab.com/graphviz/graphviz/-/releases/{GRAPHVIZ_VERSION}",
        f"- source archive: {GRAPHVIZ_TAR_XZ_URL}",
        f"- SHA-256 of that archive, verified by the build: `{GRAPHVIZ_TAR_XZ_SHA256}`",
        "",
        "## Java runtime under /opt/java (GPL-2.0 with the Classpath Exception)",
        "",
        "Cut by `jlink` from the JDK of the Debian package below, keeping the modules PlantUML uses:",
        "",
        f"- {jdk.package} {jdk.version}: {jdk.url}",
        "",
        f"## PlantUML {PLANTUML_VERSION} (GPL-3.0-or-later)",
        "",
        "The jar published to Maven Central for this release:",
        "",
        f"- source: https://github.com/plantuml/plantuml/releases/tag/v{PLANTUML_VERSION}",
        "",
        "## Debian packages",
        "",
        "Every Debian package installed in the image, by the source package and version it was built from. "
        "Debian keeps each in its archive at the address given.",
        "",
        "| Source package | Version | Source |",
        "|---|---|---|",
    ]
    lines.extend(f"| {one.package} | {one.version} | {one.url} |" for one in sorted(set(debian)))
    return "\n".join(lines) + "\n"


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
    jdk = parse_sources(args.jdk_origin.read_text(encoding="utf-8"))
    if len(jdk) != 1:
        parser.error(f"{args.jdk_origin} names {len(jdk)} source packages, not one")
    args.output.write_text(render(jdk=jdk[0], debian=_dpkg_sources()), encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
