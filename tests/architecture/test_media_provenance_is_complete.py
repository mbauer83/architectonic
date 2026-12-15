"""Every captured figure in `docs/media` carries its provenance, and every record names a real file.

`docs/media/manifest.json` records how each figure was produced — the route, the parameters, the
viewport, the capture tool and the file's digest. It is written by the media suite, which is **not in
CI**: nothing else looks at it, so a manifest that loses entries ships silently.

**It has lost them twice, two different ways.** The first was a preflight reset guarded on the media
project being *configured* rather than selected, which cleared the file to `[]` on any run of another
project — forty-three figures' provenance, gone. The second was the fix for that, which started the
file again at a run's first capture: correct for one run that shoots everything and wrong for a
filtered one, where `playwright test --project=media -g "one test"` left a single record in place of
thirty-six, with the figures themselves untouched and nothing to notice.

The writer now adds a capture to what is recorded (`tools/gui/tests/media/manifest.ts`), because the
figures come from more than one run: the single-user backend for most, a deployment that serves
accounts for the pages only it has. A record carried over from an earlier run is only as good as its
digest, so the invariants live here. Hand-authored figures — diagrams drawn for the docs rather than
screenshotted from the product — have no capture to record and are named below; everything else must
be accounted for, and every record must be of the bytes on disk.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

_MEDIA = Path(__file__).resolve().parents[2] / "docs" / "media"
_MANIFEST = _MEDIA / "manifest.json"

#: Figures authored by hand rather than captured from the running product, so no capture records them.
#: A file joins this set only when it is genuinely drawn; a *captured* figure listed here would hide
#: exactly the loss this gate exists to catch.
_HAND_AUTHORED = frozenset({
    "assurance-why-motivation-chain.svg",
    "how-it-fits.svg",
    "logo-mark-dark.svg",
    "logo-mark.svg",
    "motivation-core-trade-off.svg",
    "motivation-forces.svg",
    "motivation-goals-outcomes.svg",
    "motivation-story.svg",
    "scratchpad-hero.png",
})

_FIGURE_SUFFIXES = (".png", ".gif", ".svg")


def _recorded() -> dict[str, dict]:
    entries = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    return {entry["output_path"].rsplit("/", 1)[-1]: entry for entry in entries}


def _figures() -> set[str]:
    return {p.name for p in _MEDIA.iterdir() if p.suffix in _FIGURE_SUFFIXES}


def test_every_captured_figure_has_its_provenance() -> None:
    """The direction that catches a truncated manifest: figures on disk with no record."""
    missing = sorted(_figures() - _HAND_AUTHORED - set(_recorded()))

    assert missing == [], (
        "these figures have no provenance record. Shoot them with the media spec that owns them "
        f"rather than adding entries by hand: {missing}"
    )


def test_every_record_names_a_figure_that_exists() -> None:
    """The other direction: a record left behind by a figure that was renamed or removed."""
    stranded = sorted(set(_recorded()) - _figures())

    assert stranded == [], (
        f"these records name figures that are not in docs/media: {stranded}"
    )


def test_a_hand_authored_figure_is_not_also_captured() -> None:
    """The allowlist is for figures no capture produces. One that *is* captured would be excused from
    the check above for no reason, and its provenance could then go missing unnoticed."""
    both = sorted(_HAND_AUTHORED & set(_recorded()))

    assert both == [], (
        f"these are recorded as captures, so they do not belong in the hand-authored set: {both}"
    )


def test_the_allowlist_names_only_figures_that_are_there() -> None:
    """A name left in the set after its figure went keeps a hole open for a future figure of that
    name to fall through."""
    absent = sorted(_HAND_AUTHORED - _figures())

    assert absent == [], f"these are excused but no longer exist: {absent}"


def test_each_record_carries_what_makes_it_provenance() -> None:
    """A record with no digest or no route is a row, not evidence."""
    thin = sorted(
        name for name, entry in _recorded().items()
        if not entry.get("sha256") or not entry.get("output_path")
    )

    assert thin == [], f"these records carry no digest or no path: {thin}"


def test_each_record_is_of_the_bytes_on_disk() -> None:
    """A capture adds to the manifest and leaves the other records alone, so a record outlives the run
    that wrote it. It stays true only while the file is the one that run shot: a figure replaced by
    hand, or by a tool that does not record, keeps a record of a picture that no longer exists."""
    stale = sorted(
        name for name, entry in _recorded().items()
        if (_MEDIA / name).is_file()
        and hashlib.sha256((_MEDIA / name).read_bytes()).hexdigest() != entry.get("sha256")
    )

    assert stale == [], (
        "these figures are not the files their records describe. Shoot them again with the media "
        f"spec that owns them: {stale}"
    )
