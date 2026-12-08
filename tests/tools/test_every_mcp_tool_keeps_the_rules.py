"""Three rules every registered MCP tool keeps, held over the registration rather than tool by tool.

Each rule enumerates the tools from the four servers' own registration, so a tool added tomorrow is
held to it without anyone writing its test — and where a rule needs to know something about a tool (the
largest item it reads, the edit that probes it), the tool must be named here or the enumeration fails.

* **A single-item read answers within its budget for the largest item** of a copy of the self-model,
  with the awkward shapes built onto it, largest by what the answer grows with. Over budget is refused
  (`response_too_large`), which is not an answer.
* **A refusal names only arguments the tool has.** Every tool is called with schema-valid stand-ins —
  its required arguments, then each optional one in turn — and every refusal is read for argument names
  of any registered tool that this tool does not take. "Pass entity_ids" from a tool without one sends
  the caller to an argument that does not exist.
* **An edit that omits an argument leaves that part as stored.** Each edit tool, for each optional
  argument, is called with one other argument only, and the stored record is read back whole: nothing
  but the probe's own part and the modification stamp may have moved.

Nothing counts live content: subjects are chosen by size, and what is compared is a record with itself.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from mcp.types import TextContent

from src.domain.artifact_id import stable_id
from src.domain.repository.frontmatter import parse_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.mcp.artifact_mcp import context
from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write
from src.infrastructure.mcp.read_tool_responses import is_read_tool, read_tool_response
from tests.support.mcp_client_session import call_as_a_client
from tests.support.self_model_fixtures import AwkwardModel

SERVERS = (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)


def _registered() -> dict[str, tuple[Any, Any]]:
    """Every registered tool by name, with the first server that serves it."""
    found: dict[str, tuple[Any, Any]] = {}
    for server in SERVERS:
        for tool in server._tool_manager.list_tools():  # noqa: SLF001
            found.setdefault(tool.name, (server, tool))
    return found


REGISTERED = _registered()


def _properties(tool: Any) -> dict[str, Any]:
    return dict(tool.parameters.get("properties") or {})


def _required(tool: Any) -> list[str]:
    return list(tool.parameters.get("required") or [])


@dataclass
class Served:
    """The copy every tool call of a test is about, and what the test may read of it directly."""

    repo: Path
    shapes: Any

    def store(self) -> Any:
        return context.repo_cached(context.roots_key([self.repo]))


@pytest.fixture
def served(awkward_model: AwkwardModel, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Served:
    """The awkward model as the engagement every tool serves, beside an empty enterprise repository."""
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    for directory in ("model", "diagram-catalog/diagrams"):
        (enterprise / directory).mkdir(parents=True)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(awkward_model.repo))
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    return Served(awkward_model.repo, awkward_model.shapes)


def _call(tool: str, **arguments: object) -> dict[str, Any]:
    """The structured answer of one call as a client is sent it, or `{"error": …}` for a refusal: the
    in-band refusal parsed, or its text as told where it is a sentence rather than a document."""
    server, _registered_tool = REGISTERED[tool]
    result = call_as_a_client(server, tool, **arguments)
    if not result.is_error:
        return dict(result.structured_content or {})
    text = "".join(block.text for block in result.content if isinstance(block, TextContent))
    try:
        refused = parse_yaml(text)
    except Exception:  # noqa: BLE001 — a refusal told as a sentence is not a YAML document
        refused = None
    if isinstance(refused, dict) and "error" in refused:
        return dict(refused)
    return {"error": text}


def _refusal_text(answer: Mapping[str, Any]) -> tuple[str, str]:
    """What a refusal tells its caller in words, and the argument it says it is about (its `path`)."""
    error = answer["error"]
    if isinstance(error, Mapping):
        return str(error.get("message") or ""), str(error.get("path") or "")
    return str(error), ""


# ── 1. A single-item read answers within its budget for the largest item ─────────────────────────────

ITEM_READS = sorted(
    name for name in REGISTERED if is_read_tool(name) and read_tool_response(name).response_class == "item"
)


def _largest(paths: list[tuple[Path, str]]) -> str:
    """The id whose file is largest: what a read of one artifact grows with."""
    return max(paths, key=lambda pair: (pair[0].stat().st_size, pair[1]))[1]


def _most_connected(served: Served) -> Any:
    store = served.store()
    return max(store.list_entities(), key=lambda e: (len(store.find_connections_for(e.artifact_id)), e.artifact_id))


def _read_artifact(served: Served) -> dict[str, object]:
    store = served.store()
    files = [(e.path, e.artifact_id) for e in store.list_entities()]
    files += [(d.path, d.artifact_id) for d in store.list_diagrams()]
    files += [(d.path, d.artifact_id) for d in store.list_documents()]
    return {"artifact_id": _largest(files)}


def _document_tables(served: Served) -> dict[str, object]:
    return {"artifact_id": _largest([(d.path, d.artifact_id) for d in served.store().list_documents()])}


def _neighbors(served: Served) -> dict[str, object]:
    return {"entity_id": _most_connected(served).artifact_id}


def _scaffold(served: Served) -> dict[str, object]:
    widest = max(served.store().list_diagrams(),
                 key=lambda d: (len(d.extra.get("entity-ids-used") or []), d.artifact_id))
    return {"entity_ids": [str(item) for item in widest.extra.get("entity-ids-used") or []]}


def _witness_chain(served: Served) -> dict[str, object]:
    hub = _most_connected(served)
    connection = served.store().find_connections_for(hub.artifact_id)[0]
    return {"source": connection.source, "target": connection.target, "via_connection_ids": [connection.artifact_id]}


def _layout(served: Served) -> dict[str, object]:
    return {"artifact_id": _largest([(d.path, d.artifact_id) for d in served.store().list_diagrams()])}


def _scratchpad(served: Served) -> dict[str, object]:
    pads = [(path, path.name.removesuffix(".scratchpad.yaml"))
            for path in (served.repo / "scratchpads").rglob("*.scratchpad.yaml")]
    return {"artifact_id": _largest(pads)} if pads else {}


def _operation(served: Served) -> dict[str, object]:
    """The operation record of the largest batch there is to plan: a dry run deleting every diagram."""
    planned = _call("artifact_bulk_delete", items=[
        {"op": "delete_diagram", "artifact_id": d.artifact_id} for d in served.store().list_diagrams()
    ])
    return {"operation_id": planned["operation_id"]}


def _no_candidate(_served: Served) -> str:
    return "the self-model holds no candidate architecture or analysis to read"


def _assurance_nodes(assurance: Any) -> list[dict[str, object]]:
    return list(assurance.list_nodes())


def _largest_node(assurance: Any, node_type: str | None = None) -> str:
    nodes = [n for n in _assurance_nodes(assurance) if node_type is None or n.get("node_type") == node_type]
    return str(max(nodes, key=lambda n: (len(json.dumps(n, default=str)), str(n["node_id"])))["node_id"])


def _largest_unbound(assurance: Any) -> str:
    """The largest node still waiting to be modelled: the only kind `assurance_model_this` takes."""
    nodes = [n for n in _assurance_nodes(assurance) if n.get("binding_status") == "unbound-pending"]
    if not nodes:
        node = assurance.create_node("hazard", "Awkward: waiting to be modelled", binding_status="unbound-pending",
                                     analysis_id=str(assurance.list_analyses()[0]["analysis_id"]))
        return str(node)
    return str(max(nodes, key=lambda n: (len(json.dumps(n, default=str)), str(n["node_id"])))["node_id"])


#: How each single-item read finds the largest item of the copy: arguments, or why there is none.
LARGEST: Mapping[str, Callable[..., dict[str, object] | str]] = {
    "artifact_query_read_artifact": _read_artifact,
    "artifact_query_document_tables": _document_tables,
    "artifact_query_find_neighbors": _neighbors,
    "artifact_diagram_scaffold": _scaffold,
    "artifact_query_witness_chain": _witness_chain,
    "artifact_query_caller_access": lambda _served: {},
    "artifact_query_diagram_layout": _layout,
    "scratchpad_read": _scratchpad,
    "artifact_get_operation": _operation,
    **dict.fromkeys(
        ("candidate_read", "candidate_standing", "candidate_compare", "candidate_check", "analysis_progress",
         "analysis_incidence", "analysis_test_set", "analysis_residuality"),
        _no_candidate,
    ),
}

#: The same for the assurance reads, over the self-model's seed in a scratch store.
LARGEST_ASSURANCE: Mapping[str, Callable[[Served, Any, Any], dict[str, object] | str]] = {
    "assurance_read_node": lambda _s, store, _a: {"node_id": _largest_node(store)},
    "assurance_fmea_factors": lambda _s, store, _a: {"node_id": _largest_node(store, "failure-mode")},
    "assurance_vulnerability_impact": lambda *_: "the self-model's seed ingests no vulnerability to assess",
    "assurance_security_metrics": lambda served, _store, _a: {"anchor_entity_id": _most_connected(served).artifact_id},
    "assurance_scan_ai_candidates": lambda served, _store, _a: {
        "entities": [{"artifact_id": e.artifact_id, "artifact_type": e.artifact_type, "name": e.name}
                     for e in served.store().list_entities()],
    },
    "assurance_reconcile_aibom": lambda *_: "the self-model declares no AI bill of materials to reconcile",
    "assurance_model_this": lambda _s, store, _a: {
        "assurance_node_id": _largest_unbound(store), "suggested_arch_type": "application-component",
        "suggested_name": "Modelled from the largest node",
    },
    "assurance_promotion_preflight": lambda _s, store, _a: {
        "node_ids": [str(n["node_id"]) for n in _assurance_nodes(store)],
    },
}


#: Single-item reads over their budget for the largest item of the self-model, with no argument that
#: narrows them (`narrow_by: []`). Each is a product decision — paging or a compact form — larger than
#: a defect fix, so it is recorded here and the case fails the day it is resolved. Shrink-only.
OVER_BUDGET: Mapping[str, str] = {
    "artifact_diagram_scaffold": (
        "the scaffold of the widest diagram of the self-model (37 entities) answers ~34 KB over a 32 KB "
        "item budget and takes no argument that narrows it"
    ),
    "artifact_get_operation": (
        "the record of a batch planning one item per diagram of the self-model answers ~38 KB over a "
        "32 KB item budget, and an operation read takes no argument that narrows it"
    ),
}


def test_every_single_item_read_says_how_its_largest_item_is_found() -> None:
    assert set(ITEM_READS) - set(LARGEST) - set(LARGEST_ASSURANCE) == set()


@pytest.mark.parametrize("tool", [
    pytest.param(name, marks=pytest.mark.xfail(strict=True, reason=OVER_BUDGET[name])) if name in OVER_BUDGET
    else name
    for name in ITEM_READS
])
def test_a_single_item_read_answers_within_its_budget_for_the_largest_item(
    tool: str, served: Served, request: pytest.FixtureRequest,
) -> None:
    if tool in LARGEST_ASSURANCE:
        analyses = request.getfixturevalue("shared_analyses")
        from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext  # noqa: PLC0415

        arguments = LARGEST_ASSURANCE[tool](served, AssuranceContext._bundle(None).store, analyses)  # type: ignore[arg-type]  # noqa: SLF001
    else:
        arguments = LARGEST[tool](served)
    if isinstance(arguments, str):
        pytest.skip(arguments)

    answer = _call(tool, **arguments)

    assert "error" not in answer, (tool, str(answer)[:2000])


# ── 2. A refusal names only arguments the tool has ───────────────────────────────────────────────────

#: Tools not called with stand-ins, each with the reason. Shrink-only.
NOT_CALLED: Mapping[str, str] = {
    "artifact_save_changes": "commits and may push the served workspace's git repository",
    "artifact_submit_for_review": "pushes the enterprise working branch",
    "artifact_withdraw_changes": "discards the enterprise working branch",
    "artifact_admin_reindex": "rebuilds the index of every served root; it refuses nothing it is given",
}
#: Arguments a stand-in never varies: where the call goes, and whether it writes.
_CONTROL = frozenset({"repo_root", "enterprise_root", "dry_run", "confirm", "push"})
_STAND_IN_ID = "XYZ@1700000000.nOnE00"
#: Every argument name a registered tool takes: the vocabulary a refusal can send a caller to.
VOCABULARY = frozenset(name for _server, tool in REGISTERED.values() for name in _properties(tool))
_SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
#: A single word counts only stated as an assignment: quoted, it is as often a value or a nested key.
_STATED = re.compile(r"\b([a-z][a-z0-9_]*)=")


def _schema_type(schema: Mapping[str, Any]) -> str:
    if "type" in schema and isinstance(schema["type"], str):
        return str(schema["type"])
    for option in schema.get("anyOf") or schema.get("oneOf") or []:
        if isinstance(option, Mapping) and option.get("type") not in (None, "null"):
            return _schema_type(option)
    return "object" if "$ref" in schema else "string"


def _stand_in(schema: Mapping[str, Any]) -> object:
    enum = schema.get("enum") or next(
        (o.get("enum") for o in schema.get("anyOf") or [] if isinstance(o, Mapping) and o.get("enum")), None)
    if enum:
        return enum[0]
    kind = _schema_type(schema)
    if kind == "array":
        items = _array_items(schema)
        return [_stand_in(items)] if items else []
    return {"string": _STAND_IN_ID, "integer": 1, "number": 1, "boolean": True, "object": {}}.get(kind, _STAND_IN_ID)


def _array_items(schema: Mapping[str, Any]) -> Mapping[str, Any] | None:
    if isinstance(schema.get("items"), Mapping):
        return schema["items"]
    for option in schema.get("anyOf") or []:
        if isinstance(option, Mapping) and isinstance(option.get("items"), Mapping):
            return option["items"]
    return None


def _stand_ins(tool: Any) -> Iterator[dict[str, object]]:
    """The required arguments, then each optional one beside them: every call a refusal may answer."""
    properties = _properties(tool)
    base = {name: _stand_in(properties[name]) for name in _required(tool)}
    if "dry_run" in properties:
        base["dry_run"] = True
    yield base
    for name, schema in properties.items():
        if name not in base and name not in _CONTROL:
            yield {**base, name: _stand_in(schema)}


def _named_arguments(text: str) -> set[str]:
    stated = {group for match in _STATED.finditer(text) for group in match.groups() if group}
    return (set(_SNAKE.findall(text)) | stated) & VOCABULARY


def _foreign_arguments(name: str, tool: Any, answer: Mapping[str, Any]) -> set[str]:
    """Argument names the refusal sends its caller to that *tool* does not take — unless the refusal names
    the tool that does."""
    message, path = _refusal_text(answer)
    allowed = set(_properties(tool)) | set(json.dumps(tool.parameters.get("$defs") or {}).split('"'))
    for other, (_server, other_tool) in REGISTERED.items():
        if other != name and other in message:
            allowed |= set(_properties(other_tool))
    named = _named_arguments(message) | ({path} & VOCABULARY)
    return named - allowed


#: Tools whose refusals name an argument they lack today, each with the reason and where it is fixed.
#: Strict: the case fails the day the refusal is corrected, so the entry is removed with the fix.
NAMES_A_FOREIGN_ARGUMENT: Mapping[str, str] = {}

CALLED = sorted(set(REGISTERED) - set(NOT_CALLED))


@pytest.mark.parametrize("tool", [
    pytest.param(name, marks=pytest.mark.xfail(strict=True, reason=NAMES_A_FOREIGN_ARGUMENT[name]))
    if name in NAMES_A_FOREIGN_ARGUMENT else name
    for name in CALLED
])
def test_a_refusal_names_only_arguments_the_tool_has(
    tool: str, served: Served, request: pytest.FixtureRequest,
) -> None:
    if tool.startswith("assurance_"):
        request.getfixturevalue("shared_analyses")
    _server, registered = REGISTERED[tool]
    foreign: dict[str, object] = {}
    for arguments in _stand_ins(registered):
        answer = _call(tool, **arguments)
        if "error" in answer and (names := _foreign_arguments(tool, registered, answer)):
            foreign[json.dumps(sorted(arguments))] = (sorted(names), _refusal_text(answer))

    assert foreign == {}, foreign


def test_every_tool_not_called_is_still_registered() -> None:
    assert set(NOT_CALLED) - set(REGISTERED) == set()


@pytest.mark.parametrize(("tool", "arguments", "expected"), [
    ("artifact_create_diagram", {"diagram_type": "not-a-diagram-type", "name": "Probe"}, "diagram_type"),
    ("artifact_viewpoint", {"action": "create", "definition": {}}, "slug"),
])
def test_an_invalid_catalogue_argument_is_refused(
    served: Served, tool: str, arguments: dict[str, object], expected: str,
) -> None:
    if tool == "artifact_create_diagram":
        arguments = {**arguments, "entity_ids": [_most_connected(served).artifact_id]}
    answer = _call(tool, **arguments)
    assert "error" in answer, answer
    message, path = _refusal_text(answer)
    assert path == expected or re.search(rf"\b{expected}\b", message), answer
    assert not message.startswith("Error executing tool"), answer


# ── 3. An edit that omits an argument leaves that part as stored ─────────────────────────────────────

_EDIT = re.compile(r"_(edit|update)(_|$)")
#: Arguments that identify what is edited or how the call is made, not a part of it.
_NOT_A_PART = _CONTROL | {"artifact_id", "node_id", "analysis_id", "version", "source_entity", "target_entity",
                          "connection_type", "operation", "mode", "derivation_id", "diff", "base_revision",
                          "binding_id"}


def _file_record(path: Path) -> dict[str, object]:
    """A stored file as its parts: the frontmatter without its modification stamp, and the body."""
    text = path.read_text(encoding="utf-8")
    frontmatter = {k: v for k, v in parse_frontmatter(text).items() if k != "last-updated"}
    return {"frontmatter": frontmatter, "body": text.split("\n---\n", 1)[-1]}


def _without(record: dict[str, object], key: str) -> dict[str, object]:
    frontmatter = dict(record["frontmatter"])  # type: ignore[call-overload]
    frontmatter.pop(key, None)
    return {**record, "frontmatter": frontmatter}


@dataclass(frozen=True)
class EditProbe:
    """How one edit tool is probed: its subject, the one argument it is called with (and another, for
    when that argument is the one omitted), and the stored record with the probe's part taken out."""

    subject: Callable[[Served], dict[str, object]]
    #: Each value, or a function of the subject answering it.
    probes: tuple[tuple[str, object], tuple[str, object]]
    read: Callable[[Served, dict[str, object], str], object]


