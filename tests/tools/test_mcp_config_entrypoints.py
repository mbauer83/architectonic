from __future__ import annotations

import asyncio
import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write

ROOT = Path(__file__).resolve().parents[2]

#: The four hints MCP defines. A host warns a user with these before invoking a tool, so a hint
#: left unset is one a host cannot warn about — which is why the check below is `isinstance(bool)`
#: rather than truthiness: `None` is what an unannotated tool answers, and it reads as "false".
SAFETY_HINTS = ("read_only_hint", "destructive_hint", "idempotent_hint", "open_world_hint")

READ_MOUNTS = (("arch-repo-read", mcp_read), ("arch-assurance-read", mcp_assurance_read))
WRITE_MOUNTS = (("arch-repo-write", mcp_write), ("arch-assurance-write", mcp_assurance_write))
ALL_MOUNTS = READ_MOUNTS + WRITE_MOUNTS


def _served_tools(server: Any) -> dict[str, Any]:
    """The tools a client is served, through the accessor a client goes through.

    `server.list_tools()` rather than `server._tool_manager.list_tools()`: the public one needs no
    `# type: ignore[attr-defined]`, and it is the same call the transport makes, so a tool that
    registered but does not survive the listing cannot pass this file.
    """
    return {tool.name: tool for tool in asyncio.run(server.list_tools())}


def _load_json(relative_path: str) -> dict:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def test_project_scripts_do_not_expose_legacy_arch_model_stdio_aliases() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    scripts = project["project"]["scripts"]

    assert "arch-model-read" not in scripts
    assert "arch-model-write" not in scripts


def test_checked_in_mcp_configs_use_supported_stdio_entrypoints() -> None:
    # Every checked-in stdio entrypoint must be a supported console script. The two
    # architecture servers are always present; the assurance servers are optional
    # (documented opt-in), so this is a subset check rather than exact equality.
    supported = {
        "arch-mcp-stdio-read",
        "arch-mcp-stdio-write",
        "arch-mcp-stdio-assurance-read",
        "arch-mcp-stdio-assurance-write",
    }
    supported_args = {("run", command) for command in supported}
    required_args = {("run", "arch-mcp-stdio-read"), ("run", "arch-mcp-stdio-write")}

    claude_config = _load_json(".mcp.json")
    vscode_config = _load_json(".vscode/mcp.json")

    claude_args = {tuple(server["args"]) for server in claude_config["mcpServers"].values()}
    vscode_args = {tuple(server["args"]) for server in vscode_config["servers"].values()}

    assert claude_args <= supported_args, f"unsupported entrypoint in .mcp.json: {claude_args - supported_args}"
    assert vscode_args <= supported_args, f"unsupported entrypoint in .vscode/mcp.json: {vscode_args - supported_args}"
    assert required_args <= claude_args
    assert required_args <= vscode_args


@pytest.mark.parametrize(("mount", "server"), ALL_MOUNTS, ids=[name for name, _ in ALL_MOUNTS])
def test_every_tool_on_every_mount_declares_all_four_safety_hints(mount: str, server: Any) -> None:
    """A tool that declares no hints is a tool a host cannot warn a user about.

    This is a loop over the served surface rather than a list of names, and that is the whole
    point. The write mount was covered by an enumeration of sixteen tools, so it reported green
    while all forty-five tools on the two assurance mounts carried `annotations=None` — a new
    unannotated tool would have passed it too. An audit found the gap; a test should have.
    """
    tools = _served_tools(server)
    assert tools, f"{mount} served no tools, which would make every assertion below vacuous"

    for name, tool in tools.items():
        annotations = tool.annotations
        assert annotations is not None, f"{mount}/{name} declares no annotations"
        for hint in SAFETY_HINTS:
            value = getattr(annotations, hint)
            assert isinstance(value, bool), f"{mount}/{name}.{hint} is {value!r}, not a bool"


@pytest.mark.parametrize(("mount", "server"), ALL_MOUNTS, ids=[name for name, _ in ALL_MOUNTS])
def test_every_tool_on_every_mount_serves_an_object_input_schema(
    mount: str, server: Any
) -> None:
    """MCPServer derives JSON Schema from each Python signature and serves it as ``inputSchema``.

    The schema belongs to the protocol surface, not to a JavaScript-specific zod/joi/yup call at
    each registration site. Assert the object a client receives so a framework or registration
    change cannot silently leave a tool unvalidated.
    """
    tools = _served_tools(server)
    assert tools, f"{mount} served no tools, which would make every assertion below vacuous"

    for name, tool in tools.items():
        schema = tool.input_schema
        assert isinstance(schema, dict), f"{mount}/{name}.input_schema is not an object"
        assert schema.get("type") == "object", f"{mount}/{name}.input_schema: {schema}"


