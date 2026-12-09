"""What a diagram's type says that a write of one of its diagrams asks: none of it for a type the
running product does not know."""

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.diagram_format_version import FIRST_FORMAT_VERSION
from src.domain.diagrams.rendering_options import RenderingOption


def written_format_version(verifier: ArtifactVerifier, diagram_type: str) -> int:
    """The stored format version the running product writes for `diagram_type`."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module.diagram_format_version if module is not None else FIRST_FORMAT_VERSION


def declared_rendering_options(verifier: ArtifactVerifier, diagram_type: str) -> tuple[RenderingOption, ...]:
    """The rendering options `diagram_type` offers; none for a type the running product does not know."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module.rendering_options if module is not None else ()


def is_a_table(verifier: ArtifactVerifier, diagram_type: str) -> bool:
    """Whether `diagram_type` is a table its own module edits, rather than a picture."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module is not None and module.body_is_a_table