def _entity_subject(served: Served) -> dict[str, object]:
    """The largest entity with a file of its own: a record a diagram holds is edited on the diagram."""
    store = served.store()
    own = [e for e in store.list_entities() if e.path.name.startswith(e.artifact_id)]
    return {"artifact_id": max(own, key=lambda e: (e.path.stat().st_size, e.artifact_id)).artifact_id}


def _diagram_subject(served: Served) -> dict[str, object]:
    return {"artifact_id": served.shapes.derived}


def _document_subject(served: Served) -> dict[str, object]:
    store = served.store()
    largest = max(store.list_documents(), key=lambda d: (d.path.stat().st_size, d.artifact_id))
    return {"artifact_id": largest.artifact_id}


def _stored_file(served: Served, subject: dict[str, object], probe: str) -> object:
    store, artifact_id = served.store(), str(subject["artifact_id"])
    found = store.get_entity(artifact_id) or store.get_diagram(artifact_id) or store.get_document(artifact_id)
    assert found is not None, artifact_id
    path = found.path
    return _without(_file_record(path), probe.replace("_", "-"))


def _connection_subject(served: Served) -> dict[str, object]:
    store = served.store()
    richest = max(store.list_connections(), key=lambda c: (
        len(c.specializations) + bool(c.src_multiplicity) + bool(c.tgt_multiplicity) + len(c.extra)
        + len(c.associated_entities), c.artifact_id,
    ))
    return {"source_entity": richest.source, "target_entity": richest.target, "connection_type": richest.conn_type}


