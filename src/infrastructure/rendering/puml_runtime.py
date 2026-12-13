"""Ephemeral PlantUML and diagram-owned SVG rendering runtime."""

from __future__ import annotations

import base64
import tempfile
import time
from collections.abc import Callable
from fnmatch import fnmatch
from pathlib import Path

from src.application.plantuml_drawing import Drawn, NotDrawn, PictureFormat, WhyNotDrawn
from src.application.plantuml_pictures import DRAWN, picture_key
from src.config.repo_paths import DIAGRAM_CATALOG, DIAGRAMS
from src.infrastructure.diagram_type_registry import get_diagram_type
from src.infrastructure.rendering import plantuml_runner
from src.infrastructure.rendering.drawn_crash import LAYOUT_FAILURE, RECOVERIES, drew_a_crash
from src.infrastructure.rendering.laid_out_rendering import (
    AS_DRAWN,
    Finishing,
    NoCanvasSizeError,
    finished_picture,
    png_like_plantuml,
)
from src.infrastructure.rendering.native_svg import render_native_svg
from src.infrastructure.rendering.plantuml_runner import render_settings
from src.infrastructure.rendering.puml_safety import strip_leading_puml_frontmatter, strip_startuml_name
from src.infrastructure.rendering.svg_to_png import RasteriseFailedError

#: How the scratch files earlier versions wrote *into* the diagram catalog were named. A render now
#: hands PlantUML its input over a pipe (`plantuml_runner`), so nothing creates one any more; a
#: catalog can still hold one a killed render of an earlier version left, and the sweep below and the
#: walks that skip such a file recognise it by this name.
_TEMP_PREFIX = tempfile.gettempprefix()
_TEMP_SUFFIX = ".puml"
RENDER_TEMP_GLOB = f"{_TEMP_PREFIX}*{_TEMP_SUFFIX}"


def is_render_scratch(path: Path) -> bool:
    """Whether *path* is one of the renderer's scratch files rather than repository content.

    Anything walking the catalog's ``*.puml`` has to ask: renders overlap with everything else, so a
    scratch file can exist when a walk lists the directory and be gone by the time the walk reads it.
    Asked through the same convention the sweep uses, so a walk cannot drift from what it removes.
    """
    return fnmatch(path.name, RENDER_TEMP_GLOB)


#: How long a scratch file may live before it is assumed abandoned. Comfortably above the 60 s render
#: budget, so a render of an earlier version still running is never swept out from under itself.
_ABANDONED_AFTER_S = 300.0

#: What each requested format's bytes actually are. Stated so a caller setting a `Content-Type` asks
#: the render what it produced rather than assuming the format it asked for — the two differ for a
#: diagram type with a native SVG renderer.
_MEDIA_TYPES = {"svg": "image/svg+xml", "png": "image/png"}


def discard_abandoned_render_temp_files(diagram_dir: Path, *, now: float | None = None) -> list[Path]:
    """Remove scratch files a render of an earlier version left behind, and report what was removed.

    Those renders wrote their input into the diagram catalog and unlinked it in a `finally`, which
    covers returning and raising but not being killed — SIGKILL or an OOM kill skipped it and orphaned
    the file where a later `git add -A` could commit it as if it were a diagram. That happened.

    Best-effort by construction: a file that vanishes underneath us, or that this process may not
    remove, is somebody else's business and must not fail the render that called this.
    """
    reference = now if now is not None else time.time()
    discarded: list[Path] = []
    for candidate in diagram_dir.glob(RENDER_TEMP_GLOB):
        try:
            if reference - candidate.stat().st_mtime <= _ABANDONED_AFTER_S:
                continue
            candidate.unlink()
        except OSError:
            continue
        discarded.append(candidate)
    return discarded


def _prepare_body(puml_body: str, repo_root: Path, diagram_type: str | None) -> str:
    body = strip_leading_puml_frontmatter(puml_body)
    body = strip_startuml_name(body)
    if diagram_type is None:
        return body
    return get_diagram_type(diagram_type).renderer.inject_includes(body, repo_root)


