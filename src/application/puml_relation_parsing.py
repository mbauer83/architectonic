"""The relations a PlantUML body declares — one reader, for every caller that needs them.

Three copies of this parsing existed (diagram reconcile, diagram-reference rewriting, and the
verifier rule for PUML relations), all recognising exactly two forms: a ``Rel_Xxx(src, tgt)`` macro
call and an arrow carrying a ``: <<Stereotype>>`` label. The generated bodies in this repository use
**neither** — the renderer emits bare arrows (``FNC_a --> FNC_b``, ``ASS_x ..> GOL_y``) and leaves
the ``!define Rel_*`` lines in the header uncalled.

So every reader saw a generated diagram as declaring no relations at all. For the reconcile path
that meant the binding set could never be recovered from the body, and any relation drawn but not
bound was deleted on the next refresh — six real ``archimate-influence`` relations were lost from
one view that way. For the verifier it meant the rule that should have caught the divergence was
blind to the same thing. Copies of a rule drift, and these had drifted into failing open.

A bare arrow names its endpoints but not its type: ``..>`` is the declared ``puml_arrow`` of both
``archimate-access`` and ``archimate-influence``, so the glyph cannot identify the relation.
``connection_type`` is therefore None for that form, and the caller resolves it against the model
(where the pair usually has exactly one connection). The drawn glyph is carried along so a caller
with more than one candidate can still choose.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from src.application.puml_alias_declarations import alias_declared_on

#: `Rel_Triggering(A, B, …)`, with an optional direction and the rest of the call.
_REL_MACRO_RE = re.compile(
    r"^\s*(?P<name>Rel_(?P<rel>[A-Za-z0-9]+))(?P<direction>_(?:Up|Down|Left|Right))?"
    r"\(\s*(?P<src>[\w-]+)\s*,\s*(?P<tgt>[\w-]+)(?:(?P<tail>.*)\)\s*$)?",
)
#: Arrow options in brackets can themselves contain spaces.
_ARROW_RE = re.compile(
    r"^\s*(?P<src>[\w-]+)\s+"
    r"(?P<arrow>[-.*|o<>](?:[^\s\[\]]|\[[^\]\r\n]*\])*[-.*|o<>])\s+"
    r"(?P<tgt>[\w-]+)(?:\s+(?P<sequence_suffix>--\+\+|--|\+\+|\*\*|!!))?"
    r"\s*(?::\s*(?P<label>[^\r\n]*))?$",
)
_STEREOTYPE_LABEL_RE = re.compile(r"^<<(?P<rel>[A-Za-z]+)>>")
_HIDDEN_DIRECTION_RE = re.compile(r"-\[hidden\]\w+-")


@dataclass(frozen=True)
class DrawnArrow:
    """One explicit arrow and the span of its glyph on the original line."""

    source_alias: str
    target_alias: str
    token: str
    label: str | None
    token_span: tuple[int, int]
    sequence_suffix: str | None

    @property
    def is_hidden(self) -> bool:
        return "[hidden]" in self.token

    @property
    def endpoints(self) -> tuple[str, str]:
        return self.source_alias, self.target_alias


@dataclass(frozen=True)
class RelationMacro:
    """The aliases and drawing details of an ArchiMate relation macro call."""

    kind: str
    source_alias: str
    target_alias: str
    direction: str | None
    tail: str | None
    start: int

    @property
    def endpoints(self) -> tuple[str, str]:
        return self.source_alias, self.target_alias


def arrow_on_line(line: str) -> DrawnArrow | None:
    match = _ARROW_RE.fullmatch(line)
    if match is None:
        return None
    return DrawnArrow(
        match["src"], match["tgt"], match["arrow"], match["label"], match.span("arrow"),
        match["sequence_suffix"],
    )


def relation_macro_on_line(line: str) -> RelationMacro | None:
    match = _REL_MACRO_RE.match(line)
    if match is None:
        return None
    return RelationMacro(
        match["rel"], match["src"], match["tgt"], match["direction"], match["tail"], match.start("name"),
    )


def is_directional_layout_link(line: str) -> bool:
    """Whether a line has the spread-link shape written by the layout engine."""
    arrow = arrow_on_line(line)
    return (
        arrow is not None
        and _HIDDEN_DIRECTION_RE.fullmatch(arrow.token) is not None
        and line.strip() == f"{arrow.source_alias} {arrow.token} {arrow.target_alias}"
    )


def drawn_arrows(body: str) -> Iterator[DrawnArrow]:
    for line in body.splitlines():
        if (arrow := arrow_on_line(line)) is not None:
            yield arrow


@dataclass(frozen=True)
class DeclaredRelation:
    """One relation a body draws between two aliases."""

    source_alias: str
    target_alias: str
    #: The connection type the body states, or None when it states only an arrow.
    connection_type: str | None
    #: The drawn glyph (`-->`, `..>`, `.up.|>`), for choosing among candidate types.
    arrow: str


#: Container versus leaf is `opens_block` on the one declaration reading — see
#: `puml_alias_declarations`. It used to be two regexes here, each anchoring the alias to the end of
#: the line, which made "leaf" mean "nothing follows the alias": a trailing `#colour` then left an
#: element neither container nor leaf, so its containment was never read and its nesting was lost.


def visible_arrow_ends(body: str) -> set[tuple[str, str]]:
    """Alias pairs joined by an explicit, visible arrow, regardless of its label."""
    return {arrow.endpoints for arrow in drawn_arrows(body) if not arrow.is_hidden}


def explicit_relation_ends(body: str) -> set[tuple[str, str]]:
    """Alias pairs joined by visible arrows or ArchiMate macros."""
    return visible_arrow_ends(body) | {
        macro.endpoints for line in body.splitlines() if (macro := relation_macro_on_line(line)) is not None
    }


def without_layout_links(body: str) -> str:
    """Drop only hidden positioning arrows, preserving visible declarations and their labels."""
    def keep(line: str) -> bool:
        arrow = arrow_on_line(line.rstrip("\r\n"))
        return arrow is None or not arrow.is_hidden

    return "".join(line for line in body.splitlines(keepends=True) if keep(line))


def _containment_relations(content: str) -> list[DeclaredRelation]:
    """Relations the body states by nesting one element inside another.

    PlantUML draws composition and aggregation as containment, so a body can assert a relation
    without drawing any arrow for it — and reading arrows alone made those invisible. That cost a
    view its structure: `reverse-architecture-architecture-conformance-review` nests its functions
    inside the processes that orchestrate them, the containment was never read back into the binding
    set, and the refreshed diagram had no structural edges left to nest by, so it collapsed into
    boxes grouped by element type.

    A grouping rectangle carries no alias (`rectangle "Processes" <<CommonGrouping>> {`), so it
    contributes no parent and its members are not mistaken for its children. Where an authored body
    does alias a grouping, the alias resolves to no entity and the caller drops it.
    """
    return [
        DeclaredRelation(enclosing[-1], alias, None, "")
        for enclosing, alias in _nested_declarations(content)
        if enclosing and enclosing[-1]
    ]


def indirect_nesting_relations(content: str) -> list[DeclaredRelation]:
    """Relations the nesting states beyond the immediate parent — every further ancestor.

    `_containment_relations` reads one level, which is what the completeness rules compare: they ask
    whether the *drawn* pair is listed, and the drawn pair is the box inside the box. But a body
    nesting C two levels inside A also states that A contains C, so a stored `A --composition--> C`
    is drawn by it — and a reconcile reading one level would take that pair to be undrawn and drop
    the reference. Complementary to `_containment_relations` rather than overlapping: only the
    ancestors above the immediate parent are returned.

    An unaliased grouping is transparent, as it is there: it opens a scope and names no parent, so it
    neither appears in an ancestry nor interrupts one.
    """
    return [
        DeclaredRelation(ancestor, alias, None, "")
        for enclosing, alias in _nested_declarations(content)
        for ancestor in _ancestors_above_the_parent(enclosing)
    ]


def _ancestors_above_the_parent(enclosing: tuple[str, ...]) -> tuple[str, ...]:
    """The aliased ancestors `_containment_relations` does not already state a pair for.

    It states one pair, for the immediate parent, and only when that parent carries an alias. So
    where the immediate parent is an unaliased grouping it states nothing, and the nearest aliased
    ancestor is this function's to state — which is what keeps a grouping transparent rather than
    making it a wall.
    """
    aliased = tuple(alias for alias in enclosing if alias)
    parent_already_stated = bool(enclosing) and bool(enclosing[-1])
    return aliased[:-1] if parent_already_stated else aliased


def _nested_declarations(content: str) -> list[tuple[tuple[str, ...], str]]:
    """Each aliased declaration with the aliased elements enclosing it, outermost first."""
    found: list[tuple[tuple[str, ...], str]] = []
    stack: list[str] = []  # an unaliased scope is "" and is kept, so the parent stays identifiable
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith(("'", "!", "@", "title", "sprite")):
            continue
        if line == "}":
            if stack:
                stack.pop()
            continue
        declaration = alias_declared_on(line)
        if declaration is not None and declaration.opens_block:
            found.append((tuple(stack), declaration.alias))
            stack.append(declaration.alias)
            continue
        if declaration is None and line.endswith("{"):
            # A grouping rectangle or a `skinparam …{` block: opens a scope, names no parent.
            stack.append("")
            continue
        if declaration is not None:
            found.append((tuple(stack), declaration.alias))
    return found


def declared_relations(
    content: str,
    stereotype_map: Mapping[str, str],
) -> list[DeclaredRelation]:
    """Every relation *content* draws, keeping each form in drawing order.

    Anchored per line, which is what keeps the ``!define Rel_Triggering(from, to, label) from --> to``
    header lines out: they begin with ``!define``, so neither the macro form (which expects the call
    at line start) nor the bare-arrow form matches them. A hidden layout link is never a relation.
    """
    found: list[DeclaredRelation] = []
    for line in content.splitlines():
        if (macro := relation_macro_on_line(line)) is not None:
            conn_type = stereotype_map.get(macro.kind.lower())
            if conn_type is not None:
                found.append(DeclaredRelation(*macro.endpoints, conn_type, ""))

    typed_pairs: set[tuple[str, str]] = set()
    plain: list[DrawnArrow] = []
    for arrow in drawn_arrows(content):
        if arrow.is_hidden or arrow.sequence_suffix is not None:
            continue
        if stereotype := _STEREOTYPE_LABEL_RE.match(arrow.label or ""):
            typed_pairs.add(arrow.endpoints)
            conn_type = stereotype_map.get(stereotype["rel"].lower())
            if conn_type is not None:
                found.append(DeclaredRelation(*arrow.endpoints, conn_type, arrow.token))
        else:
            plain.append(arrow)
    found.extend(
        DeclaredRelation(*arrow.endpoints, None, arrow.token)
        for arrow in plain if arrow.endpoints not in typed_pairs
    )
    found.extend(_containment_relations(content))
    return found