def _stored_connection(served: Served, subject: dict[str, object], probe: str) -> object:
    store = served.store()
    found = next(c for c in store.find_connections_for(str(subject["source_entity"]), direction="outbound")
                 if c.conn_type == subject["connection_type"]
                 and stable_id(c.target) == stable_id(str(subject["target_entity"])))
    parts = {"src_multiplicity": found.src_multiplicity, "tgt_multiplicity": found.tgt_multiplicity,
             "specializations": found.specializations, "metadata": dict(found.extra),
             "add_entities": sorted(found.associated_entities), "description": found.content_text}
    parts.pop(probe, None)
    if probe in ("src_multiplicity", "tgt_multiplicity", "description"):
        parts.pop("metadata", None)  # the stored extra carries the section the probe rewrote
    return parts


_PROBE_NOTE = "probe-note"


def _scratchpad_subject(served: Served) -> dict[str, object]:
    found = _scratchpad(served)
    read = _call("scratchpad_read", artifact_id=found["artifact_id"])
    return {"artifact_id": found["artifact_id"], "version": read["scratchpad"]["version"]}


def _first_note(subject: dict[str, object]) -> str:
    notes = _call("scratchpad_read", artifact_id=subject["artifact_id"])["scratchpad"]["notes"]
    return str(notes[0]["id"])


