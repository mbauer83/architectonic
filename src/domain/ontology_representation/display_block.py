"""An entity's display block as the ontologies write it: a `label` line and an `alias` line, in YAML.

The label is the element's name, and a name may say anything a line can: `Policy: Defaults`,
`Owner's view`, `# 1`, `true`, `1e3`. Written bare, each of those is a YAML error or a value of
another type, so every module's YAML reading of the block lost it. The label is therefore written
bare only when YAML reads it back as the same text, and as a double-quoted scalar otherwise.

The reader also accepts bare labels holding YAML-significant text, which is what the writer stated
before it quoted.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import yaml

from src.domain.yaml_documents import parse_yaml

_QUOTES = frozenset({'"', "'"})
_LABEL_LINE = re.compile(r"^([ \t]*label:[ \t]*)(.*)$", re.MULTILINE)
_ALIAS_LINE = re.compile(r"^[ \t]*alias:[ \t]*([A-Za-z0-9_-]+)", re.MULTILINE)
_DISPLAY_FENCE = re.compile(r"^```(?:ya?ml)?[ \t]*\r?\n(.*?)^```[ \t]*\r?$", re.MULTILINE | re.DOTALL)
#: What a double-quoted YAML scalar may not hold raw and JSON leaves raw: C1 controls and DEL, which
#: are not printable, and the two Unicode line breaks, which would fold the label onto a second line.
_JSON_RAW_YAML_UNSAFE = re.compile("[\x7f-\x9f\u2028\u2029]")


def _reads_back_bare(label: str) -> bool:
    try:
        return parse_yaml(f"label: {label}") == {"label": label}
    except (yaml.YAMLError, ValueError):
        # PyYAML can raise ValueError while constructing an implicitly recognised timestamp.
        return False


def label_scalar(name: str) -> str:
    """The YAML spelling of *name* as a label: bare where that reads back unchanged, else double-quoted.

    A double quote in a name becomes a single quote first, because the label is drawn inside a PUML
    string; JSON's string syntax is a subset of YAML's double-quoted scalar, so `json.dumps` quotes it.
    """
    label = name.replace('"', "'")
    if _reads_back_bare(label):
        return label
    return _quote_label(label)


def _quote_label(label: str) -> str:
    quoted = json.dumps(label, ensure_ascii=False)
    return _JSON_RAW_YAML_UNSAFE.sub(lambda unsafe: f"\\u{ord(unsafe.group()):04x}", quoted)


def render_display_block(name: str, alias: str) -> str:
    """The display block's body — without its fence — for an element called *name* drawn as *alias*."""
    return f"label: {label_scalar(name)}\nalias: {alias}"


def relabelled_display_block(block: str, name: str) -> str:
    """*block* with its first label line stating *name*, every other line as it was."""
    return _LABEL_LINE.sub(lambda line: f"{line.group(1)}{label_scalar(name)}", block, count=1)


def _label_from_line(value: str) -> str:
    """The label a `label:` line's *value* states, as `label_scalar` writes it or as a bare line said it.

    A quoted value is read as the YAML scalar it is; one that is not a scalar (an apostrophe-led bare
    name, say) loses only its outer quotes. A bare value is the text as written, `#` and `: ` included.
    """
    stated = value.strip(" \t\r")
    if stated[:1] not in _QUOTES:
        return stated
    try:
        loaded = parse_yaml(f"label: {stated}")
    except yaml.YAMLError:
        loaded = None
    label = loaded.get("label") if isinstance(loaded, dict) else None
    return label if isinstance(label, str) else stated.strip("\"'")


@dataclass(frozen=True)
class DisplayBlock:
    label: str = ""
    alias: str = ""


@dataclass(frozen=True)
class UnreadableDisplayBlock:
    reason: str


def fenced_display_body(raw: str) -> str | None:
    """The text inside a display fence, for edits that carry its contents forward verbatim."""
    fence = _DISPLAY_FENCE.search(raw)
    return fence.group(1).strip() if fence else None


def read_display_block(raw: str) -> DisplayBlock | UnreadableDisplayBlock:
    """Read the fields used for drawing from a stored fence or a rendered display body."""
    body = fenced_display_body(raw)
    if body is None:
        body = raw.strip()
    # Before labels were quoted, the rest of the line was the name, including YAML punctuation.
    text = _LABEL_LINE.sub(lambda line: line[1] + _quote_label(_label_from_line(line[2])), body, count=1)
    try:
        loaded: object = parse_yaml(text)
    except (yaml.YAMLError, ValueError) as exc:
        return UnreadableDisplayBlock(str(exc))
    if loaded is None:
        return DisplayBlock()
    if not isinstance(loaded, dict):
        return UnreadableDisplayBlock("expected a display mapping")
    label = loaded.get("label")
    # Bare aliases are identifiers, so YAML values such as `off` or `012` keep their spelling.
    alias_line = _ALIAS_LINE.search(body)
    alias = alias_line[1] if alias_line else loaded.get("alias")
    return DisplayBlock(label if isinstance(label, str) else "", alias if isinstance(alias, str) else "")
