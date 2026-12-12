"""The command line of the broken-reference cleanup: `cleanup_broken_refs` asked from a shell.

    uv run python -m src.infrastructure.write.artifact_write.cleanup_broken_refs [--execute] [--json]

`--json` prints the answer REST and MCP give (`cleanup_answer`); without it, the same report as text.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.write.artifact_write.cleanup_broken_refs import (
    EnterpriseCheckoutBehind,
    cleanup_answer,
    cleanup_broken_refs,
)


def main(argv: list[str] | None = None) -> None:
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(
        prog="arch-cleanup-broken-refs",
        description=(
            "Find and remove broken global-entity-reference proxies in an engagement repo. "
            "Default is dry-run; pass --execute to apply changes."
        ),
    )
    parser.add_argument("--repo-root", default=None, help="Engagement repo root (default: from arch-init)")
    parser.add_argument("--enterprise-root", default=None, help="Enterprise repo root (default: from arch-init)")
    parser.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Apply changes (default: dry-run only)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=False,
        help="Output JSON instead of human-readable text",
    )
    args = parser.parse_args(argv)

    from src.infrastructure.workspace.workspace_init import load_init_state

    ws = load_init_state()

    eng_root = (
        Path(args.repo_root)
        if args.repo_root
        else (Path(ws["engagement_root"]) if ws and "engagement_root" in ws else None)
    )
    ent_root = (
        Path(args.enterprise_root)
        if args.enterprise_root
        else (Path(ws["enterprise_root"]) if ws and "enterprise_root" in ws else None)
    )
    if eng_root is None or ent_root is None:
        parser.error("Could not resolve repo roots. Pass --repo-root and --enterprise-root or run arch-init.")

    # The notices are the review flow's, which is built on this package: asked for here, where the command is
    # put together, not by the cleanup itself.
    from src.infrastructure.enterprise_review.change_notice_store import awaiting_take_back_in  # noqa: PLC0415

    try:
        report = cleanup_broken_refs(
            eng_root, ent_root, dry_run=not args.execute,
            awaiting_take_back=awaiting_take_back_in(eng_root, ent_root),
        )
    except EnterpriseCheckoutBehind as refused:
        print(str(refused), file=sys.stderr)
        raise SystemExit(1) from refused

    if args.json:
        print(json.dumps(cleanup_answer(report, dry_run=not args.execute), indent=2))
        return

    mode = "DRY RUN" if not args.execute else "EXECUTED"
    print(f"\n=== Broken-reference cleanup [{mode}] ===\n")
    if report.awaiting_take_back:
        print(f"Left alone, a rejected promotion can be taken back from each ({len(report.awaiting_take_back)}):")
        for one in report.awaiting_take_back:
            print(f"  • {one['reference_id']}: restored from {one['restore_from']}")
        print()
    if not report.broken_grfs:
        print("No broken global-entity-references found.")
        return

    print(f"Broken GRFs ({len(report.broken_grfs)}):")
    for g in report.broken_grfs:
        print(f"  • {g}")

    print(f"\nActions ({len(report.actions)}):")
    for a in report.actions:
        verb = "Would" if not args.execute else "Did"
        print(f"  [{a.kind}] {a.path}")
        print(f"          {verb}: {a.detail}")

    if report.errors:
        print(f"\nErrors ({len(report.errors)}):")
        for e in report.errors:
            print(f"  ✗ {e}")
    elif args.execute:
        print("\nCompleted successfully.")
