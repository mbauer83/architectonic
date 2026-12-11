"""What a read may answer: its response class, and the budget that class allows on each surface.

Every read declares one of four classes, in the registry that already describes it — the REST
route-policy row, the MCP read-tool row — so how large an answer may be is a property of the
operation, decided once, and not a number each transport keeps:

* `item` — one record. It does not grow with the model, or grows only by one item's degree, which is
  then a page of its own.
* `page` — anything that grows with the model: `{items, next_cursor, total}` from `domain.paging`,
  bounded by its page size.
* `catalog` — sized by the ontology or the configuration, not by content.
* `export` — grows by design (an image, a download, an inventory); a media answer, not a text one.

An `item` the caller sizes by what it asks for — the entities named for a scaffold, the batch submitted
whose record is read — is budgeted per requested item (`PerRequestedItem`): the class's budget, and so
much more for each item asked for. Truncating it would answer less than was asked for, and the caller
already holds the remedy, a smaller request.

The budgets are bytes of what is sent: the body on REST, and on MCP both halves of a tool result —
the YAML text and the structured content — because both travel in one event and the event is what a
transport limits. A row may override its class's budget, and only with a reason, so every exception
is a sentence somebody can read and argue with.

A `page` row may also name its own default page size, where a row of that read is large enough that
the house default would not fit the budget.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from src.domain.paging import MAX_LIMIT

ResponseClass = Literal["item", "page", "catalog", "export"]
#: How much of each record a read answers with, where it has more than one form: `summary` by default,
#: `full` asked for by name. One word on every read — it was `mode` on two and `return_mode` on two.
Detail = Literal["summary", "full"]
#: Where an answer is sent from. The two transports measure different things — a body, and a tool
#: result's two halves — so each class carries a budget for each.
Surface = Literal["mcp", "rest"]

_KB = 1024

@dataclass(frozen=True, slots=True)
class SurfaceBudgets:
    """A class's budget on each surface, in bytes; None where the class is not budgeted there."""

    mcp: int | None
    rest: int | None

    def on(self, surface: Surface) -> int | None:
        match surface:
            case "mcp":
                return self.mcp
            case "rest":
                return self.rest


#: 32 KB on MCP keeps one answer under ~8 K tokens and two orders of magnitude under the 1 MB event a
#: streamable-HTTP transport carries. An export is media on REST, streamed and unbudgeted.
CLASS_BUDGETS: Mapping[ResponseClass, SurfaceBudgets] = MappingProxyType({
    "item": SurfaceBudgets(mcp=32 * _KB, rest=256 * _KB),
    "page": SurfaceBudgets(mcp=32 * _KB, rest=512 * _KB),
    "catalog": SurfaceBudgets(mcp=32 * _KB, rest=512 * _KB),
    "export": SurfaceBudgets(mcp=256 * _KB, rest=None),
})


class ResponseContractError(ValueError):
    """A response declaration that cannot be a valid policy statement."""


@dataclass(frozen=True, slots=True)
class BudgetOverride:
    """A budget other than the class's, and why this read needs it."""

    bytes: int
    reason: str

    def __post_init__(self) -> None:
        if self.bytes <= 0:
            raise ResponseContractError(f"a budget is a positive number of bytes, not {self.bytes}")
        if len(self.reason.strip()) < 20:
            raise ResponseContractError(f"a budget override needs a reason a reviewer can weigh: {self.reason!r}")


#: How many items a call asks for, read from the arguments it was made with.
RequestedItemCount = Callable[[Mapping[str, object]], int]


@dataclass(frozen=True, slots=True)
class PerRequestedItem:
    """A budget that grows with the request: `bytes` for each item the call asks for, counted by `count`,
    on top of the class's own — and why one requested item may take that much."""

    bytes: int
    reason: str
    count: RequestedItemCount

    def __post_init__(self) -> None:
        if self.bytes <= 0:
            raise ResponseContractError(f"a budget per requested item is a positive number of bytes, not {self.bytes}")
        if len(self.reason.strip()) < 20:
            raise ResponseContractError(
                f"a budget per requested item needs a reason a reviewer can weigh: {self.reason!r}"
            )


