"""Where a single write's stage and the live repository meet: its answer readdressed, and its pictures.

`single_write` runs an operation against a staging copy; what the operation answers names the copy, and
what it renders is not reported. These two say what that means for the caller and for the transaction.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TypeVar

from src.application.repo_path_helpers import rendered_path_for
from src.application.repository_confinement import is_within
from src.config.repo_paths import DIAGRAM_CATALOG, DIAGRAMS
from src.infrastructure.write.artifact_write.batch_transaction import location_in_live, path_in_live, text_in_live
from src.infrastructure.write.artifact_write.types import WriteResult

_R = TypeVar("_R", bound=WriteResult)


def in_live(result: _R, staged: Path, live: Path) -> _R:
    """`result`, addressed to the repository the caller knows: the staging copy is gone when it is read."""
    verification = result.verification
    if verification is not None:
        verification = dict(verification)
        if "path" in verification:
            verification["path"] = path_in_live(verification["path"], staged_root=staged, live_root=live)
        verification["issues"] = [
            {**issue, "location": location_in_live(issue.get("location"), staged, live)}
            for issue in verification.get("issues", [])
        ]
    # By its spelling, not its location: a staged file nothing wrote is a link to the live one, and the
    # answer must name the live file either way.
    try:
        path = live / result.path.absolute().relative_to(staged.absolute())
    except ValueError:
        path = result.path
    warnings = [text_in_live(warning, staged, live) for warning in result.warnings]
    return replace(result, path=path, warnings=warnings, verification=verification)


def pictures_of(touched: set[Path], staged: Path) -> set[Path]:
    """The rendered pictures of the diagrams among `touched`.

    A diagram write renders its picture beside the catalogue and does not report it, so the transaction
    would publish the source and leave the picture behind. They belong to the same change: a diagram
    that was written publishes its pictures, and one that is gone takes them with it — a picture named
    here that the stage does not hold is removed from the live repository.
    """
    sources = staged / DIAGRAM_CATALOG / DIAGRAMS
    return {
        rendered_path_for(path, staged, suffix)
        for path in touched if path.suffix in (".puml", ".md") and is_within(path, sources)
        for suffix in (".svg", ".png")
    }
