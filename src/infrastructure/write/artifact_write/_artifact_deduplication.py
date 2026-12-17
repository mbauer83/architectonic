"""Cross-repo artifact deduplication checks."""

from pathlib import Path

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, reader_scope
from src.application.identifier_allocator import get_default_allocator
from src.application.modeling.artifact_write import slugify
from src.domain.artifact_id import stable_id
from src.domain.ontology_representation.artifact_types import DiagramRecord, DocumentRecord, EntityRecord


def _is_self(artifact_id: str, exclude_artifact_id: str | None) -> bool:
    """True when ``artifact_id`` denotes the same artifact as ``exclude_artifact_id``.

    Compared on the stable short id so a slug difference (e.g. an in-flight rename
    or a short-form exclude id) never defeats self-exclusion (WS6 canonical identity).
    """
    return exclude_artifact_id is not None and stable_id(artifact_id) == stable_id(exclude_artifact_id)


def extract_friendly_slug(artifact_id: str) -> str:
    """Extract friendly slug from artifact ID (format: TYPE@epoch.random.slug)."""
    parts = artifact_id.split(".")
    return parts[-1] if len(parts) > 0 else artifact_id


def extract_random_part(artifact_id: str) -> str:
    """Extract random part from artifact ID (format: TYPE@epoch.random.slug)."""
    parts = artifact_id.split(".")
    return parts[1] if len(parts) > 1 else ""


def get_repository(repo_root: Path) -> ArtifactRepository:
    """Get or create an ArtifactRepository for the given repo root."""
    from src.infrastructure.artifact_index import shared_artifact_index

    return ArtifactRepository(shared_artifact_index([repo_root]), scope=UNRESTRICTED)


def repository_apart_from_this_write(repo_root: Path) -> ArtifactRepository:
    """What exists apart from the write being made, for the questions asked before it writes: is this id
    taken, is this name. A single write answers them from the live repository its stage overlays, which
    is indexed already; indexing the stage to learn the same thing cost a scan of the repository on every
    write. A batch or a canvas save asks its own stage, which holds what its earlier items made, through
    the store the write reads it by — never by indexing the stage, for the same reason."""
    from .single_write import live_root_of_a_single_write  # noqa: PLC0415 — single_write imports this package
    from .staged_state import this_repository_as_staged  # noqa: PLC0415 — staged_state reaches the index

    if (live := live_root_of_a_single_write(repo_root)) is not None:
        return get_repository(live)
    staged = this_repository_as_staged(repo_root)
    if staged is None:
        return get_repository(repo_root)
    # A stage's store answers the listings asked here (`list_entities`, `list_diagrams`, `list_documents`)
    # over what the write staged; it does not offer the whole read port — search, scratchpads, icons — which
    # nothing asks of it here. As `single_write` scopes and registers the same store.
    return ArtifactRepository(staged, scope=UNRESTRICTED)  # type: ignore[arg-type]


def check_entity_duplicate(
    repo: ArtifactRepository,
    artifact_type: str,
    friendly_slug: str,
    exclude_artifact_id: str | None = None,
) -> EntityRecord | None:
    """Check if entity with same type + slug exists. Returns the duplicate or None."""
    entities = repo.list_entities(artifact_type=artifact_type)
    for entity in entities:
        if _is_self(entity.artifact_id, exclude_artifact_id):
            continue
        if extract_friendly_slug(entity.artifact_id) == friendly_slug:
            return entity
    return None


def check_diagram_duplicate(
    repo: ArtifactRepository,
    diagram_type: str,
    friendly_slug: str,
    exclude_artifact_id: str | None = None,
) -> DiagramRecord | None:
    """Check if diagram with same type + slug exists. Returns the duplicate or None."""
    diagrams = repo.list_diagrams(diagram_type=diagram_type)
    for diagram in diagrams:
        if _is_self(diagram.artifact_id, exclude_artifact_id):
            continue
        if extract_friendly_slug(diagram.artifact_id) == friendly_slug:
            return diagram
    return None


def check_document_duplicate(
    repo: ArtifactRepository,
    doc_type: str,
    friendly_slug: str,
    exclude_artifact_id: str | None = None,
) -> DocumentRecord | None:
    """Check if document with same type + slug exists. Returns the duplicate or None."""
    documents = repo.list_documents(doc_type=doc_type)
    for document in documents:
        if _is_self(document.artifact_id, exclude_artifact_id):
            continue
        if extract_friendly_slug(document.artifact_id) == friendly_slug:
            return document
    return None


