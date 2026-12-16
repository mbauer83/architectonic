"""Apply the model commands of a canvas save and the diagram replacement in one staged write."""

from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from src.application.artifacts.repository import ArtifactRepository
from src.application.repo_path_helpers import rendered_path_for
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.domain.artifact_id import connection_id_as_written, parse_entity_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.verification.verifier_factory import build_artifact_verifier

from .batch_transaction import commit_staged_repo, create_staging_repo, location_in_live, path_in_live, text_in_live
from .boundary import assert_engagement_write_root
from .connection import add_connection
from .connection_delete import delete_connection_from_the_model
from .connection_edit import edit_connection
from .entity import create_entity
from .entity_delete import delete_entity
from .entity_edit import _UNSET, edit_entity
from .staged_state import StagedStore
from .types import WriteResult


@dataclass(frozen=True)
class CreateElement:
    op: Literal["model.element.create"]
    artifact_id: str
    name: str
    group: str
    artifact_type: str | None = None
    summary: str = ""
    specializations: tuple[str, ...] = ()
    attributes: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class RenameElement:
    op: Literal["model.element.rename"]
    artifact_id: str
    name: str


@dataclass(frozen=True)
class EditElement:
    """An element's details as its entity form edits them (`edit_entity`); a field left None is not changed.

    `properties` and `attribute_types` are patches key by key, as the form sends them: a key mapped to
    None is removed, an omitted key is kept.
    """

    op: Literal["model.element.edit"]
    artifact_id: str
    summary: str | None = None
    notes: str | None = None
    status: str | None = None
    group: str | None = None
    keywords: tuple[str, ...] | None = None
    specializations: tuple[str, ...] | None = None
    properties: dict[str, str | None] | None = None
    attribute_types: dict[str, str | None] | None = None


@dataclass(frozen=True)
class DeleteElement:
    op: Literal["model.element.delete"]
    artifact_id: str


@dataclass(frozen=True)
class DeleteRelation:
    """A relation deleted from the model on the canvas: taken out of every diagram that draws it, in the
    save's write (`delete_connection_from_the_model`). Taking a line off this diagram alone is the
    diagram's composition, and no command."""

    op: Literal["model.relation.delete"]
    artifact_id: str


@dataclass(frozen=True)
class ConnectElements:
    """A relation drawn on the canvas, or one whose details the canvas edits.

    As `EditElement`'s fields are, each detail is stated or left `None`: an edit changes what it states
    and keeps the rest, and `""` removes a multiplicity or empties the description. A create states what
    the new relation carries; what it leaves `None` it does not carry.
    """

    op: Literal["model.relation.create", "model.relation.edit"]
    artifact_id: str
    description: str | None = None
    src_multiplicity: str | None = None
    tgt_multiplicity: str | None = None

    def stated(self) -> dict[str, str]:
        """The details this command states, by `edit_connection`'s and `add_connection`'s names."""
        details = {
            "description": self.description, "src_multiplicity": self.src_multiplicity,
            "tgt_multiplicity": self.tgt_multiplicity,
        }
        return {name: value for name, value in details.items() if value is not None}


def _stated(value: object) -> object:
    """*value* as `edit_entity` reads a field: None, which the command uses for "not stated", is unset."""
    return _UNSET if value is None else value


def _listed(values: tuple[str, ...] | None) -> object:
    return _UNSET if values is None else list(values)


type CanvasCommand = CreateElement | RenameElement | EditElement | DeleteElement | DeleteRelation | ConnectElements
#: Every model command, for an `isinstance` that picks them out of a save's commands.
MODEL_COMMANDS = (CreateElement, RenameElement, EditElement, DeleteElement, DeleteRelation, ConnectElements)
#: The commands naming a relation, whose owner is the relation's source.
_RELATION_COMMANDS = (ConnectElements, DeleteRelation)
type SaveDiagram = Callable[[Path, StagedStore, ArtifactVerifier, Callable[[Path], None], bool], WriteResult]


