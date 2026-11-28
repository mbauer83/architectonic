"""The classifiers of a data-type diagram declared inside the packages that hold them.

A classifier or a package joins at most one package by `dt-package-member` (member → package). PlantUML draws a
package as a frame around what is declared inside its block, so each package's block holds its members — nested
packages in turn — and what no package holds is declared at the top. A package reached a second time (a cycle the
rules refuse, but a stored file may state) is drawn once. A package holding nothing is drawn as a folder: PlantUML
leaves an empty package block out of the picture, and one just added on the canvas must be there to be named and
dropped into.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from src.diagram_types.datatype._relations import safe_alias, safe_text

PACKAGE_MEMBER = "dt-package-member"

type DeclareClassifier = Callable[[dict[str, Any]], list[str]]


def _holder_of(connections: Sequence[Mapping[str, Any]], package_ids: set[str]) -> dict[str, str]:
    """Each member's package: the first membership naming a package on the diagram."""
    holder: dict[str, str] = {}
    for kc in connections:
        member, package = str(kc.get("source") or ""), str(kc.get("target") or "")
        if kc.get("conn_type") == PACKAGE_MEMBER and package in package_ids and member != package:
            holder.setdefault(member, package)
    return holder


def packaged(
    classifiers: Sequence[dict[str, Any]], packages: Sequence[dict[str, Any]],
    connections: Sequence[Mapping[str, Any]], declare: DeclareClassifier,
) -> list[str]:
    """Every classifier declared by `declare`, inside the package blocks that hold it."""
    by_id = {str(package.get("id") or ""): package for package in packages}
    holder = _holder_of(connections, set(by_id))
    drawn: set[str] = set()

    def block(package_id: str) -> list[str]:
        drawn.add(package_id)
        label = safe_text(str(by_id[package_id].get("label") or package_id)).replace('"', "'")
        inside = held(package_id)
        # PlantUML leaves an empty package block out of the picture; a styled one it draws, as a folder.
        style = "" if inside else " <<Folder>>"
        return [f'package "{label}" as {safe_alias(package_id)}{style} {{', *inside, "}", ""]

    def held(package_id: str | None) -> list[str]:
        lines: list[str] = []
        for classifier in classifiers:
            if holder.get(str(classifier.get("id") or "")) == package_id:
                lines.extend((*declare(classifier), ""))
        for inner_id in by_id:
            if holder.get(inner_id) == package_id and inner_id not in drawn:
                lines.extend(block(inner_id))
        return lines

    top = held(None)
    # A package only a cycle holds is drawn at the top, with what it holds.
    top.extend(line for package_id in by_id if package_id not in drawn for line in block(package_id))
    return top
