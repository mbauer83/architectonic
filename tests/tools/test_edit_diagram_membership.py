"""`entity_ids` on edit means the same thing it means on create: this is what the diagram draws.

It used to mean something else. On `artifact_create_diagram` it is the membership and the body is
generated from it; on `artifact_edit_diagram` it only rewrote `entity-ids-used`, so an agent removing
an entity got a diagram that looked updated, still drew the entity, and still refused that entity's
deletion — and the next `puml="auto-sync"` recorded the reference again, because a reconcile unions
the body's entities with the frontmatter's. The workaround was to delete and recreate the diagram.

The three diagrams whose body is not the generator's to rewrite are refused instead of
half-updated, each with the operation that does work.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.artifact_write import generate_diagram_id
from src.infrastructure import diagram_body_ownership
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_body_ownership import HandWrittenBody
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.write.artifact_write.diagram_membership import membership_refusal
from src.infrastructure.write.artifact_write.parse_existing import ParsedDiagram, parse_diagram_file


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _entity(repo: Path, artifact_type: str, name: str) -> str:
    result = mcp.artifact_create_entity(
        artifact_type=artifact_type, name=name, summary=f"Summary for {name}",
        dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result
    return str(result["artifact_id"])


def _frontmatter(path: Path) -> dict:
    _, fm, _ = path.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(fm)


def _body(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("---", 2)[2]


def _alias(artifact_id: str) -> str:
    prefix, rest = artifact_id.split("@", 1)
    return f"{prefix}_{rest.split('.')[1]}".replace("-", "_")


def _connections_and_body(path: Path) -> tuple[list[str], str]:
    """What the diagram records as drawn and the body that draws it, through the diagram's own reader:
    a connection id holds the three dashes `_frontmatter` splits on."""
    parsed = parse_diagram_file(path)
    return list(parsed.frontmatter.get("connection-ids-used") or []), parsed.puml_body


def _short(artifact_id: str) -> str:
    """The id without its slug, the form every tool accepts beside the full one."""
    return ".".join(artifact_id.split(".")[:2])


def _diagram_of(repo: Path, entity_ids: list[str]) -> tuple[str, Path]:
    """A generated ArchiMate view of *entity_ids* — the kind whose body the generator owns."""
    diagram_id = generate_diagram_id("archimate-motivation", "Membership View")
    created = mcp.artifact_create_diagram(
        diagram_type="archimate-motivation", name="Membership View",
        artifact_id=diagram_id, entity_ids=entity_ids,
        dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"], created
    return diagram_id, repo / str(created["path"])


class TestStatingTheMembership:
    def test_a_removed_member_leaves_the_frontmatter_and_the_body(self, repo: Path) -> None:
        kept = _entity(repo, "goal", "Kept Goal")
        dropped = _entity(repo, "goal", "Dropped Goal")
        diagram_id, path = _diagram_of(repo, [kept, dropped])
        assert _alias(dropped) in _body(path)

        result = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[kept], dry_run=False, repo_root=str(repo)
        )

        assert result["wrote"], result
        assert _frontmatter(path)["entity-ids-used"] == [kept]
        assert _alias(dropped) not in _body(path)
        assert _alias(kept) in _body(path)

    def test_the_removal_survives_an_auto_sync(self, repo: Path) -> None:
        """The trap: a reconcile unions the body's entities back in, undoing a frontmatter-only edit."""
        kept = _entity(repo, "goal", "Kept Goal")
        dropped = _entity(repo, "goal", "Dropped Goal")
        diagram_id, path = _diagram_of(repo, [kept, dropped])
        mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[kept], dry_run=False, repo_root=str(repo)
        )

        synced = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml="auto-sync", dry_run=False, repo_root=str(repo)
        )

        assert synced["wrote"], synced
        assert _frontmatter(path)["entity-ids-used"] == [kept]

    def test_a_member_can_be_added(self, repo: Path) -> None:
        first = _entity(repo, "goal", "First Goal")
        second = _entity(repo, "goal", "Second Goal")
        diagram_id, path = _diagram_of(repo, [first])

        result = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[first, second], dry_run=False, repo_root=str(repo)
        )

        assert result["wrote"], result
        assert set(_frontmatter(path)["entity-ids-used"]) == {first, second}
        assert _alias(second) in _body(path)

    def test_members_named_by_their_short_ids_are_drawn_with_what_connects_them(self, repo: Path) -> None:
        """Omitted `connection_ids` means what the model connects the members with, however they are
        named. In the short form the edit recorded no connection and drew the members apart, where the
        same members in the same form on create were drawn connected."""
        driver = _entity(repo, "driver", "Market Pressure")
        goal = _entity(repo, "goal", "Answer Faster")
        outcome = _entity(repo, "outcome", "Shorter Waits")
        for source, target in ((driver, goal), (goal, outcome)):
            joined = mcp.artifact_add_connection(
                source_entity=source, connection_type="archimate-influence", target_entity=target,
                dry_run=False, repo_root=str(repo),
            )
            assert joined["wrote"], joined
        diagram_id, path = _diagram_of(repo, [driver, goal])
        in_full = [driver, goal, outcome]

        named_in_full = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=in_full, dry_run=False, repo_root=str(repo)
        )
        assert named_in_full["wrote"], named_in_full
        drawn_in_full = _connections_and_body(path)
        mcp.artifact_edit_diagram(artifact_id=diagram_id, entity_ids=[driver], dry_run=False, repo_root=str(repo))

        named_short = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[_short(member) for member in in_full], dry_run=False,
            repo_root=str(repo),
        )

        assert named_short["wrote"], named_short
        assert len(drawn_in_full[0]) == 2
        assert _connections_and_body(path) == drawn_in_full

    def test_regrouping_alone_keeps_the_relations_the_diagram_draws(self, repo: Path) -> None:
        """An edit that names no members states nothing about what is drawn. A box added to a diagram
        whose author drew none of the model's relations adopted all of them."""
        driver = _entity(repo, "driver", "Market Pressure")
        goal = _entity(repo, "goal", "Answer Faster")
        joined = mcp.artifact_add_connection(
            source_entity=driver, connection_type="archimate-influence", target_entity=goal,
            dry_run=False, repo_root=str(repo),
        )
        assert joined["wrote"], joined
        diagram_id, path = _diagram_of(repo, [driver, goal])
        undrawn = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[driver, goal], connection_ids=[], dry_run=False,
            repo_root=str(repo),
        )
        assert undrawn["wrote"], undrawn
        assert _connections_and_body(path)[0] == []

        boxed = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, authored_groupings=[{"label": "Both", "entity-ids": [driver, goal]}],
            dry_run=False, repo_root=str(repo),
        )

        assert boxed["wrote"], boxed
        recorded, body = _connections_and_body(path)
        assert recorded == []
        assert '"Both"' in body
        drawn_between = [
            line for line in body.splitlines()
            if _alias(driver) in line and _alias(goal) in line and "[hidden]" not in line
        ]
        assert drawn_between == []

    def test_it_composes_with_the_rest_of_the_edit(self, repo: Path) -> None:
        """A membership change is part of one write, so nothing else the call carries is dropped."""
        kept = _entity(repo, "goal", "Kept Goal")
        dropped = _entity(repo, "goal", "Dropped Goal")
        diagram_id, path = _diagram_of(repo, [kept, dropped])

        result = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[kept], version="0.2.0",
            dry_run=False, repo_root=str(repo),
        )

        assert result["wrote"], result
        fm = _frontmatter(path)
        assert fm["entity-ids-used"] == [kept]
        assert fm["version"] == "0.2.0"

    def test_a_dry_run_writes_nothing(self, repo: Path) -> None:
        kept = _entity(repo, "goal", "Kept Goal")
        dropped = _entity(repo, "goal", "Dropped Goal")
        diagram_id, path = _diagram_of(repo, [kept, dropped])

        mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[kept], dry_run=True, repo_root=str(repo)
        )

        assert set(_frontmatter(path)["entity-ids-used"]) == {kept, dropped}


