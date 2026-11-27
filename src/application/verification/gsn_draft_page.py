"""The drafted GSN argument as a page: its elements one page at a time, the top goal once.

The draft grows with the analysis — a goal and a strategy per hazard, a solution per piece of
evidence — and the evaluation measured it at 101 KB at ten times the fixture, with every strategy
carrying the same description. As a page:

* the **elements** (sub-goals, strategies, solutions) are the items, in goal, strategy, solution
  order and then by id;
* the **top goal** and the **strategy description** are stated once on the envelope — every strategy
  argues the same way, so a strategy row names its hazard, UCAs and constraints, not the sentence;
* the **gaps** are counted on the envelope; the nodes behind them are the argument-completeness
  report's to list (`assurance_case_completeness`), one page at a time.

The REST draft is not this: it is the body of one diagram, published whole, and answers as an item.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.application.response_shaping import page_body
from src.domain.paging import PageRequest, SortKey, page_after

Element = dict[str, object]

_ORDER = {"sub_goals": "0", "strategies": "1", "solutions": "2"}


def _elements(draft: Mapping[str, object], part: str) -> Sequence[Element]:
    elements = draft.get(part)
    return elements if isinstance(elements, list) else []


def _position(element: Element) -> SortKey:
    """Part, then id — and for a solution its constraint, since one piece of evidence that supports
    two constraints is two solutions under one id."""
    return (str(element["_part"]), str(element["node_id"]), str(element.get("constraint_id", "")))


def gsn_draft_page(draft: Mapping[str, object], page: PageRequest) -> dict[str, object]:
    """One page of `draft`'s elements, with its top goal, strategy description and gap counts."""
    descriptions = {str(strategy.get("description", "")) for strategy in _elements(draft, "strategies")}
    # Stated once where every strategy shares it; were they ever to argue differently, each says so.
    shared = descriptions.pop() if len(descriptions) == 1 else None
    rows = sorted(
        (
            {"_part": order, **{
                key: value for key, value in element.items()
                if not (shared is not None and part == "strategies" and key == "description")
            }}
            for part, order in _ORDER.items()
            for element in _elements(draft, part)
        ),
        key=_position,
    )
    cut = page_after(rows, key=_position, limit=page.limit, cursor=page.cursor)
    gaps = draft.get("gaps")
    return {
        "top_goal": draft.get("top_goal"),
        "strategy_description": shared,
        **page_body(cut),
        "items": [{k: v for k, v in row.items() if k != "_part"} for row in cut.items],
        "gap_counts": {name: len(found) for name, found in gaps.items()} if isinstance(gaps, Mapping) else {},
    }
