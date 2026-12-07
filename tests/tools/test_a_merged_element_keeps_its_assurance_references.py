"""An element merged into another takes its assurance references with it, told over the real transports.

The story the self-model went through, replayed by a real MCP client against a served backend: two
assurance nodes are bound to an element, the element is merged into another, and the first one is
deleted. Old behaviour: the references could not be moved, the deletion said nothing about them, and
every later `assurance_verify` reported them as dangling — for good, since only deleting the node
removed a reference.

Now the deletion's dry run names the nodes holding references (over MCP and REST alike),
`assurance_retarget_arch_refs` moves them to the surviving element, the deletion then has nothing to
report, and verification finds no reference naming the deleted element.

One backend, on its own port, serving the generated fixture workspace and its scratch assurance store.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

import pytest

from tools.mcp import write_walk
from tools.mcp._answers import decoded, error_text, text_of
from tools.quality.fixture_backend import fixture_backend

_REFERENCES_NOTE = "reference this entity"


async def _call(url: str, mount: str, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async with streamable_http_client(f"{url}/mcp/{mount}") as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            result = await session.call_tool(tool, arguments)
    assert error_text(result) is None, (tool, error_text(result))
    answer = decoded(text_of(result))
    assert isinstance(answer, dict), (tool, answer)
    return answer


def _dangling(verification: dict[str, Any]) -> list[dict[str, Any]]:
    return list(verification["architecture_references"]["dangling_refs"])


def _rest_delete(url: str, artifact_id: str, *, dry_run: bool = True) -> tuple[int, dict[str, Any] | None]:
    request = urllib.request.Request(  # noqa: S310 - the fixture backend's own loopback address
        f"{url}/api/entities/{urllib.parse.quote(artifact_id, safe='')}?dry_run={str(dry_run).lower()}",
        method="DELETE",
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        body = response.read()
        return response.status, (dict(json.loads(body)) if body else None)


def _rest_dry_run_delete(url: str, artifact_id: str) -> dict[str, Any]:
    status, answer = _rest_delete(url, artifact_id)
    assert status == 200 and answer is not None
    return answer


def _rest_verification(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"{url}/api/assurance/verify?limit=1", timeout=30) as response:  # noqa: S310
        assert response.status == 200
        return dict(json.loads(response.read()))


async def _committed_delete(url: str, artifact_id: str, transport: str) -> dict[str, Any]:
    """The committed deletion's answer over `transport`; over REST, the status travels with it."""
    if transport == "mcp":
        arguments = {"artifact_id": artifact_id, "dry_run": False}
        return await _call(url, write_walk.MOUNT, "artifact_delete_entity", arguments)
    status, answer = _rest_delete(url, artifact_id, dry_run=False)
    return {**(answer or {}), "status": status}


async def _component(url: str, name: str) -> str:
    made = await _call(url, write_walk.MOUNT, "artifact_create_entity", {
        "artifact_type": "application-component", "name": name, "group": "platform-core",
        "summary": "Authored for the merge story.", "dry_run": False,
    })
    return str(made["artifact_id"])


async def _bound_node(url: str, analysis: str, node_type: str, name: str, element: str) -> str:
    made = await _call(url, write_walk.ASSURANCE_MOUNT, "assurance_create_node", {
        "analysis_id": analysis, "node_type": node_type, "name": name,
    })
    node = str(made["node_id"])
    await _call(url, write_walk.ASSURANCE_MOUNT, "assurance_register_arch_ref", {
        "assurance_node_id": node, "arch_artifact_id": element, "ref_type": "binds-to",
    })
    return node


