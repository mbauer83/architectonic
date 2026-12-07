"""A value cached for the life of the process is either keyed by what it was read from or is the
deployment's own. [4b.1]

One backend serves several engagements. A function cached without arguments answers the same for all of
them, for as long as the process runs — which is right for the ontology, the module registry and the
tools on the machine, and wrong for anything read from an engagement's repository: the second engagement
would be served the first one's.

So every module-level function cached without an argument to key it by is listed here, with what it
holds. One added later fails until someone has said which of the two it is; one that takes arguments is
keyed by them, and a repository root or a set of roots among them is what makes it an engagement's.
"""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"
_CACHING = {"cache", "lru_cache"}

#: Argument-less process caches, and why each is the same for every engagement.
DEPLOYMENT_WIDE = {
    # The ontology and the registries of modules and diagram types: shipped with the product.
    "infrastructure/app_bootstrap.py::get_module_registry",
    "infrastructure/app_bootstrap.py::process_runtime_catalogs",
    "infrastructure/app_bootstrap.py::shipped_runtime_catalogs",
    "infrastructure/app_bootstrap.py::get_complete_module_registry",
    "infrastructure/app_bootstrap.py::complete_diagram_type_catalog",
    "infrastructure/diagram_type_registry.py::_registry",
    "infrastructure/diagram_type_registry.py::suppressed_stereotype_tokens",
    "infrastructure/write/artifact_write/diagram_references.py::_registry",
    "infrastructure/write/artifact_write/diagram_references.py::_symmetric_conn_types",
    "infrastructure/write/artifact_write/type_guidance.py::_registry",
    "infrastructure/write/artifact_write/help.py::_registry",
    "infrastructure/write/artifact_write/help.py::_ontology",
    "infrastructure/write/artifact_write/connection.py::_junction_types",
    "infrastructure/write/artifact_write/diagram_confidentiality.py::_assurance_diagram_type_names",
    "infrastructure/rendering/diagram_builder.py::_registry",
    "infrastructure/rendering/diagram_builder.py::junction_type_names",
    "infrastructure/rendering/diagram_builder.py::_nesting_conn_types",
    "infrastructure/rendering/diagram_builder.py::_flow_conn_types",
    "infrastructure/rendering/diagram_builder.py::_entity_type_order",
    "infrastructure/repository_upgrade/fs_adapter.py::_known_entity_type_names",
    "infrastructure/assurance/architecture_basis.py::_ontology",
    "diagram_types/c4/_projection_deployment.py::_deployment_host_types",
    # The route policy: one manifest for the application.
    "infrastructure/rest/route_policy/_matching.py::_matchers",
    # The machine: where its tools are, which verifier engine this build is, and which faces its fontconfig
    # gives the generic families a rasterised picture is drawn in.
    "infrastructure/rendering/generic_font_families.py::host_generic_families",
    "application/verification/artifact_verifier_syntax.py::find_plantuml_jar",
    "application/verification/artifact_verifier_syntax.py::find_graphviz_dot",
    "application/verification/artifact_verifier_incremental.py::verifier_engine_signature",
    "infrastructure/search/provider.py::_process_encoder",
    # The access runtime of a backend without accounts: no engagement is named in it.
    "infrastructure/identity/runtime.py::single_user_access",
    # The common-password list the password rule reads: shipped with the product.
    "domain/identity/password_rule.py::_common",
}


def _is_caching(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
    return name in _CACHING


def _process_caches() -> dict[str, int]:
    """Every module-level cached function, with how many parameters key it."""
    found = {}
    for module in sorted(_SRC.rglob("*.py")):
        for node in ast.parse(module.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef) and any(_is_caching(d) for d in node.decorator_list):
                arguments = node.args
                keyed_by = len(arguments.args) + len(arguments.kwonlyargs) + len(arguments.posonlyargs)
                found[f"{module.relative_to(_SRC).as_posix()}::{node.name}"] = keyed_by
    return found


def test_the_scan_finds_the_caches() -> None:
    caches = _process_caches()

    assert len(caches) > 30
    assert caches["infrastructure/mcp/artifact_mcp/context.py::whole_repo_cached"] == 1


def test_every_cache_without_a_key_is_one_the_whole_deployment_shares() -> None:
    unkeyed = {name for name, keyed_by in _process_caches().items() if keyed_by == 0}

    assert unkeyed - DEPLOYMENT_WIDE == set(), "decide whether these hold an engagement's content"
    assert DEPLOYMENT_WIDE - unkeyed == set(), "listed, and no longer an argument-less cache"
