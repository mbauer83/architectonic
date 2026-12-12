"""A portable file is opened from disk, where no served policy reaches: it carries its own, and its text stays text.

XC4: the picture is rebuilt from an allow-list — PlantUML's embedded source, comments and source lines, and
anything a stored body or an icon could run or fetch, do not survive; what the reader maps by does.
XC5: stored text cannot end the element the file's data is written into.
XC6: the policy lets exactly the bundled reader run, by its hash, and fetches nothing.
XC10: the file states its terms.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from src.domain.diagrams.portable_reading import DRAWN_RELATIONS_ONLY, PortableElement, PortableReading, PortableStamp
from src.infrastructure.picture_reading.portable_file import (
    ReaderBundle,
    ReaderNotBuilt,
    content_policy,
    portable_file,
    reader_bundle,
)
from src.infrastructure.picture_reading.portable_picture import portable_picture
from tests.support.rendered_pictures import RenderedModel, plantuml_available

_SVG = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
_HOSTILE = '</script><script>alert(1)</script><img src=x onerror=alert(2)>&amp;'
_BUNDLE = ReaderBundle(script="document.title='reader';", style=".pr-head{color:red}")


def _picture(body: str) -> str:
    return portable_picture(
        f"<svg {_SVG} width='10' height='10' viewBox='0 0 10 10'><?plantuml-src SECRET?>{body}</svg>".encode()
    )


@pytest.mark.parametrize("body", [
    "<!--cluster SECRET--><rect width='1' height='1'/>",
    "<g data-source-line='12'><rect width='1' height='1'/></g>",
    "<script>alert(1)</script>",
    "<foreignObject><div xmlns='http://www.w3.org/1999/xhtml'>x</div></foreignObject>",
    "<rect width='1' height='1' onclick='alert(1)'/>",
    "<a href='javascript:alert(1)'><text>x</text></a>",
    "<a href='https://example.com/'><text>x</text></a>",
    "<image href='https://example.com/x.png' width='5' height='5'/>",
    "<rect fill='url(https://example.com/x)'/>",
    "<style>@import url(https://example.com/x.css);</style>",
])
def test_nothing_the_picture_could_run_fetch_or_tell_of_its_source_survives(body: str) -> None:
    markup = _picture(body)

    for gone in ("SECRET", "plantuml", "<!--", "data-source-line", "script", "foreignObject", "onclick",
                 "javascript", "example.com", "@import"):
        assert gone not in markup, (gone, markup)


def test_the_sentinel_link_and_the_title_the_reader_maps_by_survive() -> None:
    markup = _picture("<g id='elem_A'><title>A</title><a href='arch://FNC@1.a.step'><text>Step</text></a></g>")

    assert 'href="arch://FNC@1.a.step"' in markup
    assert "<title>A</title>" in markup


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_drawn_picture_keeps_everything_its_elements_are_found_by(rendered_model_original: RenderedModel) -> None:
    drawn = rendered_model_original.scenes["top-to-bottom"].svg
    assert "plantuml-src" in drawn, "the premise: PlantUML writes its source into the picture"

    markup = portable_picture(drawn.encode())

    assert "plantuml-src" not in markup and "data-source-line" not in markup and "<!--" not in markup
    for marker in ("data-qualified-name=", "data-entity-1=", "data-entity-2=", ' id="'):
        assert drawn.count(marker) == markup.count(marker) > 0, marker
    assert "data:image/png;base64," in markup, "the broker's icon is kept, re-encoded, inside the file"


STAMP = PortableStamp(
    exported_at="2026-12-08T10:00:00Z", source="ENG-A", product_version="0.14.0", exported_by=None,
    decision_entry=None,
)


def _reading(name: str = "Order System", classification: str | None = None) -> PortableReading:
    return PortableReading(
        diagram_id="ARC@1.x.view", diagram_name=name, diagram_type="archimate-layered",
        classification=classification, stamp=STAMP,
        elements=(PortableElement(
            artifact_id="APP@1.a.orders", name=name, artifact_type="application-component",
            summary=name, attributes={"owner": name}, display_alias="APP_a",
        ),),
        relations=(), diagram_entities={}, reading=None,
    )


class _Scripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.scripts: list[tuple[dict[str, str | None], str]] = []
        self.policy = ""
        self._open: dict[str, str | None] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self._open = dict(attrs)
            self.scripts.append((self._open, ""))
        if tag == "meta" and dict(attrs).get("http-equiv") == "Content-Security-Policy":
            self.policy = dict(attrs).get("content") or ""

    def handle_data(self, data: str) -> None:
        if self._open is not None:
            attrs, text = self.scripts[-1]
            self.scripts[-1] = (attrs, text + data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._open = None


def _parsed(document: str) -> _Scripts:
    parser = _Scripts()
    parser.feed(document)
    return parser


def test_stored_text_cannot_end_the_data_element_or_open_markup() -> None:
    document = portable_file(_reading(_HOSTILE), "<svg/>", _BUNDLE)
    parsed = _parsed(document)

    assert [attrs.get("type") for attrs, _ in parsed.scripts] == ["application/json", None]
    data = json.loads(parsed.scripts[0][1])
    assert data["elements"][0]["name"] == _HOSTILE
    assert data["diagram_name"] == _HOSTILE
    assert parsed.scripts[1][1] == _BUNDLE.script
    assert "<img" not in document.replace("&lt;img", "")


def test_the_policy_runs_the_bundled_reader_by_its_hash_and_fetches_nothing() -> None:
    policy = _parsed(portable_file(_reading(), "<svg/>", _BUNDLE)).policy
    directives = dict(part.strip().split(" ", 1) for part in policy.split(";"))

    digest = base64.b64encode(hashlib.sha256(_BUNDLE.script.encode()).digest()).decode()
    assert directives["default-src"] == "'none'"
    assert directives["script-src"] == f"'sha256-{digest}'"
    assert "unsafe" not in directives["script-src"] and "unsafe" not in directives["style-src-elem"]
    assert directives["img-src"] == "data:"
    assert directives["base-uri"] == directives["form-action"] == "'none'"
    assert policy == content_policy(_BUNDLE)


def test_the_file_states_its_terms() -> None:
    document = portable_file(_reading(classification="TLP:GREEN"), "<svg/>", _BUNDLE)

    assert re.search(r"From diagram ARC@1\.x\.view", document)
    assert "Exported 2026-12-08T10:00:00Z from ENG-A, version 0.14.0." in document
    assert DRAWN_RELATIONS_ONLY in document
    assert '<p class="pr-marking">TLP:GREEN</p>' in document


def test_a_reader_that_would_end_its_own_element_is_refused(tmp_path: Path) -> None:
    directory = tmp_path / "portable-reader"
    directory.mkdir()
    (directory / "reader.js").write_text("var s='</script><script>alert(1)';", encoding="utf-8")
    (directory / "reader.css").write_text("", encoding="utf-8")

    with pytest.raises(ReaderNotBuilt):
        reader_bundle(tmp_path)


def test_an_unbuilt_reader_is_named_as_such(tmp_path: Path) -> None:
    with pytest.raises(ReaderNotBuilt, match="npm run build"):
        reader_bundle(tmp_path)