class TestARegeneratedBodyDrawsWhatTheDiagramStatesAboutItsDrawings:
    """A second drawing of an element, and a box that holds only second drawings, are the diagram's
    own statements. Both writes that regenerate a stored body drew neither: the frontmatter went on
    stating them, the picture lost them, and a reconcile then removed the box as emptied."""

    _AGAIN = "goal-again"
    _BOX = "Second Team"

    def _with_a_second_drawing(self, repo: Path) -> tuple[str, Path, list[str], str]:
        driver = _entity(repo, "driver", "Market Pressure")
        goal = _entity(repo, "goal", "Answer Faster")
        diagram_id, path = _diagram_of(repo, [driver, goal])
        stated = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[driver, goal],
            diagram_entities={"occurrence": [{"id": self._AGAIN, "backing_entity_id": goal}]},
            authored_groupings=[{"label": self._BOX, "entity-ids": [self._AGAIN]}],
            dry_run=False, repo_root=str(repo),
        )
        assert stated["wrote"], stated
        return diagram_id, path, [driver, goal], f"{_alias(goal)}__2"

    def _boxes(self, path: Path) -> list[tuple[object, object]]:
        stored = parse_diagram_file(path).frontmatter.get("authored-groupings") or []
        return [(box.get("label"), box.get("entity-ids")) for box in stored]

    def test_statements_made_beside_the_membership_are_drawn(self, repo: Path) -> None:
        _diagram_id, path, _members, second_drawing = self._with_a_second_drawing(repo)

        body = parse_diagram_file(path).puml_body

        assert second_drawing in body
        assert f'"{self._BOX}"' in body

    def test_restating_the_membership_keeps_the_second_drawing_and_its_box(self, repo: Path) -> None:
        diagram_id, path, members, second_drawing = self._with_a_second_drawing(repo)

        result = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=members, dry_run=False, repo_root=str(repo)
        )

        assert result["wrote"], result
        body = parse_diagram_file(path).puml_body
        assert second_drawing in body
        assert f'"{self._BOX}"' in body

    def test_a_reconcile_keeps_the_second_drawing_and_its_box(self, repo: Path) -> None:
        diagram_id, path, _members, second_drawing = self._with_a_second_drawing(repo)

        synced = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml="auto-sync", dry_run=False, repo_root=str(repo)
        )

        assert synced["wrote"], synced
        assert not [warning for warning in synced["warnings"] if "left the diagram" in warning]
        assert self._boxes(path) == [(self._BOX, [self._AGAIN])]
        body = parse_diagram_file(path).puml_body
        assert second_drawing in body
        assert f'"{self._BOX}"' in body

    def test_a_second_drawing_of_a_member_that_left_goes_with_it(self, repo: Path) -> None:
        """The box is kept for a drawing the diagram still makes, not for any id it once named."""
        diagram_id, path, members, second_drawing = self._with_a_second_drawing(repo)
        driver, _goal = members
        narrowed = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, entity_ids=[driver], dry_run=False, repo_root=str(repo)
        )
        assert narrowed["wrote"], narrowed
        assert second_drawing not in parse_diagram_file(path).puml_body

        synced = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml="auto-sync", dry_run=False, repo_root=str(repo)
        )

        assert synced["wrote"], synced
        assert self._boxes(path) == []
        assert second_drawing not in parse_diagram_file(path).puml_body


