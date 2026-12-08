"""arch-exchange: C19C v3.1 model-exchange CLI (D10, parent plan §4.5, WU-F4).

Import applies the Appendix E.4 migration table (WU-F3a); export inverts it (WU-F3b).
Both go through the ordinary ``artifact_write`` layer — the same validation the GUI/MCP
use — never raw file emission. Import is dry-run by default; pass ``--commit`` to write.

A diagram leaves as a portable file — one HTML file holding its picture and a reader that works without a
backend — through the backend serving the engagement, so the export is decided and recorded as every other
is (`portable-diagram`).

Usage:
    arch-exchange import --source <path> [--commit] [--repo <path>] [--schema <path>]
    arch-exchange export --out <path> [--scope <artifact-id> ...] [--repo <path>]
    arch-exchange portable-diagram <diagram-id> --out <path> [--repo <path>]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import quote

from pydantic import TypeAdapter

from src.application.exchange.export_model import ExportReport, export_model
from src.application.exchange.import_model import ImportReport
from src.application.exchange.ports import ExchangeDocumentError
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.cli import backend_write
from src.infrastructure.exchange.archimate_model_exchange import (
    ArchimateModelExchangeReader,
    ArchimateModelExchangeWriter,
)
from src.infrastructure.exchange.archimate_model_exchange.concept_mapping import DeclarativeConceptMapper
from src.infrastructure.exchange.archimate_model_exchange.write_adapter import ArtifactWriteExchangeAdapter
from src.infrastructure.mcp.artifact_mcp.context import default_engagement_repo_root


def _resolve_repo_root(repo_arg: str | None) -> Path:
    return Path(repo_arg).expanduser().resolve() if repo_arg else default_engagement_repo_root()


def _registry(root: Path) -> ArtifactRegistry:
    return ArtifactRegistry(shared_artifact_index([root]))


def _print_import_report(report: ImportReport) -> None:
    verb = "Imported" if report.committed else "Would import (dry run)"
    print(f"{verb}: {len(report.entities)} entities, {len(report.connections)} connections")
    for entity in report.entities:
        note = f"  [{entity.warning}]" if entity.warning else ""
        print(f"  {entity.action:>7}  {entity.artifact_id}  ({entity.name}){note}")
    for connection in report.connections:
        note = f"  [{connection.warning}]" if connection.warning else ""
        print(f"  {connection.action:>7}  {connection.artifact_id}{note}")
    for item in report.unmappable:
        print(f"  UNMAPPABLE  {item.kind} {item.concept_type!r} ({item.exchange_id}): {item.reason}")
    if not report.committed:
        print("Re-run with --commit to write these changes.")


def _print_export_report(report: ExportReport, out_path: str) -> None:
    print(f"Exported {len(report.entities)} entities, {len(report.connections)} connections to {out_path}")
    for item in report.unexportable:
        label = item.artifact_id or item.archimate_type
        print(f"  UNEXPORTABLE  {item.kind} {label}: {item.reason}")


def run_import(*, repo_root: Path, source: Path, schema: Path | None, commit: bool) -> ImportReport:
    source_bytes = source.read_bytes()
    if commit:
        base_url = backend_write.serving_url(repo_root)
        if schema:
            ArchimateModelExchangeReader(schema_path=str(schema)).read(source_bytes)
        answer = backend_write.post(base_url, "/api/exchange-imports", source_bytes, "application/xml")
        return TypeAdapter(ImportReport).validate_python(answer)
    document = ArchimateModelExchangeReader(schema_path=str(schema) if schema else None).read(source_bytes)
    return ArtifactWriteExchangeAdapter(repo_root).import_document(document, commit=False)


def run_export(*, repo_root: Path, out: Path, scope: list[str] | None) -> ExportReport:
    registry = _registry(repo_root)
    entity_ids = scope if scope else sorted(registry.entity_ids())
    report = export_model(entity_ids, entities=registry, connections=registry, mapper=DeclarativeConceptMapper())
    out.write_bytes(ArchimateModelExchangeWriter().write(report.document))
    return report


def run_portable_diagram(*, repo_root: Path, diagram_id: str, out: Path) -> int:
    """Write the portable file of *diagram_id* to *out*; its size in bytes."""
    base_url = backend_write.serving_url(repo_root)
    document = backend_write.fetch(base_url, f"/api/diagrams/{quote(diagram_id, safe='@')}/portable")
    out.write_bytes(document)
    return len(document)


def _cmd_portable_diagram(args: argparse.Namespace) -> int:
    try:
        size = run_portable_diagram(
            repo_root=_resolve_repo_root(args.repo), diagram_id=args.diagram_id, out=Path(args.out),
        )
    except backend_write.BackendWriteError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote the portable file of {args.diagram_id} to {args.out} ({size} bytes)")
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    repo_root = _resolve_repo_root(args.repo)
    try:
        report = run_import(
            repo_root=repo_root,
            source=Path(args.source),
            schema=Path(args.schema) if args.schema else None,
            commit=args.commit,
        )
    except (ExchangeDocumentError, backend_write.BackendWriteError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    _print_import_report(report)
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    repo_root = _resolve_repo_root(args.repo)
    report = run_export(repo_root=repo_root, out=Path(args.out), scope=args.scope)
    _print_export_report(report, args.out)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arch-exchange", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import", help="Import a C19C v3.1 model-exchange document")
    imp.add_argument("--source", required=True, metavar="PATH", help="Path to the C19C XML document")
    imp.add_argument("--commit", action="store_true", default=False, help="Write changes (default: dry run)")
    imp.add_argument("--repo", default=None, metavar="PATH", help="Target repo root (default: engagement repo)")
    imp.add_argument(
        "--schema", default=None, metavar="PATH", help="XSD schema for validation (dev/test only, never committed)"
    )
    imp.set_defaults(func=_cmd_import)

    exp = sub.add_parser("export", help="Export a C19C v3.1 model-exchange document")
    exp.add_argument("--out", required=True, metavar="PATH", help="Path to write the C19C XML document")
    exp.add_argument(
        "--scope", nargs="*", default=None, metavar="ARTIFACT_ID", help="Entity ids to export (default: every entity)"
    )
    exp.add_argument("--repo", default=None, metavar="PATH", help="Source repo root (default: engagement repo)")
    exp.set_defaults(func=_cmd_export)

    portable = sub.add_parser(
        "portable-diagram", help="Export a diagram as one HTML file that reads without a backend",
    )
    portable.add_argument("diagram_id", metavar="DIAGRAM_ID", help="The diagram to export")
    portable.add_argument("--out", required=True, metavar="PATH", help="Path to write the HTML file")
    portable.add_argument("--repo", default=None, metavar="PATH", help="Engagement repo root (default: the engagement)")
    portable.set_defaults(func=_cmd_portable_diagram)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