def _stored_scratchpad(served: Served, subject: dict[str, object], probe: str) -> object:
    """The scratchpad without its version, the note a probe adds, and — where the probe places — its layout."""
    pad = dict(_call("scratchpad_read", artifact_id=subject["artifact_id"])["scratchpad"])
    pad.pop("version", None)
    pad["notes"] = [note for note in pad.get("notes") or [] if note.get("id") != _PROBE_NOTE]
    if probe == "layout":
        pad.pop("layout", None)
        pad["notes"] = [{k: v for k, v in note.items() if k not in ("area", "verdict")} for note in pad["notes"]]
    elif isinstance(pad.get("layout"), dict):
        pad["layout"] = {kind: {key: place for key, place in (placed or {}).items() if key != _PROBE_NOTE}
                         for kind, placed in pad["layout"].items()}
    return pad


EDITS: Mapping[str, EditProbe] = {
    "artifact_edit_entity": EditProbe(
        _entity_subject, (("version", "9.9.9"), ("keywords", ["probe"])), _stored_file),
    "artifact_edit_diagram": EditProbe(
        _diagram_subject, (("version", "9.9.9"), ("keywords", ["probe"])), _stored_file),
    "artifact_edit_document": EditProbe(
        _document_subject, (("version", "9.9.9"), ("keywords", ["probe"])), _stored_file),
    "artifact_edit_connection": EditProbe(
        _connection_subject, (("description", "Probed."), ("src_multiplicity", "1")), _stored_connection),
    "scratchpad_edit": EditProbe(
        _scratchpad_subject,
        (("upsert", {"notes": [{"id": _PROBE_NOTE, "title": "Probe"}]}),
         ("layout", lambda subject: {"notes": {_first_note(subject): [12.0, 34.0]}})),
        _stored_scratchpad),
}
#: Edit tools with optional parts that are not probed here, each with the reason.
EDITS_NOT_PROBED: Mapping[str, str] = {
    "artifact_edit_icon": "the self-model holds no library icon to edit",
    "artifact_edit_connection_associations": "its two arguments are deltas; omitting one is an empty delta",
    "assurance_edit_node": "probed in its own module over the scratch store (test_assurance_*); not here",
    "assurance_update_analysis": "probed in its own module over the scratch store; not here",
}