class TestWhenTheBodyIsNotTheGeneratorsToRewrite:
    def test_a_manual_layout_diagram_is_refused_with_the_alternative(self, repo: Path) -> None:
        kept = _entity(repo, "goal", "Kept Goal")
        dropped = _entity(repo, "goal", "Dropped Goal")
        diagram_id, path = _diagram_of(repo, [kept, dropped])
        assert mcp.artifact_edit_diagram(
            artifact_id=diagram_id, manual_layout=True, dry_run=False, repo_root=str(repo)
        )["wrote"]

        with pytest.raises(ValueError, match="manual-layout"):
            mcp.artifact_edit_diagram(
                artifact_id=diagram_id, entity_ids=[kept], dry_run=False, repo_root=str(repo)
            )

        assert set(_frontmatter(path)["entity-ids-used"]) == {kept, dropped}

    def test_the_refusal_names_what_to_do_instead(self, repo: Path) -> None:
        kept = _entity(repo, "goal", "Kept Goal")
        diagram_id, _ = _diagram_of(repo, [kept])
        mcp.artifact_edit_diagram(
            artifact_id=diagram_id, manual_layout=True, dry_run=False, repo_root=str(repo)
        )

        with pytest.raises(ValueError, match="puml"):
            mcp.artifact_edit_diagram(
                artifact_id=diagram_id, entity_ids=[kept], dry_run=False, repo_root=str(repo)
            )


    def test_handing_the_body_back_and_naming_the_members_is_one_edit(self, repo: Path) -> None:
        """`manual_layout=false` beside `entity_ids` was refused for being manual-layout, with the
        advice to set `manual_layout=false`; the same two statements in two calls were accepted."""
        kept = _entity(repo, "goal", "Kept Goal")
        dropped = _entity(repo, "goal", "Dropped Goal")
        diagram_id, path = _diagram_of(repo, [kept, dropped])
        assert mcp.artifact_edit_diagram(
            artifact_id=diagram_id, manual_layout=True, dry_run=False, repo_root=str(repo)
        )["wrote"]

        result = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, manual_layout=False, entity_ids=[kept], dry_run=False, repo_root=str(repo)
        )

        assert result["wrote"], result
        stored = _frontmatter(path)
        assert stored["entity-ids-used"] == [kept]
        assert stored.get("manual-layout") is not True
        assert _alias(dropped) not in _body(path)


