"""A stress analysis started, and what its walk has left to do: its progress, coverage and incidence.

The analysis's test set, residuality and perspectives are `stress_evaluation`'s.
"""
from pydantic import Field

from src.infrastructure.candidate_wire import CandidateHeader
from src.infrastructure.rest.contracts.candidates import CandidateResponse, Fields
from src.infrastructure.rest.contracts.wire_shape import Closed


class AnalysisStart(Closed):
    """Start a stress analysis: the document and its naive architecture, in one write."""

    title: str = Field(min_length=1)
    context: str | None = Field(
        None, description="The environment, and the decision the evaluation informs; free text.",
    )
    naive: CandidateHeader = Field(
        description="The architecture under evaluation: a name, and its scope, the diagram it is drawn on, or the "
        "candidate it stacks on.",
    )


class AnalysisStarted(Closed):
    document: str
    naive_candidate: CandidateResponse


class IncompleteCell(Closed):
    table: str
    row: str
    column: str


class AnalysisOutstanding(Closed):
    unwalked: list[str] = Field(
        description="Design stressors not walked yet: their `consequence` cell, what the stressor does to the "
        "design as a whole, is empty. Incidence notes do not make a stressor walked.",
    )
    without_end_state: list[str]
    without_required_behaviour: list[str]
    without_adaptation: list[str]
    unexplained_hits: list[str]
    incomplete_rows: list[IncompleteCell]


class UntouchedElement(Closed):
    id: str
    fan_in: int
    fan_out: int


class CoverageHints(Closed):
    by_kind: dict[str, int] = Field(description="Design stressors by kind, each kind as written; only kinds in use.")
    unwritten_perspectives: list[str] = Field(
        description="Perspectives no design stressor is written from, by id; empty while no stressor names a kind.",
    )
    single_stressor_end_states: list[str]
    untouched: list[UntouchedElement]


class AnalysisProgress(Closed):
    document: str
    naive_candidate: str
    progress: AnalysisOutstanding
    coverage: CoverageHints


class CouplingPair(Closed):
    left: str
    right: str
    count: int


class AnalysisIncidence(Closed):
    document: str
    naive_candidate: str
    stressors: list[Fields]
    end_states: list[Fields]
    adaptations: list[Fields]
    incidence: list[Fields]
    coupling: list[CouplingPair]
