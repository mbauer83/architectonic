"""Composition root for the artifact verifier: the application verifier wired to the
infrastructure adapters that give its ports real behaviour.

`ArtifactVerifier` lives in the application layer, which may not import infrastructure, so
its own fallback for the PlantUML syntax port is `_NullPumlSyntax`. That fallback is
correct for the application layer used in isolation and silently wrong everywhere a real
check was expected: `check_puml_syntax` defaults to True, so a verifier built without an
injected port reports a clean syntax result for every diagram without ever looking at one.

Wiring belongs here, once, rather than at each construction site. Per-site injection is
what allowed every production path — GUI, MCP, bulk write and delete, promotion, model
exchange — to run with the switch on and nothing behind it, and it would let the next
construction site regress the same way. `tests/architecture/test_verifier_composition.py`
enforces that infrastructure builds verifiers through this factory.

Cost is bounded by the pieces the syntax checker already provides: `check_puml_syntax=False`
for paths that must not spawn a subprocess at all, batching (one JVM per chunk of files)
for whole-repository verification, and the `ARCH_SKIP_PUML_SYNTAX` environment switch, which
stops the drawing and so also what reads it: the rendered picture's rules (W37x–W39x). A
missing `plantuml.jar` degrades to a W350 warning rather than an error.
"""

from __future__ import annotations

from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification._verifier_rules_rendered_picture import RenderedPictureRule
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.verification.verifier_ports import FileInventoryPort, IconLibrary
from src.infrastructure.icons.raster_codec import StoredPngInspector
from src.infrastructure.rendering.laid_out_rendering import drawn_for_source
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.verification.adapters import DefaultPumlSyntaxAdapter
from src.infrastructure.verification.kind_bindings import KIND_BINDINGS


def _syntax_port() -> DefaultPumlSyntaxAdapter:
    """The syntax port, reading each picture it renders before the picture is discarded.

    The checks on a rendered picture ride on the syntax check because that is where a picture
    already exists: a second render per diagram would turn a pass of seconds into one of minutes.
    They are therefore on exactly when the syntax check is, and cached with it.
    """
    return DefaultPumlSyntaxAdapter(
        picture_checks=RenderedPictureRule(read=read_rendered_picture, drawn=drawn_for_source)
    )


def build_artifact_verifier(
    registry: ArtifactRegistry | None = None,
    *,
    catalogs: RuntimeCatalogs,
    committed_repo: object | None = None,
    file_inventory: FileInventoryPort | None = None,
    check_puml_syntax: bool = True,
    icon_library: IconLibrary | None = None,
) -> ArtifactVerifier:
    """An ArtifactVerifier whose PlantUML syntax port actually runs PlantUML.

    Pass `check_puml_syntax=False` where spawning a subprocess is not acceptable; the port
    is then left unset rather than built, and the verifier skips the check explicitly
    instead of appearing to run one. Every kind's verifier is the one `kind_bindings` binds it to.
    """
    return ArtifactVerifier(
        registry,
        catalogs=catalogs,
        committed_repo=committed_repo,
        file_inventory=file_inventory,
        check_puml_syntax=check_puml_syntax,
        puml_syntax=_syntax_port() if check_puml_syntax else None,
        picture_inspector=StoredPngInspector(),
        icon_library=icon_library,
        kind_bindings=KIND_BINDINGS,
    )