class TestSupplyingABodyIsADifferentRequest:
    def test_puml_with_entity_ids_still_takes_the_callers_body(self, repo: Path) -> None:
        """Unchanged behaviour: the caller supplies both the picture and the membership."""
        first = _entity(repo, "goal", "First Goal")
        second = _entity(repo, "goal", "Second Goal")
        diagram_id, path = _diagram_of(repo, [first, second])
        hand_written = (
            f"@startuml {diagram_id}\n\ntitle Membership View\n\n"
            f'rectangle "First Goal" <<Goal>> as {_alias(first)}\n\n@enduml\n'
        )

        result = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml=hand_written, entity_ids=[first], connection_ids=[],
            dry_run=False, repo_root=str(repo),
        )

        assert result["wrote"], result
        assert _frontmatter(path)["entity-ids-used"] == [first]
        assert _alias(second) not in _body(path)


class TestWhichDiagramsOwnTheirMembershipElsewhere:
    """The two remaining refusals, over the rule directly — building a projector-owned diagram
    through the tools would test the diagram type, not the rule."""

    def _parsed(self, frontmatter: dict, bindings: list | None = None) -> ParsedDiagram:
        return ParsedDiagram(
            frontmatter=frontmatter, puml_body="", raw_text="",
            bindings=bindings or [], view_derivations=[],
        )

    #: Who owns a diagram's membership is the diagram type's answer, so the rule needs the catalog.
    _VERIFIER = SimpleNamespace(runtime_catalogs=process_runtime_catalogs())

    @pytest.fixture(autouse=True)
    def _store(self, repo: Path) -> None:
        """An empty repository: a body generated from no members, to compare a stored body with."""
        self.repo = repo
        self.store = ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED)

    def _refusal(self, frontmatter: dict, **stated: bool | None) -> ValueError | None:
        return membership_refusal(
            self._parsed(frontmatter), self._VERIFIER,  # type: ignore[arg-type]
            store=self.store, repo_root=self.repo, **stated,
        )

    def test_a_generated_archimate_view_is_allowed(self) -> None:
        assert self._refusal({"diagram-type": "archimate-motivation", "entity-ids-used": []}) is None

    @pytest.mark.parametrize(
        "statements",
        [
            {"display_labels": {"GOL@1.aa.x": "Short"}},
            {"occurrence": []},
            {"display_icons": {}},
            {"type_icons": {}},
            {},
        ],
    )
    def test_an_archimate_view_that_states_something_about_an_instance_is_still_allowed(
        self, statements: dict
    ) -> None:
        """B96: for ArchiMate, `diagram-entities` holds statements about instances, not the membership."""
        assert self._refusal({"diagram-type": "archimate-motivation", "diagram-entities": statements}) is None

    def test_a_standalone_diagram_is_pointed_at_diagram_entities(self) -> None:
        refusal = self._refusal({"diagram-type": "activity", "diagram-entities": {"step": []}})

        assert refusal is not None
        assert "diagram_entities" in str(refusal)

    def test_a_model_backed_diagram_is_pointed_at_its_binding(self) -> None:
        refusal = self._refusal(
            {"diagram-type": "c4-container", "diagram-entities": {"_scope_entity_id": "APP@1.AbcDef.thing"}}
        )

        assert refusal is not None
        assert "scoped-by" in str(refusal)

    def test_a_manual_layout_diagram_is_pointed_at_puml(self) -> None:
        refusal = self._refusal({"diagram-type": "archimate-motivation", "manual-layout": True})

        assert refusal is not None
        assert "puml" in str(refusal)

    def test_the_body_is_asked_the_replacements_question(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """One ownership question for every regenerating write: the edit delegates to `written_by_hand`, the
        function the replacement guard asks, and words its refusal as the replacement does."""
        asked: list[str] = []

        def by_hand(frontmatter: dict, body: str, **_: object) -> HandWrittenBody:
            asked.append(body)
            return HandWrittenBody(boxes=("Kept By Hand",))

        monkeypatch.setattr(diagram_body_ownership, "written_by_hand", by_hand)
        frontmatter = {"diagram-type": "archimate-motivation", "artifact-id": "ARC@1.aa.view"}

        refusal = self._refusal(frontmatter)

        assert asked == [""]
        assert isinstance(refusal, diagram_body_ownership.BodyWrittenByHand)
        assert str(refusal).startswith("Diagram 'ARC@1.aa.view' has a picture drawn by hand: ")
        assert '"Kept By Hand"' in str(refusal) and "manual_layout: false" in str(refusal)
        assert self._refusal(frontmatter, manual_layout=False) is None, "giving the body up is not asked"
        assert asked == [""]
