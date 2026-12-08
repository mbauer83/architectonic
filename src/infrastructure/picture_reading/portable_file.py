"""A portable diagram file: one HTML document holding the picture, what it draws, the reader, and its own policy.

The file is opened from disk, where the policy the product serves its pages under does not reach. So it
carries one of its own, as strict as the file allows: nothing is fetched (`default-src 'none'`), the one
script that runs is the bundled reader, named by its hash, and the one stylesheet likewise. A script a
stored body might have smuggled past the picture's rebuilding would still not run: it is not the reader.

What the file holds beside the picture is JSON in a `<script type="application/json">`, which no browser
executes. Stored text cannot end that element: `<`, `>` and `&` are written as JSON escapes, so a name
spelled `</script>` stays a name. Every piece of text the head and the foot show is HTML-escaped, and so is
every value of the metadata: an exporter's display name and a repository's name are text someone typed.

The reader is the GUI's own (`tools/gui/src/portableReader/`), built as a second entry without Vue; this
module does not know what it does, only that it is a script and a stylesheet.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import asdict, dataclass
from html import escape
from pathlib import Path

from src.domain.diagrams.portable_reading import DRAWN_RELATIONS_ONLY, PortableReading, PortableStamp, stamp_line
from src.infrastructure.backend.gui_dist import gui_dist

#: What the file's own metadata names are prefixed with.
_META_PREFIX = "architectonic:"

#: Where the GUI build writes the reader, under its `dist`.
READER_DIRECTORY = "portable-reader"


@dataclass(frozen=True, slots=True)
class ReaderBundle:
    """The reader as the GUI build wrote it: one script, one stylesheet."""

    script: str
    style: str


class ReaderNotBuilt(LookupError):
    """The GUI has not been built, so there is no reader to put in a file."""


def reader_bundle(dist: Path | None = None) -> ReaderBundle:
    """The reader the GUI build wrote; `ReaderNotBuilt` where there is none."""
    directory = (dist or gui_dist()) / READER_DIRECTORY
    try:
        bundle = ReaderBundle(
            script=(directory / "reader.js").read_text(encoding="utf-8"),
            style=(directory / "reader.css").read_text(encoding="utf-8"),
        )
    except OSError as missing:
        raise ReaderNotBuilt(
            "The portable reader is not built. Build the GUI (npm run build in tools/gui) and try again."
        ) from missing
    # Written into the document as element content, so neither may end its own element.
    if "</script" in bundle.script.lower() or "</style" in bundle.style.lower():
        raise ReaderNotBuilt("The built portable reader would end its own element; it cannot be embedded.")
    return bundle


def content_policy(bundle: ReaderBundle) -> str:
    """The file's content security policy: nothing fetched, only the bundled reader and its stylesheet run."""
    return "; ".join((
        "default-src 'none'",
        f"script-src '{_hash(bundle.script)}'",
        f"style-src-elem '{_hash(bundle.style)}'",
        # The picture is drawn with presentation in `style` attributes; an attribute cannot run script,
        # and with nothing fetchable a `url()` in one reaches nothing.
        "style-src-attr 'unsafe-inline'",
        "img-src data:",
        "base-uri 'none'",
        "form-action 'none'",
    ))


def portable_file(reading: PortableReading, picture: str, bundle: ReaderBundle) -> str:
    """The HTML document of a portable file."""
    title = escape(reading.diagram_name)
    marking = (
        f'<p class="pr-marking">{escape(reading.classification)}</p>' if reading.classification else ""
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{escape(content_policy(bundle))}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="referrer" content="no-referrer">'
        f"{stamp_metadata(reading.stamp)}"
        f"<title>{title}</title>"
        f"<style>{bundle.style}</style>"
        "</head><body>"
        f'<header class="pr-head">{marking}<h1>{title}</h1>'
        f'<p class="pr-terms">From diagram {escape(reading.diagram_id)}. '
        f"{escape(DRAWN_RELATIONS_ONLY)}</p></header>"
        f'<main class="pr-main"><div class="pr-picture svg-wrap" id="pr-picture" tabindex="0">{picture}</div>'
        '<aside class="pr-panel" id="pr-panel" aria-live="polite"></aside></main>'
        f'<footer class="pr-stamp">{escape(stamp_line(reading.stamp))}</footer>'
        f'<script type="application/json" id="pr-data">{reading_json(reading)}</script>'
        f"<script>{bundle.script}</script>"
        "</body></html>\n"
    )


def stamp_metadata(stamp: PortableStamp) -> str:
    """The stamp as the file's metadata states it: what its foot shows, and the decision-log entry."""
    stated = (
        ("exported-at", stamp.exported_at),
        ("exported-from", stamp.source),
        ("product-version", stamp.product_version),
        ("exported-by", stamp.exported_by),
        ("decision-log-entry", stamp.decision_entry),
    )
    return "".join(
        f'<meta name="{_META_PREFIX}{name}" content="{escape(value)}">' for name, value in stated if value
    )


def reading_json(reading: PortableReading) -> str:
    """*reading* as JSON that cannot end the element it is written into."""
    text = json.dumps(asdict(reading), ensure_ascii=False, separators=(",", ":"))
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def _hash(source: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(source.encode("utf-8")).digest()).decode("ascii")