def render_puml_bytes(
    puml_body: str,
    repo_root: Path,
    fmt: PictureFormat,
    diagram_type: str | None,
    *,
    restyle_prepared: Callable[[str], str] | None = None,
    finishing: Finishing = AS_DRAWN,
) -> tuple[bytes | None, str, list[str]]:
    """Render *puml_body* and return the image **bytes**, the media type they are, and any warnings.

    The bytes, not a data URL. A data URL is one caller's packaging — the GUI preview's — and while
    that was the only caller it could sit in here harmlessly. It stopped being harmless when a reader
    could download an ad-hoc rendering: a caller needing PNG bytes would either have to decode the
    base64 this function had just encoded, or reach around it into the subprocess. Both are the shape
    of workaround this repository refuses, so the layer that has the bytes hands them over and
    `render_puml_preview` does the encoding it wants.

    The media type is returned rather than inferred from *fmt* because the two can differ: a diagram
    type with a native SVG renderer answers a PNG request with SVG, which was already true and is now
    *sayable*. A caller that sets a `Content-Type` from `fmt` alone would have mislabelled those bytes.

    *finishing* is how a stored diagram's picture is finished after PlantUML (`laid_out_rendering`): its
    relation notation corrected and, where it states a layout, composed again from it. A PNG of a picture
    that may be redrawn so is rasterised from the finished SVG. Where GraphViz crashes laying the body out,
    what is drawn is its first recovery that GraphViz can lay out, with a warning saying what it gave up
    (`source_to_draw`).
    """
    from src.application.puml_directive_policy import find_unsafe_puml_directives

    diag_dir = repo_root / DIAGRAM_CATALOG / DIAGRAMS
    if not diag_dir.exists():
        return None, _MEDIA_TYPES[fmt], [f"Diagram directory not found: {diag_dir}"]
    # Before anything can return early: a machine that has switched to native SVG, or that has no
    # PlantUML jar, still carries whatever an earlier version's killed render left behind and is still
    # one `git add -A` away from committing it.
    discard_abandoned_render_temp_files(diag_dir)
    render_body = _prepare_body(puml_body, repo_root, diagram_type)
    # Every on-demand render — previews, reading lenses, bodies that arrived through git — is checked
    # here, on the prepared bytes, which are the bytes PlantUML would be given.
    if offenders := find_unsafe_puml_directives(render_body):
        refusal = f"Render refused: the body references a file, URL or environment value ({offenders[0]})"
        return None, _MEDIA_TYPES[fmt], [refusal]
    # A reading gets its say *after* preparation, and it has to. Preparation restates every stereotype
    # declaration from the ontology — that is the rule keeping one owner for what a kind looks like —
    # so a reading that re-declared a stereotype earlier in the body would have its colour rewritten
    # back. Measured: an appended declaration survives as a block and loses its fill. This is the one
    # point at which a body is final, so it is where a reading that speaks in declarations is applied.
    if restyle_prepared is not None:
        render_body = restyle_prepared(render_body)
    if (native_svg := render_native_svg(render_body, diagram_type)) is not None:
        # Answered in SVG whatever was asked for: this diagram type renders natively and there is no
        # PNG to produce. Saying so in the media type is the whole reason it is returned.
        return native_svg.encode("utf-8"), "image/svg+xml", []

    if not finishing.redraws:
        return _drawn_recovering(render_body, fmt)
    plantuml_svg, _media_type, warnings = _drawn_recovering(render_body, "svg")
    if plantuml_svg is None:
        return None, _MEDIA_TYPES[fmt], warnings
    svg, finishing_warnings = finished_picture(plantuml_svg.decode("utf-8"), finishing)
    if fmt == "svg":
        return svg.encode("utf-8"), _MEDIA_TYPES["svg"], [*warnings, *finishing_warnings]
    try:
        return png_like_plantuml(svg), _MEDIA_TYPES["png"], [*warnings, *finishing_warnings]
    except (RasteriseFailedError, NoCanvasSizeError) as exc:
        return None, _MEDIA_TYPES["png"], [f"PNG render failed: {exc}"]


def plantuml_picture_key(render_body: str, fmt: PictureFormat) -> str | None:
    """What decides the picture PlantUML draws of a prepared body in *fmt* (`plantuml_pictures`): every
    render of a prepared body keeps and finds its picture by this, so one drawing serves them all."""
    from src.application.verification.artifact_verifier_syntax import (  # noqa: PLC0415
        find_graphviz_dot,
        find_plantuml_jar,
        resolve_java_executable,
    )

    settings, system_properties = render_settings(fmt)
    return picture_key(
        render_body, *settings, *system_properties, jar=find_plantuml_jar(), dot=find_graphviz_dot(),
        java=resolve_java_executable(),
    )