def test_only_the_genuinely_nullary_tools_serve_an_empty_input_schema() -> None:
    """A tool with no parameters answers one question only, and each of these has a reason.

    ``{"type": "object", "properties": {}}`` is a valid schema and a poor contract: it tells a caller
    the tool takes nothing, so if the tool *does* have something to be scoped or previewed by, the
    schema is a promise the product cannot keep. Eleven tools served one; an external MCP index
    flagged them as untyped, and taking that seriously rather than explaining it away found four real
    missing parameters that already existed one layer down (`analysis_id` on three completeness
    profiles, then on three aggregate reads) and one genuinely dangerous omission
    (`artifact_submit_for_review`, a push to a shared remote with no preview).

    This is a register, not an allowlist that must stay empty — three tools are nullary and should be.
    It is held in **both** directions: a new empty schema fails until someone writes down why, and an
    entry whose tool has since grown parameters fails too, so a stale exception cannot sit here
    waving the next one through.
    """
    nullary_by_design = {
        # Reports whether the store exists, is unlocked, and under which ceiling. There is nothing
        # to scope: the answer is about the store's availability, not its contents.
        "assurance_store_status": "the store's own availability — no contents to scope",
        # The whole type catalogue, and the discovery call a first-time agent makes before it knows
        # any type name to filter by. Filtering is `artifact_authoring_guidance(filter=[...])`.
        "artifact_help": "the unfiltered catalogue; filtering is artifact_authoring_guidance",
        "artifact_query_caller_access": "the caller and engagement come from the request",
        "artifact_query_sync_status": "sync status covers the addressed engagement and its baseline together",
        # Its answer *is* the store-wide roster: it enumerates which architecture entities carry an
        # active signal snapshot, so a caller needs no out-of-band lookup. Scoping it to one entity
        # would defeat the read; that question is `assurance_security_metrics(anchor_entity_id=…)`.
        "assurance_security_stats": "its answer is the roster of assessed entities",
        # The shipped frameworks a stressor writer looks from. They name the environment, never a
        # repository's content, so there is no repository or analysis to scope them by.
    }

    served_empty = {
        name
        for _mount, server in ALL_MOUNTS
        for name, tool in _served_tools(server).items()
        if not (tool.input_schema.get("properties") or {})
    }

    assert served_empty == set(nullary_by_design), (
        "the empty-input-schema register and the served surface have diverged. "
        f"unregistered (add a parameter, or a reason here): {sorted(served_empty - set(nullary_by_design))}, "
        f"stale (now takes parameters — drop the entry): {sorted(set(nullary_by_design) - served_empty)}"
    )


@pytest.mark.verifies("REQ@1785945042.cbXjYz")
@pytest.mark.parametrize(("mount", "server"), READ_MOUNTS, ids=[name for name, _ in READ_MOUNTS])
def test_read_server_tools_are_marked_read_only(mount: str, server: Any) -> None:
    """The context an agent is served is authoritative; what it builds on it is not.

    Every tool on a read bridge announces itself read-only and non-destructive, so nothing an
    agent derives can become model content without going through the authoring surfaces. This
    holds for the assurance read mount for the same reason it holds for the architecture one:
    both serve an analyst session that must not be able to write through what it reads.
    """
    tools = _served_tools(server)
    assert tools, f"{mount} served no tools"

    for name, tool in tools.items():
        ann = tool.annotations
        assert ann is not None, name
        assert ann.read_only_hint is True, f"{mount}/{name}"
        assert ann.destructive_hint is False, f"{mount}/{name}"
        assert ann.idempotent_hint is True, f"{mount}/{name}"
        assert ann.open_world_hint is False, f"{mount}/{name}"


def test_write_server_catalog_and_guidance_are_read_only_yaml_tools() -> None:
    tools = {tool.name: tool for tool in mcp_write._tool_manager.list_tools()}  # type: ignore[attr-defined]

    for name in ("artifact_help", "artifact_authoring_guidance", "artifact_get_operation"):
        tool = tools[name]
        ann = tool.annotations
        assert ann is not None, name
        assert ann.read_only_hint is True, name
        assert ann.destructive_hint is False, name
        assert ann.idempotent_hint is True, name
        assert ann.open_world_hint is False, name
        if name != "artifact_get_operation":
            assert tool.fn_metadata.output_schema is None, name


@pytest.mark.parametrize("name", ["artifact_help", "artifact_authoring_guidance"])
def test_architecture_read_mount_offers_the_same_guidance_as_the_write_mount(name: str) -> None:
    read_tool = _served_tools(mcp_read)[name]
    write_tool = _served_tools(mcp_write)[name]
    assert read_tool == write_tool


