"""Generated tests for `artifact_edit_diagram`, the tool with the largest argument space.

Two generators, both over a copy of the self-model and both held to the invariants of the authoring
flows (`tests.support.authoring_flows`):

* **Pairs of optional arguments.** Every pair of the arguments that describe a diagram (rather than
  pick a binding mode), each given a schema-valid value, applied to a diagram of each awkward shape.
  After each call: a refusal changed no file; otherwise the edited diagram verifies without error and
  its stored id lists agree with its body.
* **A state machine of an author's life with diagrams**: create, edit, re-sync, arrange, delete, in
  any order the machine finds. After every step, for every diagram it has made: the lists agree with
  the body, the file verifies without error, every relation it records is one the model has — and a
  step that was refused changed nothing.

The repository has no Hypothesis profile mechanism (no `register_profile` anywhere), so none is invented:
each test states its own settings, derandomized so the suite and CI explore the same examples, with
example counts held to keep each test under a minute on `-n 4`.
"""

from __future__ import annotations

import asyncio
import itertools
import shutil
import tempfile
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, consumes, invariant, rule
from pydantic import TypeAdapter

from src.domain.artifact_id import stable_conn_id, stable_id
from src.infrastructure.diagram_layout_wire import ArrangeIntent
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp import context
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.authoring_flows import REFUSALS, SELF_MODEL, copy_repository, drawing_disagreements, tree_digest
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available
from tests.support.self_model_fixtures import AwkwardModel