@dataclass(frozen=True, slots=True)
class ResponseContract:
    """One read's response class, and what it overrides of that class's defaults."""

    response_class: ResponseClass
    override: BudgetOverride | None = None
    #: The page size a caller asking for none gets, where the house default would not fit the budget.
    default_page_size: int | None = None
    #: What an `item` or `catalog` answer grows with, where that is not the model — the R.8 gate holds
    #: such answers to their budget but not to the 2 KB of growth a model-sized one is allowed.
    sized_by: str | None = None
    #: What a refusal of this read says to do, where narrowing its arguments is not the remedy — an
    #: answer bounded by configured limits is made smaller by lowering them, and the refusal names them.
    remedy: str | None = None
    #: The budget each item the call asks for adds, where the answer is sized by the request.
    per_requested_item: PerRequestedItem | None = None

    def __post_init__(self) -> None:
        if self.response_class not in CLASS_BUDGETS:
            raise ResponseContractError(f"unknown response class {self.response_class!r}")
        if self.default_page_size is not None and self.response_class != "page":
            raise ResponseContractError("only a page has a page size")
        if self.default_page_size is not None and not 1 <= self.default_page_size <= MAX_LIMIT:
            raise ResponseContractError(f"a default page size lies in 1..{MAX_LIMIT}, not {self.default_page_size}")
        if self.sized_by is not None and self.response_class == "page":
            raise ResponseContractError("a page grows by its cursor; only an item or a catalog is sized by something")
        if self.per_requested_item is not None and self.response_class != "item":
            raise ResponseContractError("only an item is sized by the request; a page is continued by its cursor")

    def budget_on(self, surface: Surface, requested_items: int = 0) -> int | None:
        """The bytes an answer may take on `surface` for a call asking for `requested_items` items; None
        where it is not budgeted there."""
        base = self.override.bytes if self.override is not None else CLASS_BUDGETS[self.response_class].on(surface)
        per_item = self.per_requested_item.bytes if self.per_requested_item is not None else 0
        return None if base is None else base + per_item * max(requested_items, 0)

    def requested_items(self, arguments: Mapping[str, object]) -> int:
        """How many items a call with `arguments` asks for: none, unless the answer is sized by the request."""
        return self.per_requested_item.count(arguments) if self.per_requested_item is not None else 0

    def with_page_size(self, size: int) -> ResponseContract:
        """This page, with its own default page size."""
        return ResponseContract(self.response_class, self.override, size, self.sized_by, self.remedy)

    def sized_by_what(self, reason: str) -> ResponseContract:
        """This item or catalog, growing with `reason` rather than with the model."""
        return ResponseContract(self.response_class, self.override, self.default_page_size, reason, self.remedy)

    def sized_by_the_request(self, budget: PerRequestedItem) -> ResponseContract:
        """This item, growing with what the call asks for, budgeted per requested item."""
        return ResponseContract(
            self.response_class, self.override, self.default_page_size, budget.reason, self.remedy, budget,
        )


#: Why an answer grows with the repository's uncommitted files rather than with its content.
SIZED_BY_THE_WORKING_TREE = "sized by the working tree, not the model"

ITEM = ResponseContract("item")
PAGE = ResponseContract("page")
CATALOG = ResponseContract("catalog")
EXPORT = ResponseContract("export")


@dataclass(frozen=True, slots=True)
class ResponseSize:
    """One answer, measured where it was sent, against the budget its operation declares."""

    operation: str
    surface: Surface
    response_class: ResponseClass
    size: int
    budget: int | None

    @property
    def over_budget(self) -> bool:
        return self.budget is not None and self.size > self.budget


#: Where measurements go. Every one at DEBUG, so a harness can collect them all; an answer over its
#: budget at WARNING, which is what an operator sees. Each transport refuses an over-budget answer
#: with `response_too_large`, in its own shape, from what `too_large` says.
response_size_log = logging.getLogger("arch.response_budget")


def observe_response_size(
    operation: str, surface: Surface, contract: ResponseContract, size: int, requested_items: int = 0,
) -> ResponseSize:
    """Measure one answer against its operation's budget for a call asking for `requested_items`
    items, and say so where an operator looks."""
    measured = ResponseSize(
        operation, surface, contract.response_class, size, contract.budget_on(surface, requested_items),
    )
    response_size_log.log(
        logging.WARNING if measured.over_budget else logging.DEBUG,
        "response size %s %s class=%s bytes=%d budget=%s%s",
        surface, operation, measured.response_class, size, measured.budget,
        " OVER BUDGET" if measured.over_budget else "",
        extra={"response_size": measured},
    )
    return measured


#: The arguments that make an answer smaller, in the order a caller should try them: fewer rows, fewer
#: fields per row, the summary rather than the full form, one section of a record rather than all of
#: it, a narrower filter. A refusal names those of them its operation takes — a remedy the operation
#: does not offer is no remedy.
NARROWING_ARGUMENTS: tuple[str, ...] = (
    "limit", "connection_limit", "fields", "detail", "section", "filter", "element_id",
)


@dataclass(frozen=True, slots=True)
class ResponseTooLarge:
    """Why an answer was refused rather than sent: what it measured, against what, and how to ask for less."""

    budget: int
    size: int
    narrow_by: tuple[str, ...]
    #: The operation's own remedy (`ResponseContract.remedy`), said after the narrowing arguments.
    remedy: str | None = None

    @property
    def message(self) -> str:
        narrowing = (
            f"ask for less with {', '.join(self.narrow_by)}"
            if self.narrow_by
            else "ask for a narrower subject"
        )
        stated = f" {self.remedy}" if self.remedy else ""
        return (
            f"The answer is {self.size} bytes, over this operation's response budget of {self.budget} bytes; "
            f"{narrowing}.{stated}"
        )


def too_large(
    measured: ResponseSize, accepted: frozenset[str], contract: ResponseContract,
) -> ResponseTooLarge | None:
    """The refusal an answer earns, or None when it is within its budget.

    `accepted` is what the operation takes as arguments; the refusal names the narrowing ones among
    them, in `NARROWING_ARGUMENTS` order, and then the contract's own remedy, if it states one.
    """
    if not measured.over_budget or measured.budget is None:
        return None
    return ResponseTooLarge(
        measured.budget, measured.size, tuple(name for name in NARROWING_ARGUMENTS if name in accepted),
        contract.remedy,
    )