def test_architecture_write_mount_annotations_match_expected_intent() -> None:
    tools = _served_tools(mcp_write)

    expected = {
        "artifact_create_entity": (False, False, False, False),
        "artifact_edit_entity": (False, True, False, False),
        "artifact_delete_entity": (False, True, False, False),
        # Destructive but recoverable in the sense that matters: the record is kept in a
        # terminal state, so what is destroyed is the change's effect, not the evidence.
        "artifact_discard_change": (False, True, False, False),
        # Not destructive: a rebase records what a change was proven against and writes nothing at
        # all when it refuses. The replay that could destroy something happens in a worktree that
        # goes with the block. Open-world, because rebasing a set already under review publishes its
        # replacement branch to the shared remote.
        "artifact_rebase_change": (False, False, False, True),
        # Open-world, unlike the other two: it pushes the review branch to a shared remote, which is
        # not this machine's to take back.
        "artifact_submit_changes": (False, False, False, True),
        "artifact_add_connection": (False, False, False, False),
        "artifact_edit_connection": (False, True, False, False),
        "artifact_edit_connection_associations": (False, True, False, False),
        "artifact_create_diagram": (False, False, False, False),
        "artifact_edit_diagram": (False, True, False, False),
        # Destructive: return_to_automatic and a patch removing entries discard a stated layout.
        "artifact_arrange_diagram": (False, True, False, False),
        # Replaces the diagram whole, and may delete or edit elements in the same write.
        "artifact_replace_diagram": (False, True, False, False),
        # Destructive: a part, a member or a binding it names is removed.
        "artifact_patch_diagram": (False, True, False, False),
        "artifact_delete_diagram": (False, True, False, False),
        # create_matrix is also its content-upsert operation when artifact_id already exists.
        "artifact_create_matrix": (False, True, False, False),
        "artifact_create_document": (False, False, False, False),
        "artifact_edit_document": (False, True, False, False),
        "artifact_edit_document_table": (False, True, False, False),
        "artifact_delete_document": (False, True, False, False),
        "artifact_create_icon": (False, False, False, False),
        "artifact_edit_icon": (False, False, False, False),
        "artifact_replace_icon": (False, True, False, False),
        "artifact_share_icon": (False, False, False, False),
        "artifact_delete_icon": (False, True, False, False),
        # The batch accepts edit_entity and edit_connection(operation=update|remove) items.
        "artifact_bulk_write": (False, True, False, False),
        "artifact_bulk_delete": (False, True, False, False),
        # One lifecycle tool spans create through archive/delete, so its broadest effect wins.
        "artifact_group": (False, True, False, False),
        "artifact_promote_to_enterprise": (False, True, False, False),
        "artifact_save_changes": (False, False, False, True),
        "artifact_submit_for_review": (False, False, False, True),
        "artifact_withdraw_changes": (False, True, False, True),
        # Open-world: an accept pushes a commit to the enterprise main, and both record the decision on the
        # shared remote. Neither destroys: a rejection closes changes and keeps their records.
        "artifact_accept_changes": (False, False, False, True),
        "artifact_reject_changes": (False, False, False, True),
        # Local and idempotent: a dismissal is this deployment's own state for the engagement.
        "artifact_clear_change_notice": (False, False, True, False),
        # Removes the reference and the enterprise checkout's copy of each artifact it restores.
        "artifact_take_back_promotions": (False, True, False, False),
        # Removes broken references and the relations that name them in the engagement; plans by default.
        "artifact_cleanup_broken_references": (False, True, False, False),
        "artifact_authoring_guidance": (True, False, True, False),
        "artifact_help": (True, False, True, False),
        "artifact_get_operation": (True, False, True, False),
        # Rebuilds a derived index by deleting and recreating rows. Model content is untouched,
        # but MCP defines destructive_hint=false as *only* additive updates.
        "artifact_admin_reindex": (False, True, False, False),
        # One lifecycle tool spans create through edit/delete.
        "artifact_viewpoint": (False, True, False, False),
        "candidate_create": (False, False, False, False),
        # An edit replaces what an earlier one of the same field said, and `drop` takes operations back.
        "candidate_record": (False, True, False, False),
        "candidate_edit": (False, True, False, False),
        # Rewrites the base of each drifted operation, so what the candidate held before is replaced.
        "candidate_rebase": (False, True, False, False),
        # Writes the candidate's operations, removals among them, onto the model.
        "candidate_apply": (False, True, False, False),
        # Creates the target state beside the baseline; the originals and the candidate's operations stay.
        "candidate_apply_as_target_state": (False, False, False, False),
        # Applies the kept operations to the originals and removes the copies, the plateaus and the gap.
        "candidate_move_into_baseline": (False, True, False, False),
        # Removes the copies, the added elements, the plateaus and the gap again.
        "candidate_withdraw_target_state": (False, True, False, False),
        "candidate_delete": (False, True, False, False),
        # Creates a diagram and names it on the candidate, which named none.
        "candidate_save_diagram": (False, False, False, False),
        # Creates the integration as a new candidate; the chosen candidates are left as they are.
        "candidate_integrate": (False, False, False, False),
        # Creates a candidate and a document, and nothing else.
        "analysis_start": (False, False, False, False),
        # Moves existing rows from the design set to the test set: it changes what they held.
        "analysis_hold_out_test_set": (False, True, False, False),
        "scratchpad_create": (False, False, False, False),
        # The aggregate is replaced whole, so a document that omits a note deletes it.
        "scratchpad_replace": (False, True, False, False),
        # `remove` deletes, and removing a note takes its links with it — the same act `replace`
        # performs by omission, so it carries the same warning.
        "scratchpad_edit": (False, True, False, False),
        "scratchpad_delete": (False, True, False, False),
        # Additive: a lift creates, and skips anything already in the model.
        "scratchpad_lift": (False, False, False, False),
    }

    assert set(expected) == set(tools), (
        "the architecture write mount and this table have diverged; "
        f"unlisted: {sorted(set(tools) - set(expected))}, stale: {sorted(set(expected) - set(tools))}"
    )

    for name, (read_only, destructive, idempotent, open_world) in expected.items():
        tool = tools[name]
        ann = tool.annotations
        assert ann is not None, name
        assert ann.read_only_hint is read_only, name
        assert ann.destructive_hint is destructive, name
        assert ann.idempotent_hint is idempotent, name
        assert ann.open_world_hint is open_world, name