_INTENTS = TypeAdapter(list[ArrangeIntent])
_WORDS = st.text("abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=10)


def _store(repo: Path) -> Any:
    return context.repo_cached(context.roots_key([repo]))


def _diagram_errors(repo: Path, diagram: str) -> list[tuple[str, str]]:
    """The errors the verifier reports for one diagram's file."""
    record = _store(repo).get_diagram(diagram)
    assert record is not None, diagram
    verified = asyncio.run(mcp.artifact_verify(str(record.path), repo_root=str(repo), repo_scope="engagement"))
    return [(issue["code"], issue["message"]) for issue in verified["issues"] if issue["severity"] == "error"]


def _pool(repo: Path, size: int = 6) -> list[str]:
    """Application components the copy already draws, the few with the fewest relations: cheap to draw."""
    store = _store(repo)
    drawn = {stable_id(str(i)) for d in store.list_diagrams() for i in d.extra.get("entity-ids-used") or []}
    components = [e for e in store.list_entities(artifact_type="application-component")
                  if stable_id(e.artifact_id) in drawn]
    components.sort(key=lambda e: (len(store.find_connections_for(e.artifact_id)), e.artifact_id))
    return [e.artifact_id for e in components[:size]]


def _held(repo: Path, diagram: str, answer: object, before: str) -> None:
    """A refusal changed nothing; an edit left the diagram verifying and agreeing with its body."""
    refused = isinstance(answer, REFUSALS) or (isinstance(answer, dict) and not answer.get("wrote"))
    if refused:
        assert tree_digest(repo) == before, f"refused ({answer}) and changed files"
        return
    assert _diagram_errors(repo, diagram) == [], answer
    assert drawing_disagreements(repo, [diagram]) == frozenset(), answer


def _called(act: Any) -> object:
    try:
        return act()
    except REFUSALS as refused:
        return refused


# ── Pairs of optional arguments ──────────────────────────────────────────────────────────────────────

def _values(pool: list[str]) -> dict[str, st.SearchStrategy[Any]]:
    """A schema-valid value for each argument that describes a diagram, drawn from the copy where it names."""
    members = st.lists(st.sampled_from(pool), min_size=2, max_size=len(pool), unique=True)
    return {
        "name": _WORDS.map(lambda word: f"Generated {word}"),
        "keywords": st.lists(_WORDS, max_size=3),
        "version": st.sampled_from(["0.1.0", "1.0.0", "2.3.4"]),
        "status": st.sampled_from(["draft", "active", "deprecated"]),
        "tlp": st.sampled_from(["TLP:WHITE", "TLP:GREEN", "TLP:AMBER"]),
        "stakeholders": st.lists(_WORDS, max_size=2),
        "concerns": st.lists(_WORDS, max_size=2),
        "entity_ids": members,
        "authored_groupings": st.one_of(
            st.just([]), members.map(lambda ids: [{"label": "Generated box", "entity-ids": ids[:2]}]),
        ),
        "manual_layout": st.booleans(),
        "edge_labels": st.just({}),
        "rendering_options": st.just({}),
        "puml": st.just("auto-sync"),
    }


#: The arguments the pairs are drawn from: everything that describes a diagram. Left out, with the
#: reason: the binding modes and their inputs (`mode`, `derivation_id`, `diff`, `base_revision`,
#: `binding_id`), which are separate operations; `diagram_entities`, `diagram_connections`, `bindings`,
#: `view_derivations`, `viewpoint` and `layout`, whose valid values are per diagram type and per stored
#: state; `connection_ids`, which is only stated beside a hand-laid body; and `group`, which moves the file.
_PAIRED = sorted(_values(["APP@1.a", "APP@1.b"]))
PAIRS = list(itertools.combinations(_PAIRED, 2))


@pytest.fixture(scope="module")
def paired_model(awkward_model_original: AwkwardModel, tmp_path_factory: pytest.TempPathFactory) -> AwkwardModel:
    """One copy of the awkward model for every generated pair: what each call may not do is local to it."""
    return AwkwardModel(copy_repository(awkward_model_original.repo, tmp_path_factory.mktemp("pairs")),
                        awkward_model_original.shapes)


@settings(max_examples=40, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(data=st.data())
def test_any_pair_of_optional_arguments_keeps_the_diagram_whole(
    paired_model: AwkwardModel, data: st.DataObject,
) -> None:
    repo, shapes = paired_model.repo, paired_model.shapes
    values = _values(_pool(repo))
    first, second = data.draw(st.sampled_from(PAIRS), label="pair")
    diagram = data.draw(st.sampled_from([d for d in shapes.diagrams if d != shapes.sequence]), label="diagram")
    arguments = {first: data.draw(values[first], label=first), second: data.draw(values[second], label=second)}
    before = tree_digest(repo)

    answer = _called(lambda: mcp.artifact_edit_diagram(
        artifact_id=diagram, dry_run=False, repo_root=str(repo), **arguments))

    _held(repo, diagram, answer, before)


# ── An author's life with diagrams, as a state machine ───────────────────────────────────────────────

class DiagramLife(RuleBasedStateMachine):
    """Create, edit, re-sync, arrange and delete diagrams of a few elements of a copy of the self-model."""

    diagrams = Bundle("diagrams")

    def __init__(self) -> None:
        super().__init__()
        self.directory = Path(tempfile.mkdtemp(prefix="diagram-life-"))
        self.repo = copy_repository(SELF_MODEL, self.directory)
        self.pool = _pool(self.repo)
        self.made: set[str] = set()

    def teardown(self) -> None:
        context.whole_repo_cached.cache_clear()
        context.registry_cached.cache_clear()
        shutil.rmtree(self.directory, ignore_errors=True)

    def _step(self, diagram: str | None, act: Any) -> object:
        before = tree_digest(self.repo)
        answer = _called(act)
        if diagram is not None and diagram in self.made:
            _held(self.repo, diagram, answer, before)
        elif isinstance(answer, REFUSALS):
            assert tree_digest(self.repo) == before, answer
        return answer

    @rule(target=diagrams, members=st.data())
    def create(self, members: st.DataObject) -> str:
        chosen = members.draw(st.lists(st.sampled_from(self.pool), min_size=2, max_size=4, unique=True))
        answer = self._step(None, lambda: mcp.artifact_create_diagram(
            diagram_type="archimate-application", name=f"Life {len(self.made)}", entity_ids=chosen,
            dry_run=False, repo_root=str(self.repo)))
        assert isinstance(answer, dict) and answer["wrote"], answer
        made = str(answer["artifact_id"])
        self.made.add(made)
        return made

    @rule(diagram=diagrams, change=st.data())
    def edit(self, diagram: str, change: st.DataObject) -> None:
        values = _values(self.pool)
        argument = change.draw(st.sampled_from(["name", "keywords", "entity_ids", "authored_groupings", "status"]))
        value = change.draw(values[argument])
        self._step(diagram, lambda: mcp.artifact_edit_diagram(
            artifact_id=diagram, dry_run=False, repo_root=str(self.repo), **{argument: value}))

    @rule(diagram=diagrams)
    def sync(self, diagram: str) -> None:
        self._step(diagram, lambda: mcp.artifact_edit_diagram(
            artifact_id=diagram, puml="auto-sync", dry_run=False, repo_root=str(self.repo)))

    @rule(diagram=diagrams)
    def arrange(self, diagram: str) -> None:
        if not plantuml_available():
            return

        def arranged() -> object:
            read = read_whole_layout(diagram, repo_root=str(self.repo))
            keys = [str(row["key"]) for row in read["elements"]][:2]  # type: ignore[union-attr]
            return artifact_arrange_diagram(
                artifact_id=diagram, dry_run=False, repo_root=str(self.repo),
                intents=_INTENTS.validate_python([{"intent": "align", "keys": keys, "edge": "left"}]),
            )

        self._step(diagram, arranged)

    @rule(diagram=consumes(diagrams))
    def delete(self, diagram: str) -> None:
        answer = self._step(None, lambda: mcp.artifact_delete_diagram(
            artifact_id=diagram, dry_run=False, repo_root=str(self.repo)))
        assert isinstance(answer, dict) and answer["wrote"], answer
        self.made.discard(diagram)
        assert _store(self.repo).get_diagram(diagram) is None

    @invariant()
    def every_relation_drawn_is_the_models(self) -> None:
        store = _store(self.repo)
        model = {stable_conn_id(c) for c in store.connection_ids()}
        for diagram in self.made:
            record = store.get_diagram(diagram)
            assert record is not None, diagram
            recorded = {stable_conn_id(str(c)) for c in parse_diagram_file(record.path).frontmatter.get(
                "connection-ids-used") or []}
            assert recorded <= model, (diagram, recorded - model)


DiagramLife.TestCase.settings = settings(
    max_examples=4, stateful_step_count=6, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck),
)
test_an_author_s_life_with_diagrams_keeps_every_record_true = DiagramLife.TestCase