def _drawn_by_plantuml(render_body: str, fmt: PictureFormat) -> tuple[bytes | None, str, list[str]]:
    """What PlantUML draws for a prepared body, in *fmt*, with its media type and any warnings."""
    key = plantuml_picture_key(render_body, fmt)
    if DRAWN.crashed(key):
        return None, _MEDIA_TYPES[fmt], [LAYOUT_FAILURE]
    if (drawn := DRAWN.recall(key)) is not None:
        return drawn, _MEDIA_TYPES[fmt], []
    match plantuml_runner.PLANTUML.draw(render_body, fmt):
        case NotDrawn(why=WhyNotDrawn.NO_PLANTUML):
            return None, _MEDIA_TYPES[fmt], ["plantuml.jar not found; render skipped"]
        case NotDrawn() as failed:
            return None, _MEDIA_TYPES[fmt], [f"Render error: {failed.reason}"]
        case Drawn(refusals=(first, *_), diagnostics=said):
            return None, _MEDIA_TYPES[fmt], [f"PlantUML render failed: {first.message} {said[:300]}".rstrip()]
        case Drawn(picture=bytes() as picture, diagnostics=said) if drew_a_crash(picture, said, fmt):
            DRAWN.keep_crash(key)
            return None, _MEDIA_TYPES[fmt], [LAYOUT_FAILURE]
        case Drawn(picture=bytes() as picture):
            DRAWN.keep(key, picture)
            return picture, _MEDIA_TYPES[fmt], []
    return None, _MEDIA_TYPES[fmt], [f"PlantUML produced no {fmt.upper()} output"]


def _crashes(render_body: str) -> bool:
    """Whether GraphViz crashes laying out a prepared body: read in SVG, the one format that always says."""
    _picture, _media_type, warnings = _drawn_by_plantuml(render_body, "svg")
    return LAYOUT_FAILURE in warnings


def recovered_from_a_crash(render_body: str) -> tuple[str, str] | None:
    """For a prepared body GraphViz crashed laying out: its first recovery GraphViz can lay out
    (`drawn_crash.RECOVERIES`) and what that gave up, or None where none can be. Its SVG is then kept
    (`plantuml_pictures`), so drawing it costs nothing more."""
    for recover, said in RECOVERIES:
        if not _crashes(recovered := recover(render_body)):
            return recovered, said
    return None


def source_to_draw(render_body: str) -> tuple[str, str | None]:
    """What to draw for a prepared body, and what a reader is told of it: the body itself, or where GraphViz
    crashes laying it out, its first recovery and what that gave up. Where none can be laid out, the body
    itself, whose drawing then reports the crash.

    For a render in a format whose picture cannot say it is a crash: the verdict is read in SVG. Each drawing
    is kept by its source (`plantuml_pictures`), crashes included, so a body drawn in SVG before is not
    drawn again to ask, and one that crashed is drawn from its recovery on the next request at once.
    """
    if not _crashes(render_body):
        return render_body, None
    return recovered_from_a_crash(render_body) or (render_body, None)


def _drawn_recovering(render_body: str, fmt: PictureFormat) -> tuple[bytes | None, str, list[str]]:
    """What PlantUML draws in *fmt* for a prepared body, or for its recovery where GraphViz crashes on it.

    Every on-demand render draws through here, so no path can lose a picture to a crash another recovers
    from. Drawn in SVG first, the one format that always says it crashed, and then in *fmt*.
    """
    verdict = _drawn_by_plantuml(render_body, "svg")
    if LAYOUT_FAILURE not in verdict[2]:
        return verdict if fmt == "svg" else _drawn_by_plantuml(render_body, fmt)
    if (recovered := recovered_from_a_crash(render_body)) is None:
        return None, _MEDIA_TYPES[fmt], verdict[2]
    source, said = recovered
    picture, media_type, warnings = _drawn_by_plantuml(source, fmt)
    return picture, media_type, ([said, *warnings] if picture is not None else warnings)


def render_puml_preview(
    puml_body: str,
    repo_root: Path,
    diagram_type: str | None = None,
) -> tuple[str | None, list[str]]:
    """Render a diagram to an image data URL for GUI preview.

    The media type comes from the render rather than from the request. Drawn as SVG: drawn as PNG, a
    crash that prints nothing to stderr once reached the page as the diagram's picture, with no warning.
    """
    image, media_type, warnings = render_puml_bytes(puml_body, repo_root, "svg", diagram_type)
    if image is None:
        return None, warnings
    return f"data:{media_type};base64,{base64.b64encode(image).decode()}", warnings


def render_puml_svg(
    puml_body: str,
    repo_root: Path,
    diagram_type: str | None = None,
    *,
    restyle_prepared: Callable[[str], str] | None = None,
    finishing: Finishing = AS_DRAWN,
) -> tuple[str | None, list[str]]:
    """Render a diagram to SVG; *finishing* as `render_puml_bytes` says."""
    image, _media_type, warnings = render_puml_bytes(
        puml_body, repo_root, "svg", diagram_type, restyle_prepared=restyle_prepared, finishing=finishing,
    )
    return (None if image is None else image.decode("utf-8")), warnings