async def _story(
    url: str, workspace: Any, *, retarget: bool, committed_over: str = "mcp", label: str = "",
) -> dict[str, Any]:
    """Bind two nodes to an element, merge it into another, delete it; what each step answered."""
    replaced = await _component(url, f"Merge Story Replaced Bridge{label}")
    survivor = await _component(url, f"Merge Story Surviving Bridge{label}")
    analysis = workspace.assurance.analysis
    controller = await _bound_node(url, analysis, "control-structure-node", "Merge story controller", replaced)
    hazard = await _bound_node(url, analysis, "hazard", "Merge story hazard", replaced)
    # The controller was bound to the survivor as well before the merge: the already-held case.
    await _call(url, write_walk.ASSURANCE_MOUNT, "assurance_register_arch_ref", {
        "assurance_node_id": controller, "arch_artifact_id": survivor, "ref_type": "binds-to",
    })
    before = _dangling(await _call(url, "assurance-read", "assurance_verify", {}))

    told = {
        "mcp": await _call(url, write_walk.MOUNT, "artifact_delete_entity", {"artifact_id": replaced}),
        "rest": _rest_dry_run_delete(url, replaced),
    }
    preview = moved = None
    if retarget:
        move = {"from_arch_artifact_id": replaced, "to_arch_artifact_id": survivor}
        preview = await _call(url, write_walk.ASSURANCE_MOUNT, "assurance_retarget_arch_refs", move)
        moved = await _call(
            url, write_walk.ASSURANCE_MOUNT, "assurance_retarget_arch_refs", {**move, "dry_run": False},
        )
    deleted = await _committed_delete(url, replaced, committed_over)
    after = _dangling(await _call(url, "assurance-read", "assurance_verify", {}))
    return {
        "replaced": replaced, "survivor": survivor, "controller": controller, "hazard": hazard,
        "before": before, "told": told, "preview": preview, "moved": moved, "deleted": deleted, "after": after,
        "after_over_rest": _dangling(_rest_verification(url)),
    }


def _stated(ref: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in ref.items() if value is not None}


def _notes(answer: dict[str, Any]) -> list[str]:
    return [str(warning) for warning in answer.get("warnings") or [] if _REFERENCES_NOTE in str(warning)]


def _naming(refs: list[dict[str, Any]], story: dict[str, Any]) -> list[dict[str, Any]]:
    stem = ".".join(str(story["replaced"]).split(".")[:2])
    return [ref for ref in refs if str(ref["arch_artifact_id"]).startswith(stem)]


@pytest.mark.slow_walk
def test_references_are_retargeted_before_the_merged_element_is_deleted() -> None:
    import anyio

    async def told() -> dict[str, Any]:
        return await _story(backend.base_url, backend.workspace, retarget=True)

    with fixture_backend() as backend:
        story = anyio.run(told)

    # The dry run of the deletion names both nodes, on either transport, and deletes nothing.
    for transport in ("mcp", "rest"):
        (note,) = _notes(story["told"][transport])
        assert note.startswith("2 assurance nodes reference this entity"), (transport, note)
        assert story["controller"] in note and story["hazard"] in note
        assert story["told"][transport]["wrote"] is False

    # The preview lists what would move; the move reports the same, one of them already held.
    outcomes = {(m["assurance_node_id"], m["outcome"]) for m in story["moved"]["moved"]}
    assert outcomes == {(story["controller"], "already-held"), (story["hazard"], "moved")}
    assert story["preview"]["moved"] == story["moved"]["moved"]
    assert (story["preview"]["dry_run"], story["moved"]["dry_run"]) == (True, False)

    # With the references moved the deletion has nothing to report, and nothing dangles on its account.
    assert story["deleted"]["wrote"] is True
    assert _notes(story["deleted"]) == []
    assert _naming(story["after"], story) == []
    assert len(story["after"]) == len(story["before"])


@pytest.mark.slow_walk
def test_a_deletion_without_retargeting_is_not_refused_and_says_what_it_leaves() -> None:
    """A retired element is deleted legitimately: the answer reports the references and removes none.

    Told on either transport: a committed REST deletion that leaves references dangling answers 200 with
    the same result and warning MCP answers, where one with nothing to say answers 204. And the REST
    verification lists the dangling references MCP's does.
    """
    import anyio

    async def told() -> tuple[list[dict[str, Any]], tuple[int, dict[str, Any] | None]]:
        stories = [
            await _story(backend.base_url, backend.workspace, retarget=False, committed_over=transport, label=label)
            for transport, label in (("mcp", ""), ("rest", " Over REST"))
        ]
        unreferenced = await _component(backend.base_url, "Merge Story Unreferenced Element")
        return stories, _rest_delete(backend.base_url, unreferenced, dry_run=False)

    with fixture_backend() as backend:
        stories, silent = anyio.run(told)

    for story in stories:
        assert story["deleted"]["wrote"] is True
        (note,) = _notes(story["deleted"])
        assert story["controller"] in note and story["hazard"] in note
        assert {ref["assurance_node_id"] for ref in _naming(story["after"], story)} == {
            story["controller"], story["hazard"],
        }
        # A tool result leaves out nested nulls (an unresolved reference's `resolved_at`); REST states them.
        assert [_stated(ref) for ref in story["after_over_rest"]] == story["after"]
    assert stories[1]["deleted"]["status"] == 200
    assert silent == (204, None), "a committed deletion with nothing to say still answers no content"