def first_free_document_title(repo: ArtifactRepository, doc_type: str, title: str) -> str:
    """*title*, or the first of "*title* (2)", "*title* (3)", … that `validate_document_unique` would accept.

    The rule a new document's name obeys is this module's, so the name a form proposes is asked of it
    rather than worked out again beside it: two analyses of the same architecture get the same default,
    and the second was refused when started.
    """
    taken = {extract_friendly_slug(doc.artifact_id) for doc in repo.list_documents(doc_type=doc_type)}
    stem = title.strip()
    numbered = (stem if n == 1 else f"{stem} ({n})" for n in range(1, len(taken) + 2))
    return next(one for one in numbered if slugify(one) not in taken)


def _as_its_writer_reads(repo: ArtifactRepository) -> ArtifactRepository:
    """`repo` as the writer of the write in progress reads it, for the question "is this name taken".

    A name is taken where its writer can see it taken. Refusing a name because something the writer
    cannot read bears it says that it is there, and these refusals name what they found; and nothing
    needs a type and name to be one artifact's alone — an artifact is its id. So a namesake in a space
    the writer cannot read is not looked at. Whether an *id* is taken is asked of everything, elsewhere.
    """
    return repo.read_as(reader_scope())


def validate_entity_unique(
    repo: ArtifactRepository,
    artifact_type: str,
    friendly_slug: str,
    exclude_artifact_id: str | None = None,
) -> None:
    """Raise ValueError if entity with same type + slug exists elsewhere."""
    dup = check_entity_duplicate(_as_its_writer_reads(repo), artifact_type, friendly_slug, exclude_artifact_id)
    if dup:
        raise ValueError(
            f"Entity with type '{artifact_type}' and name '{friendly_slug}' already exists: {dup.artifact_id}. "
            f"Artifact type + name must be unique across all repositories."
        )


def validate_diagram_unique(
    repo: ArtifactRepository,
    diagram_type: str,
    friendly_slug: str,
    exclude_artifact_id: str | None = None,
) -> None:
    """Raise ValueError if diagram with same type + slug exists elsewhere."""
    dup = check_diagram_duplicate(_as_its_writer_reads(repo), diagram_type, friendly_slug, exclude_artifact_id)
    if dup:
        raise ValueError(
            f"Diagram with type '{diagram_type}' and name '{friendly_slug}' already exists: {dup.artifact_id}. "
            f"Diagram type + name must be unique across all repositories."
        )


def validate_document_unique(
    repo: ArtifactRepository,
    doc_type: str,
    friendly_slug: str,
    exclude_artifact_id: str | None = None,
) -> None:
    """Raise ValueError if document with same type + slug exists elsewhere."""
    dup = check_document_duplicate(_as_its_writer_reads(repo), doc_type, friendly_slug, exclude_artifact_id)
    if dup:
        raise ValueError(
            f"Document with type '{doc_type}' and name '{friendly_slug}' already exists: {dup.artifact_id}. "
            f"Document type + name must be unique across all repositories."
        )


def ensure_unique_entity_random_part(
    artifact_id: str,
    artifact_type: str,
    repo: ArtifactRepository,
    prefix: str,
    friendly_name: str,
    max_retries: int = 10,
) -> str:
    """Ensure (type + random-part) is unique. Regenerates ID if random part collides.

    Different entities of the same type must not share the same random part.
    """
    random_part = extract_random_part(artifact_id)

    # Check if this random part is already used with this type
    for entity in repo.list_entities(artifact_type=artifact_type):
        if extract_random_part(entity.artifact_id) == random_part:
            # Random part collision - regenerate
            for _ in range(max_retries):
                new_id = get_default_allocator().allocate(prefix=prefix, name_hint=friendly_name)
                new_random = extract_random_part(new_id)
                # Verify new random part is unique
                collision = False
                for e in repo.list_entities(artifact_type=artifact_type):
                    if extract_random_part(e.artifact_id) == new_random:
                        collision = True
                        break
                if not collision:
                    return new_id
            # If we exhaust retries, raise error
            raise ValueError(
                f"Unable to generate unique ID for {artifact_type} '{friendly_name}' "
                f"after {max_retries} attempts. Random part collisions are extremely unlikely; "
                f"please try again."
            )
    return artifact_id
