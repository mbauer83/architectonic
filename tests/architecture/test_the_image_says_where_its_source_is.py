"""The published image carries its notices, the licence texts, and where the source of each binary in it is.

The release workflow publishes the image, so the project conveys the Graphviz, the Java runtime, the PlantUML jar
and the Debian packages in it. The image carries `THIRD-PARTY-NOTICES.md` and `licenses/texts/`, and a statement
written at build time (`image_source_notice`) naming the exact source of each: the Graphviz release and the digest
the build verified, the Debian package the Java runtime was cut from, the PlantUML release, and every Debian
package of the runtime stage. This holds the Dockerfile to writing it, and the statement to naming what it must.
"""

from __future__ import annotations

import json
import re

from src.infrastructure.bootstrap import image_source_notice as notice
from src.infrastructure.bootstrap.get_diagram_runtime import GRAPHVIZ_TAR_XZ_SHA256, GRAPHVIZ_VERSION
from src.infrastructure.bootstrap.get_plantuml import PLANTUML_SOURCE_SHA256, PLANTUML_VERSION
from tests.support.dockerfile_stages import stage as _stage
from tests.support.source_paths import REPO_ROOT
from tools.licensing.generate_notices import PINNED_SOURCE_URLS, native_source_url

_MODULE = "src.infrastructure.bootstrap.image_source_notice"


def test_the_runtime_carries_the_notices_and_the_licence_texts() -> None:
    runtime = _stage("runtime")
    assert re.search(r"^COPY\s+LICENSE\s+THIRD-PARTY-NOTICES\.md\s+/app/\s*$", runtime, re.MULTILINE)
    assert re.search(r"^COPY\s+licenses/texts/\s+/app/licenses/texts/\s*$", runtime, re.MULTILINE)


def test_every_licence_text_the_register_cites_is_under_the_copied_directory() -> None:
    register = json.loads((REPO_ROOT / "licenses" / "native.json").read_text(encoding="utf-8"))
    cited = [part.strip() for one in register["components"] for part in str(one.get("license_text") or "").split("+")]
    local = [path for path in cited if path and not path.startswith(("http://", "https://"))]
    assert local
    assert all(path.startswith("licenses/texts/") and (REPO_ROOT / path).is_file() for path in local), local


def test_the_builder_records_the_package_its_java_was_cut_from() -> None:
    builder = _stage("builder")
    jlink = builder.index("jlink ")
    origin = re.search(rf"{re.escape(_MODULE)}\s+jdk-origin\s+--output\s+/opt/java/\S+", builder)
    assert origin is not None and origin.start() > jlink
    assert "COPY --from=builder /opt/java /opt/java" in _stage("runtime")


def test_the_runtime_writes_the_statement_after_its_last_package_install_and_before_it_drops_root() -> None:
    runtime = _stage("runtime")
    written = re.search(
        rf"{re.escape(_MODULE)}\s+write\s+--jdk-origin\s+/opt/java/\S+[\s\\]+--output\s+/app/licenses/CORRESPONDING-SOURCE\.md",
        runtime,
    )
    assert written is not None
    assert written.start() > runtime.rindex("apt-get install")
    assert written.start() > runtime.index("COPY src/ /app/src/")
    assert written.start() < runtime.index("\nUSER ")


def test_the_statement_names_the_source_of_each_conveyed_binary() -> None:
    jdk = notice.DebianSource("openjdk-21", "21.0.9+10-1~deb13u1")
    sources = notice.ImageSources(jdk=jdk, runtime=(notice.DebianSource("git", "1:2.47.3-0+deb13u1"), jdk))
    text = notice.render(sources, version="9.9.9")
    assert f"Graphviz {GRAPHVIZ_VERSION}" in text and GRAPHVIZ_TAR_XZ_SHA256 in text
    assert f"/releases/tag/v{PLANTUML_VERSION}" in text and PLANTUML_SOURCE_SHA256 in text
    assert text.count("| openjdk-21 |") == 1, "the JDK's source package is listed once"
    assert "https://snapshot.debian.org/package/openjdk-21/21.0.9%2B10-1~deb13u1/" in text
    assert "| git | 1:2.47.3-0+deb13u1 | https://snapshot.debian.org/package/git/1%3A2.47.3-0%2Bdeb13u1/ |" in text


def test_what_the_builder_records_is_what_the_runtime_reads() -> None:
    """The round trip over what `dpkg-query` may answer: an epoch, a `+` and a `~`, a package listed twice."""
    sources = [
        notice.DebianSource("git", "1:2.47.3-0+deb13u1"), notice.DebianSource("openjdk-21", "21.0.9+10-1~deb13u1"),
    ]
    assert notice.parse_sources(notice.format_sources(sources)) == sources
    assert notice.parse_sources(notice.format_sources([*sources, sources[0]])) == sources


def test_each_pinned_release_url_is_written_once_where_its_version_is_pinned() -> None:
    """`native.json` names no release URL the code pins; the notices take it from the code, as the image does."""
    register = json.loads((REPO_ROOT / "licenses" / "native.json").read_text(encoding="utf-8"))
    by_name = {one["name"]: one for one in register["components"]}
    assert set(PINNED_SOURCE_URLS) <= set(by_name)
    for name, url in PINNED_SOURCE_URLS.items():
        assert "source_url" not in by_name[name], f"native.json spells {name}'s release URL a second time"
        assert url not in json.dumps(register)
        assert native_source_url(by_name[name]) == url
    jdk = notice.DebianSource("openjdk-21", "21")
    statement = notice.render(notice.ImageSources(jdk=jdk, runtime=()), version="9.9.9")
    assert all(url in statement for url in PINNED_SOURCE_URLS.values())