EDIT_TOOLS = sorted(
    name for name, (_server, tool) in REGISTERED.items()
    if _EDIT.search(name) and set(_properties(tool)) - _NOT_A_PART - set(_required(tool))
)
OMISSIONS = [
    (name, argument) for name in EDIT_TOOLS if name in EDITS
    for argument in sorted(set(_properties(REGISTERED[name][1])) - _NOT_A_PART - set(_required(REGISTERED[name][1])))
]


def test_every_edit_tool_is_probed_or_says_why_not() -> None:
    assert set(EDIT_TOOLS) - set(EDITS) - set(EDITS_NOT_PROBED) == set()


@pytest.mark.parametrize(("tool", "omitted"), OMISSIONS)
def test_an_edit_that_omits_an_argument_leaves_that_part_as_stored(tool: str, omitted: str, served: Served) -> None:
    probe = EDITS[tool]
    argument, value = probe.probes[1] if probe.probes[0][0] == omitted else probe.probes[0]
    subject = probe.subject(served)
    before = probe.read(served, subject, argument)

    if callable(value):
        value = value(subject)
    answer = _call(tool, **subject, **{argument: value}, **({"dry_run": False} if tool != "scratchpad_edit" else {}))

    assert "error" not in answer and answer.get("wrote", answer.get("ok")) is not False, answer
    assert probe.read(served, subject, argument) == before
