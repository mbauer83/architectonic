"""Generic code decides nothing by the spelling of a diagram type's name, nor spells a module's prefix.

The module-boundary rule, held where it was broken most recently. A diagram type declares what it can do
and how its pictures are read — capabilities and a reading in `GET /api/diagram-types`, an element map and
a picture reading registered from its own GUI module — so that a view asks. The portable reader instead
named 'activity', 'datatype' and 'sequence' to decide which relations a reach walks, and four places beside
`connectionTypeLabel` dropped `archimate-` from a relationship type themselves.

Three lexical checks, each with a register of what is left and why. The registers only shrink: a count may
go down, and an entry whose file is clean is removed.

* a GUI file outside the diagram types' own modules compares a value with a diagram type's key;
* a GUI file other than the label's owner strips a meta-ontology's prefix off a name;
* the generic relationship core names an ontology's layers.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.support.source_paths import REPO_ROOT, SRC

_GUI = REPO_ROOT / "tools" / "gui" / "src"

#: Where a diagram type's name belongs: each type's own module, and the two places that say which types the
#: application and the portable reader are built with.
_TYPE_OWNED = ("ui/diagram-types/", "portableReader/portableTypes.ts")

_NO_TABLE_DECLARATION = (
    "decides by 'matrix' that a diagram's body is a table: where it is edited, how it is shown, which route "
    "opens it. The type catalogue serves no declaration of that (`reading: null` says only that nothing is "
    "followed), so asking needs a served capability — a contract, help and docs change of its own."
)
_NO_FAMILY_DECLARATION = (
    "groups and labels diagram types by the `archimate` spelling of their key: the catalogue serves a label "
    "per type but no family, and these rows hold a record's key without the catalogue."
)

#: GUI file -> (comparisons with a diagram type's key, why they are still there). Shrink-only.
DECIDED_BY_TYPE_NAME: dict[str, tuple[int, str]] = {
    "ui/views/DiagramDetailView.helpers.ts": (3, _NO_TABLE_DECLARATION),
    "ui/views/DiagramDetailView.vue": (1, _NO_TABLE_DECLARATION),
    "ui/views/EditDiagramView.vue": (1, _NO_TABLE_DECLARATION),
    "ui/views/DiagramsView.vue": (4, f"{_NO_TABLE_DECLARATION} Also: {_NO_FAMILY_DECLARATION}"),
    "ui/composables/useDiagramsListState.ts": (6, f"{_NO_TABLE_DECLARATION} Also: {_NO_FAMILY_DECLARATION}"),
    "ui/components/AssuranceDiagramPanel.vue": (
        1, "the assurance module's own panel choosing its own matrix view; it sits among the generic "
        "components because the GUI has no directory per module yet.",
    ),
}

_NO_SERVED_LABEL = (
    "names a diagram type to a reader by dropping `archimate-` from its key; the catalogue serves `label`, "
    "and these places hold a diagram record without the catalogue."
)

#: GUI file -> (prefix strips, why). Shrink-only. `domain/connectionTypeLabel.ts` is the owner for
#: relationship types and is itself registered: the ontology serves no display label per connection type.
STRIPS_A_MODULE_PREFIX: dict[str, tuple[int, str]] = {
    "domain/connectionTypeLabel.ts": (
        1, "the one place a relationship type is named in words, mirroring the renderer's "
        "`display_connection_label`; the connection-type catalogue serves no label for it to ask.",
    ),
    "ui/lib/wizardSuggestions.ts": (
        1, "the fallback verb for a relationship type the wizard has no verb for; not touched since 0.13.0.",
    ),
    "ui/components/PromotionLeavingRelations.vue": (
        1, "drops any prefix rather than the meta-ontology's, a second rule; not touched since 0.13.0.",
    ),
    "ui/views/EntityDetailView.references.ts": (1, _NO_SERVED_LABEL),
    "ui/views/DiagramsView.vue": (1, _NO_SERVED_LABEL),
    "ui/views/EditDiagramView.vue": (1, _NO_SERVED_LABEL),
    "ui/components/DiagramMetaLine.vue": (1, _NO_SERVED_LABEL),
}

_STRIP = re.compile(r"\.replace\(\s*(?:/\^?(?:archimate|c4)-/|'(?:archimate|c4)-'|/\^\[a-z\]\+-/)")

#: What holds a diagram type's key where it is compared: a record's or a prop's type, or a catalogue row.
#: Named rather than every comparison with a key's spelling: a wizard step and a viewpoint's representation
#: have values spelled like a type's key and are other vocabularies.
_HOLDS_A_TYPE = r"(?:\bdiagram_?[tT]ype|\bkind\.key)"
_LITERAL = r"'[a-z0-9-]+'"
_COMPARISON = re.compile(
    rf"{_HOLDS_A_TYPE}\s*[!=]==\s*{_LITERAL}|{_LITERAL}\s*[!=]==\s*[\w.?]*{_HOLDS_A_TYPE}"
    rf"|\]\.includes\([\w.?]*{_HOLDS_A_TYPE}\)|{_HOLDS_A_TYPE}\.startsWith\(",
)


def _gui_files() -> list[Path]:
    return sorted(
        path for suffix in ("*.ts", "*.vue") for path in _GUI.rglob(suffix)
        if "__tests__" not in path.parts and not path.name.endswith((".test.ts", ".generated.ts", ".d.ts"))
        and not any(owned in path.relative_to(_GUI).as_posix() for owned in _TYPE_OWNED)
    )


def decisions_by_type_name(source: str) -> int:
    return sum(
        len(_COMPARISON.findall(line)) for line in source.splitlines()
        if not line.lstrip().startswith(("//", "*", "/*"))
    )


def prefix_strips(source: str) -> int:
    return len(_STRIP.findall(source))


def _counted(count_in: object) -> dict[str, int]:
    assert callable(count_in)
    found = {path.relative_to(_GUI).as_posix(): count_in(path.read_text(encoding="utf-8")) for path in _gui_files()}
    return {name: count for name, count in found.items() if count}


def _held(found: dict[str, int], register: dict[str, tuple[int, str]]) -> list[str]:
    allowed = {name: count for name, (count, _why) in register.items()}
    more = [f"{name}: {count} (registered {allowed.get(name, 0)})" for name, count in found.items()
            if count > allowed.get(name, 0)]
    fewer = [f"{name}: registered {count}, found {found.get(name, 0)} — lower or remove the entry"
             for name, count in allowed.items() if found.get(name, 0) < count]
    return sorted([*more, *fewer])


def test_the_scans_see_what_they_are_for() -> None:
    assert decisions_by_type_name("if (d.diagram_type === 'matrix') return 1") == 1
    assert decisions_by_type_name("['activity', 'datatype'].includes(reading.diagram_type)") == 1
    assert decisions_by_type_name("if (reading.diagram_type === 'sequence') {") == 1
    assert decisions_by_type_name("d.diagramType.startsWith('archimate-')") == 1
    assert decisions_by_type_name("if (modelValue.representation === 'matrix') {}") == 0
    assert decisions_by_type_name("v-if=\"currentStep.key === 'control-structure'\"") == 0
    assert decisions_by_type_name("registerPictureReading('sequence', read)") == 0
    assert prefix_strips("c.conn_type.replace('archimate-', '')") == 1
    assert prefix_strips("connectionType.replace(/^archimate-/, '')") == 1
    assert prefix_strips("connectionTypeLabel(c.conn_type)") == 0


def test_generic_gui_code_compares_nothing_with_a_diagram_type_s_key() -> None:
    problems = _held(_counted(decisions_by_type_name), DECIDED_BY_TYPE_NAME)
    assert problems == [], (
        "Ask what the type declares (`useDiagramTypeCapabilities`, `pictureReadingOf`, `resolveElementMap`, "
        f"`portableRelationsOf`) instead of comparing with its key: {problems}"
    )


def test_a_relationship_type_is_named_in_words_by_its_one_owner() -> None:
    problems = _held(_counted(prefix_strips), STRIPS_A_MODULE_PREFIX)
    assert problems == [], f"Call `connectionTypeLabel` (tools/gui/src/domain/connectionTypeLabel.ts): {problems}"


#: Layer names of an ontology, quoted as values: in the relationship core they can be nobody else's words.
_LAYER = re.compile(r"\"(?:business|application|technology|implementation)\"")

#: Module of `src/domain/relationships` -> why it names an ontology's layers. Shrink-only.
NAMES_AN_ONTOLOGY_S_LAYERS: dict[str, str] = {
    "derivation_domains.py": (
        "maps ArchiMate's layers to the derivation domains its derivation rules restrict by. The ontology "
        "should declare each layer's derivation domain and this module ask; that is an ontology declaration "
        "with its generated types and a catalogue reading, a stage of its own. The module's docstring says so."
    ),
}


def test_the_relationship_core_names_an_ontology_s_layers_in_one_registered_place() -> None:
    naming = {
        path.name for path in sorted((SRC / "domain" / "relationships").glob("*.py"))
        if _LAYER.search(path.read_text(encoding="utf-8"))
    }
    assert naming == set(NAMES_AN_ONTOLOGY_S_LAYERS), sorted(naming ^ set(NAMES_AN_ONTOLOGY_S_LAYERS))