def test_assurance_write_mount_annotations_match_expected_intent() -> None:
    """What each assurance write tool does to the store, stated rather than inferred.

    The sibling test above does this for the architecture write mount. Both are enumerations on
    purpose: the loop over every mount catches a *missing* classification, and only a table
    catches a *wrong* one — a delete quietly reclassified as additive is exactly the change a
    host would stop warning about, and exactly the change no loop can see.
    """
    tools = _served_tools(mcp_assurance_write)

    expected = {
        # Additive graph and lifecycle writes.
        "assurance_create_node": (False, False, False, False),
        "assurance_add_edge": (False, False, False, False),
        "assurance_edit_node": (False, True, False, False),
        "assurance_seal_baseline": (False, False, False, False),
        "assurance_register_arch_ref": (False, False, False, False),
        "assurance_create_analysis": (False, False, False, False),
        "assurance_update_analysis": (False, True, False, False),
        "assurance_set_fmea_factor": (False, False, False, False),
        # A new revision of one finding's assessment; the earlier ones are kept.
        "assurance_record_vex_assessment": (False, False, False, False),
        "assurance_create_group": (False, False, False, False),
        "assurance_file_analysis": (False, True, False, False),
        "assurance_add_analysis_member": (False, False, False, False),
        # Activating an ingest supersedes the anchor's previously active snapshot.
        "assurance_ingest_security_signals": (False, True, False, False),
        "assurance_reconcile_aibom": (True, False, True, False),
        # Set-once by construction: re-asserting the same analysis changes nothing, which is the
        # one write on this mount a caller may safely repeat after a dropped response.
        "assurance_assign_provenance": (False, False, True, False),
        # Destructive: each removes something the audit trail cannot give back.
        "assurance_delete_node": (False, True, False, False),
        "assurance_delete_edge": (False, True, False, False),
        "assurance_delete_analysis": (False, True, False, False),
        "assurance_delete_group": (False, True, False, False),
        "assurance_remove_analysis_member": (False, True, False, False),
        "assurance_remove_arch_ref": (False, True, False, False),
        # A move that has happened moves nothing when asked again, and loses no reference either way.
        "assurance_retarget_arch_refs": (False, False, True, False),
        "assurance_delete_security_snapshot": (False, True, False, False),
        # Reads in write clothing, like artifact_help on the architecture write mount.
        # model_this returns a task spec before touching the store: this mount holds no
        # architecture-write port, so its arch_creator is always None and it returns TaskRequired.
        "assurance_model_this": (True, False, True, False),
        "assurance_promotion_preflight": (True, False, True, False),
    }

    assert set(expected) == set(tools), (
        "the assurance write mount and this table have diverged; "
        f"unlisted: {sorted(set(tools) - set(expected))}, stale: {sorted(set(expected) - set(tools))}"
    )

    for name, (read_only, destructive, idempotent, open_world) in expected.items():
        ann = tools[name].annotations
        assert ann is not None, name
        assert ann.read_only_hint is read_only, name
        assert ann.destructive_hint is destructive, name
        assert ann.idempotent_hint is idempotent, name
        assert ann.open_world_hint is open_world, name