def canvas_save(
    commands: Sequence[CanvasCommand], root: Path, catalogs: RuntimeCatalogs, dry_run: bool,
    live_repo: ArtifactRepository, save_diagram: SaveDiagram, changed: Callable[[list[Path]], None],
) -> WriteResult:
    assert_engagement_write_root(root)
    staging, staged = create_staging_repo(root)
    touched: set[Path] = set()
    live = shared_artifact_index(live_repo.repo_mounts)

    def stage() -> StagedStore:
        return StagedStore(live=live, live_root=root, staged_root=staged, touched_paths=touched,
                           domain_names=catalogs.ontology.known_domain_names())

    def context() -> tuple[StagedStore, ArtifactRegistry, ArtifactVerifier]:
        store = stage()
        registry = ArtifactRegistry(store)
        return store, registry, build_artifact_verifier(registry, catalogs=catalogs)

    def require(result: WriteResult) -> None:
        if not result.wrote or result.error_messages:
            raise ValueError(result.refused_because([staged, root]) or "The canvas change was refused")

    drawing = ExitStack()  # a diagram drawn in the stage is joined through the stage's own store
    try:
        drawing.enter_context(stage().drawing_its_diagrams())
        for command in commands:
            store, registry, verifier = context()
            # Model mutations can only change files inside this transaction. Enterprise
            # records remain available as diagram members and relationship targets.
            owner = (connection_id_as_written(command.artifact_id)[0]
                     if isinstance(command, _RELATION_COMMANDS) else command.artifact_id)
            if store.scope_of_entity(owner) == "enterprise":
                raise ValueError(f"The enterprise element {owner} is read-only here")
            match command:
                case CreateElement():
                    kind = catalogs.ontology.entity_type_prefixes().get(parse_entity_id(command.artifact_id).prefix)
                    if (kind is None or command.artifact_type not in (None, kind)
                            or registry.get_entity(command.artifact_id) is not None):
                        raise ValueError(f"Invalid or duplicate proposed element {command.artifact_id}")
                    result = create_entity(
                        repo_root=staged, verifier=verifier, clear_repo_caches=touched.add, artifact_type=kind,
                        name=command.name, summary=command.summary, notes=None, properties=command.attributes,
                        group=command.group, specializations=command.specializations, artifact_id=command.artifact_id,
                        version="0.1.0", status="draft", last_updated=None, dry_run=False,
                    )
                    require(result)
                    if result.artifact_id != command.artifact_id:
                        raise ValueError("The proposed element identity is already in use")
                case RenameElement():
                    require(edit_entity(
                        repo_root=staged, registry=registry, verifier=verifier, clear_repo_caches=touched.add,
                        artifact_id=command.artifact_id, name=command.name, repo=live_repo, dry_run=False,
                    ))
                case EditElement():
                    require(edit_entity(
                        repo_root=staged, registry=registry, verifier=verifier, clear_repo_caches=touched.add,
                        artifact_id=command.artifact_id, repo=live_repo, dry_run=False,
                        summary=_stated(command.summary), notes=_stated(command.notes),
                        keywords=_listed(command.keywords),
                        specializations=_listed(command.specializations),
                        properties=_stated(command.properties), attribute_types=_stated(command.attribute_types),
                        status=command.status, group=command.group,
                    ))
                case ConnectElements():
                    source, target, kind = connection_id_as_written(command.artifact_id)
                    if command.op == "model.relation.edit":
                        require(edit_connection(
                            repo_root=staged, registry=registry, verifier=verifier, clear_repo_caches=touched.add,
                            source_entity=source, connection_type=kind, target_entity=target,
                            dry_run=False, **command.stated(),
                        ))
                        continue
                    require(add_connection(
                        repo_root=staged, registry=registry, verifier=verifier, clear_repo_caches=touched.add,
                        source_entity=source, connection_type=kind, target_entity=target,
                        description=command.description or "", src_multiplicity=command.src_multiplicity or "",
                        tgt_multiplicity=command.tgt_multiplicity or "",
                        version="0.1.0", status="draft", last_updated=None, dry_run=False,
                    ))
        repo, _, verifier = context()
        diagram = save_diagram(staged, repo, verifier, touched.add, False)
        require(diagram)
        # The replacement first removes the diagram's references: a relation deleted from the model is then
        # taken out of every other diagram that draws it, and an element is protected by those still drawing it.
        for command in commands:
            if isinstance(command, DeleteRelation):
                source, target, kind = connection_id_as_written(command.artifact_id)
                _, registry, verifier = context()
                require(delete_connection_from_the_model(
                    repo_root=staged, registry=registry, verifier=verifier, clear_repo_caches=touched.add,
                    source_entity=source, target_entity=target, connection_type=kind, dry_run=False,
                ))
        for command in commands:
            if isinstance(command, DeleteElement):
                _, registry, _ = context()
                require(delete_entity(repo_root=staged, registry=registry, clear_repo_caches=touched.add,
                                      artifact_id=command.artifact_id, dry_run=False))
        for suffix in (".svg", ".png"):
            output = rendered_path_for(diagram.path, staged, suffix)
            if output.is_file():
                touched.add(output)
        if not dry_run:
            commit_staged_repo(live_root=root, staged_root=staged, touched_paths=touched,
                               rebuild_index=lambda result: changed(result.changed_paths + result.deleted_paths))
        verification = dict(diagram.verification or {})
        if "path" in verification:
            verification["path"] = path_in_live(verification["path"], staged_root=staged, live_root=root)
        verification["issues"] = [
            {**issue, "location": location_in_live(issue.get("location"), staged, root)}
            for issue in verification.get("issues", [])
        ]
        return replace(diagram, path=root / diagram.path.relative_to(staged), wrote=not dry_run,
                       warnings=[text_in_live(w, staged, root) for w in diagram.warnings], verification=verification)
    finally:
        drawing.close()
        staging.cleanup()
