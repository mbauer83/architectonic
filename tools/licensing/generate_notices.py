#!/usr/bin/env python
"""Generate THIRD-PARTY-NOTICES.md from the committed license inventories.

Reads ``licenses/{python,npm,native}.json`` (produced by check_licenses.py + the
curated native list) and renders a single top-level notices file: the project's
own license, where the source of every copyleft / weak-copyleft bundled or
invoked component is (GPL/LGPL/EPL/MPL — the legally load-bearing part),
and the full permissive inventory per ecosystem.

Usage:
    generate-notices --write    # regenerate THIRD-PARTY-NOTICES.md
    generate-notices --check    # CI: fail if the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.application.software_update.release import image_source_asset_name  # noqa: E402
from src.infrastructure.bootstrap.get_diagram_runtime import GRAPHVIZ_RELEASE_URL  # noqa: E402
from src.infrastructure.bootstrap.get_plantuml import PLANTUML_RELEASE_URL  # noqa: E402

LICENSES_DIR = REPO_ROOT / "licenses"
NOTICES_PATH = REPO_ROOT / "THIRD-PARTY-NOTICES.md"

#: The upstream release of each native component whose version the code pins, stated where it is pinned. A
#: `native.json` entry for one of these carries no `source_url` of its own.
PINNED_SOURCE_URLS: dict[str, str] = {"PlantUML": PLANTUML_RELEASE_URL, "Graphviz": GRAPHVIZ_RELEASE_URL}

# Corresponding-source pointers for non-native copyleft/weak-copyleft components
# (native components carry their own source_url/obligation in native.json).
_SOURCE_OFFERS: dict[str, dict[str, str]] = {
    "cvss": {
        "source_url": "https://github.com/RedHatProductSecurity/cvss",
        "license_text": "licenses/texts/LGPL-3.0-or-later.txt + licenses/texts/GPL-3.0-or-later.txt",
        "obligation": (
            "Not conveyed by this project: it is a declared dependency that pip/uv installs from "
            "PyPI, so upstream is the distributor. Nothing is vendored and nothing is statically "
            "combined — cvss is an ordinary runtime import from site-packages, replaceable with a "
            "modified build by `pip install` alone. LGPLv3 §4's duties fall on whoever conveys a "
            "work containing the library; a redistributor who vendors or bundles it takes those "
            "on, including §4(a)-(b) notice and license texts."
        ),
    },
}

_COPYLEFT_MARKERS = ("gpl", "lgpl", "epl", "mpl", "mozilla", "eclipse", "lesser general", "general public")


def _load(ecosystem: str) -> dict:
    path = LICENSES_DIR / f"{ecosystem}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def missing_license_texts() -> list[str]:
    """Every `license_text` path an entry points at that is not actually in the tree.

    A notice that cites a text it does not ship discharges nothing, and the failure is silent:
    the generated file looks complete. Checked here so `--check` fails on it in CI.

    A `license_text` that is a URI is satisfied by the URI: some licenses — Creative Commons among
    them — name a hyperlink to the license as one of the ways a redistributor may carry it, and
    citing a link the reader can follow is not the failure this check is for.
    """
    declared: list[str] = []
    for ecosystem in ("python", "npm", "native", "content"):
        for comp in _load(ecosystem)["components"]:
            declared.append(str(comp.get("license_text") or ""))
    declared.extend(str(offer.get("license_text") or "") for offer in _SOURCE_OFFERS.values())
    missing: list[str] = []
    for entry in declared:
        # A component may need several texts (a license plus its exception).
        for rel in (part.strip() for part in entry.split("+") if part.strip()):
            if rel.startswith(("http://", "https://")):
                continue
            if not (REPO_ROOT / rel).is_file():
                missing.append(rel)
    return sorted(set(missing))


def native_source_url(component: dict) -> str:
    """Where *component*'s source is: the pinned release the code states, or the register's own `source_url`."""
    return PINNED_SOURCE_URLS.get(component["name"]) or component["source_url"]


def _is_copyleft(license_text: str) -> bool:
    return any(m in license_text.lower() for m in _COPYLEFT_MARKERS)


def _project_license_line() -> str:
    text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
    return text.splitlines()[0].strip() if text.strip() else "MIT License"


def _render() -> str:
    python = _load("python")
    npm = _load("npm")
    native = _load("native")
    content = _load("content")

    lines: list[str] = []
    lines.append("# Third-Party Notices")
    lines.append("")
    lines.append(
        "Architectonic is distributed under the "
        f"**{_project_license_line()}** (see `LICENSE`). Installing or building it assembles the "
        "third-party components listed below, each under its own license — this file inventories "
        "them and their terms. This file is generated "
        "by `tools/licensing/generate_notices.py` from the committed inventories in `licenses/`; regenerate "
        "with `--write` after any dependency change. Not legal advice."
    )
    lines.append("")

    # ── Copyleft / weak-copyleft: corresponding-source offers (load-bearing) ──
    lines.append("## Copyleft and weak-copyleft components")
    lines.append("")
    lines.append(
        "The source repository carries none of the binaries below. A build fetches each from its own "
        "upstream: the Debian packages through `apt-get`, the Graphviz source from its upstream release, the "
        "PlantUML jar from Maven Central, the Python library from PyPI."
    )
    lines.append("")
    lines.append(
        "**The project also publishes the built image, and that image conveys these binaries.** Each entry "
        "below says what its licence asks of whoever conveys it. Each release carries a copy of the source of "
        f"every third-party binary in its image, as the GitHub release asset `{image_source_asset_name('<version>')}`, "
        "the image-source asset: Debian's source packages as the archive serves them, each `.dsc` signed by its "
        "maintainer, and the Graphviz and PlantUML source archives at the SHA-256 the build pins. The release's "
        "`SHA256SUMS` states the asset's digest, and the release carries a build-provenance attestation for it. "
        "The image carries this file, the licence texts under `licenses/texts/`, and "
        "`licenses/CORRESPONDING-SOURCE.md`, written when the image is built, which names that asset and the exact "
        "source of each binary in it: the Graphviz release and the SHA-256 of its source archive, the Debian "
        "package the Java runtime was cut from, the PlantUML release, and the source package and version of every "
        "Debian package installed."
    )
    lines.append("")
    lines.append(
        "None of these licences reaches Architectonic's own code. The reason differs per component "
        "(separate-process execution, aggregation in an image, an unmodified runtime import), so each entry "
        "states its own. Verbatim licence texts are in `licenses/texts/`. The closing section says what changes "
        "for someone who publishes an image of their own."
    )
    lines.append("")
    for comp in native["components"]:
        if comp.get("obligation") and _is_copyleft(comp["license"]):
            lines.append(f"### {comp['name']} — {comp['license']}")
            lines.append(f"- Version: {comp['version']}")
            lines.append(f"- Exposure: {comp['exposure']}")
            lines.append(f"- Source: {native_source_url(comp)}")
            if comp.get("license_text"):
                lines.append(f"- License text: {comp['license_text']}")
            lines.append(f"- Obligation: {comp['obligation']}")
            lines.append("")
    for comp in python["components"] + npm["components"]:
        if _is_copyleft(comp["license"]) and comp["name"] in _SOURCE_OFFERS:
            offer = _SOURCE_OFFERS[comp["name"]]
            lines.append(f"### {comp['name']} — {comp['license']}")
            lines.append(f"- Version: {comp['version']}")
            lines.append(f"- Source: {offer['source_url']}")
            if offer.get("license_text"):
                lines.append(f"- License text: {offer['license_text']}")
            lines.append(f"- Obligation: {offer['obligation']}")
            lines.append("")

    # ── Full permissive inventory ──
    for title, data in (
        ("Python dependencies", python),
        ("Frontend (npm) dependencies", npm),
        ("Native / system runtime components", native),
    ):
        lines.append(f"## {title} ({data['count']})")
        lines.append("")
        lines.append("| Component | Version | License |")
        lines.append("|---|---|---|")
        for comp in data["components"]:
            lines.append(f"| {comp['name']} | {comp['version'] or '—'} | {comp['license']} |")
        lines.append("")

    lines.extend(_shipped_content_lines(content))
    lines.extend(_redistributor_lines())

    return "\n".join(lines) + "\n"


def _shipped_content_lines(content: dict) -> list[str]:
    """Third-party *content* this project ships in its own source, as against what a build fetches.

    Its own section because the obligation is a different one: nothing here is a dependency, so
    there is no upstream distributing it on the builder's behalf and no separate-process reasoning
    to lean on. What each entry has to say instead is what was reproduced, what is this project's
    own, and what a redistributor carries.
    """
    if not content["components"]:
        return []
    lines = [f"## Shipped content ({content['count']})", ""]
    lines.append(
        "Not dependencies: structures and vocabularies taken from a published work and shipped "
        "inside this project's own source. A package-manifest scan sees none of it, so "
        "`licenses/content.json` is the reviewed inventory and this section is generated from it."
    )
    lines.append("")
    for comp in content["components"]:
        lines.append(f"### {comp['name']} — {comp['license']}")
        lines.append(f"- Version: {comp['version']}")
        lines.append(f"- Ships in: {comp['ships_in']}")
        lines.append(f"- Reproduced: {comp['reproduced']}")
        lines.append(f"- This project's own: {comp['own_work']}")
        lines.append(f"- Source: {comp['source_url']}")
        lines.append(f"- License text: {comp['license_text']}")
        lines.append(f"- Attribution: {comp['attribution']}")
        lines.append(f"- Obligation: {comp['obligation']}")
        lines.append("")
    return lines


def _redistributor_lines() -> list[str]:
    """What publishing an image of one's own means, in proportion.

    The project's published image is covered by the entries above. Someone who builds and publishes their own
    takes on the same position for it; the section marks where that stops being routine: modifying a copyleft
    component, or compiling against one.
    """
    return [
        "## If you publish an image of your own",
        "",
        "An image you build and publish conveys these binaries from you, as the project's image does from the "
        "project. The Dockerfile writes `licenses/CORRESPONDING-SOURCE.md` into every image it builds, so an "
        "unmodified build carries the same statement of where each source is, for the versions it assembled. "
        "Every copyleft component in it is an unmodified upstream package or release whose source stays "
        "retrievable from Debian's archive (snapshot.debian.org), the Graphviz release page or the PlantUML "
        "release.",
        "",
        "GPL-2.0 §3 lists three ways to meet its source terms: source alongside the binary, a written offer valid "
        "for three years, or passing on an offer received, the last only for noncommercial distribution. A pointer "
        "to Debian's archive is not literally one of them, which is why the project's releases carry the source "
        "beside the image. For an image of your own, "
        "`python -m src.infrastructure.bootstrap.image_source_bundle produce --output DIR`, run as root inside it, "
        "assembles the same copy for what your build installed and checks it is complete.",
        "",
        "The cases that need more than this:",
        "",
        "- **You modify a copyleft component** (patch git, change the Graphviz source, repackage the jar). The "
        "corresponding source is then yours, and you must supply it.",
        "- **You compile or link against one** instead of invoking it as a separate process. The separate-process "
        "reasoning in the entries above is what keeps this project's own code out of scope; static combination "
        "changes the answer.",
        "- **A customer or procurement process asks formally** for a written offer, a signed SBOM or an audit.",
        "",
        "Leave the copyleft packages unmodified, pin the base image by digest so the exact source versions stay "
        "identifiable, and keep this file, `licenses/texts/` and `licenses/CORRESPONDING-SOURCE.md` in the image. "
        "The Dockerfile does all three; the Debian packages also carry their own texts under "
        "`/usr/share/doc/*/copyright`.",
        "",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="regenerate THIRD-PARTY-NOTICES.md")
    mode.add_argument("--check", action="store_true", help="CI: fail if the committed file is stale")
    args = parser.parse_args(argv)

    rendered = _render()
    if args.write:
        if missing := missing_license_texts():
            print("refusing to write: license texts cited but not present: " + ", ".join(missing))
            return 1
        NOTICES_PATH.write_text(rendered, encoding="utf-8")
        print(f"wrote {NOTICES_PATH.relative_to(REPO_ROOT)}")
        return 0
    if not NOTICES_PATH.exists():
        print(f"missing {NOTICES_PATH.name} — run generate-notices --write")
        return 1
    if missing := missing_license_texts():
        print("license texts cited by the inventories but not present: " + ", ".join(missing))
        return 1
    if NOTICES_PATH.read_text(encoding="utf-8") != rendered:
        print(f"{NOTICES_PATH.name} is stale — run generate-notices --write and commit")
        return 1
    print(f"{NOTICES_PATH.name} is up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
