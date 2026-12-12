"""Request the REST write surface against the fixture backend, so the dark half stops being dark.

`NEVER_REQUESTED_OPERATIONS` records the operations no running server has ever answered 2xx for, and
most of them were writes. They were dark for one reason: exercising them means authoring and destroying
content, and the only backend available was serving the live self-model. The fixture removed that
reason; this walk spends it, for the writes. The *reads* that were dark for the same reason deliberately
stay out of here — see `Step`, and `tools/quality/rest_read_walk.py`.

The seventeen `/api/assurance/*` writes at the end had a second precondition on top of the first: a
confidential store a walk may write into. `fixture_workspace` builds one now, so `UNWALKED` is empty and
the whole served write surface is requested.

**Ordered, stateful and destructive on purpose.** A write surface is not a set of independent calls —
nothing can PATCH what it has not POSTed, and a DELETE has to be handed something it is allowed to
destroy. So the steps run in sequence against one backend, threading ids through a `Context`, and the
workspace is discarded afterwards.

**A step asserts its status, not its shape.** This is a reachability walk: what it establishes is that
an operation is served, reaches its handler, and answers as the manifest says. Response shape is
already asserted by `tests/architecture/test_response_contract_fitness.py` and the decoder conformance
suite, and duplicating it here would be a second place to update.

**What it must never do is pass quietly.** A 2xx that refused the write is the trap this release kept
finding — the refusal rides inside the success, as `wrote: false` with the reason in
`verification.issues`. So a mutating step fails on that, and the walk reports what the *server's own
log* says was requested rather than what the walk intended.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.application.exchange.document import ExchangeModel  # noqa: E402
from src.infrastructure.exchange.archimate_model_exchange import ArchimateModelExchangeWriter  # noqa: E402
from tools.quality import local_paths_in_answers  # noqa: E402
from tools.quality.fixture_backend import FixtureBackend, fixture_backend  # noqa: E402
from tools.quality.fixture_workspace import REGISTER_TABLE  # noqa: E402

_ADR_BODY = (
    "## Context\n\nCreated by the REST write walk.\n\n"
    "## Decision\n\nExercise the operation.\n\n"
    "## Consequences\n\nNone: a later step deletes this document.\n"
)


@dataclass
class Context:
    """Ids the walk creates, so later steps can address what earlier ones made."""

    backend: FixtureBackend
    created: dict[str, str] = field(default_factory=dict)

    @property
    def fixture_entity(self) -> str:
        return self.backend.workspace.connected_entities[0]

    @property
    def fixture_other_entity(self) -> str:
        return self.backend.workspace.connected_entities[1]

    @property
    def fixture_diagram(self) -> str:
        return self.backend.workspace.application_diagram

    @property
    def annotated(self) -> tuple[str, str, str]:
        """The datatype diagram, its classifier, and the attribute on it."""
        return self.backend.workspace.annotated_classifier

    @property
    def assurance(self) -> Any:
        """The fixture's confidential-store content, by role — see `fixture_workspace._AssuranceRoles`."""
        return self.backend.workspace.assurance

    @property
    def group_slug(self) -> str:
        """The walk's own group, under whatever slug it currently has.

        Read rather than fixed, because `groups_rename_group` changes the resource's address: a rename
        that left the later steps addressing the old slug would report the *rename* as working and then
        fail four steps later, on the archive.
        """
        return self.created.get("group_slug", "walk-project")

    def edge_key_of(self, diagram_id: str) -> str:
        """The PlantUML identity of an edge in this diagram, **as the product publishes it**.

        `GET /api/diagrams/{id}/context` computes `edge_key` from the rendered aliases and serves it;
        the GUI's label editor uses exactly this. So the walk asks rather than deriving it, because
        deriving it means copying the alias rule out of `_context.py` — and a copy of a rendering rule
        in a test harness is a copy that goes wrong silently, on the day the renderer changes and this
        keeps addressing an edge that is no longer drawn.

        A read inside a path builder is unusual, which is why it is a named method: the walk's steps
        are writes, and this is the one argument no write can be handed without asking first.
        """
        status, payload = _get(self.backend, f"/api/diagrams/{_q(diagram_id)}/context")
        if status != 200 or not isinstance(payload, dict):
            raise LookupError(f"diagram context for {diagram_id} answered {status}: {payload!r}")
        for connection in payload.get("connections") or []:
            key = connection.get("edge_key") if isinstance(connection, dict) else None
            if isinstance(key, str) and key:
                return key
        raise LookupError(f"diagram {diagram_id} publishes no edge to label")


@dataclass(frozen=True)
class Step:
    """One operation, the request that reaches it, and what its answer must be.

    Writes only. Five reads were dark for the fixture's reason too — a rendered image, a diagram's
    source, a datatype's classifiers — and adding them here was the obvious move and the wrong one:
    `test_the_write_walk_covers_only_write_shaped_operations` refuses it, because a register whose read
    half is partly measured by a write harness can no longer answer "how much of the read surface do the
    read suites exercise". Those five belong to the GUI conformance harness pointed at a fixture origin.
    """

    operation_id: str
    method: str
    #: Built from the context, because most write paths address something an earlier step made.
    path: Callable[[Context], str]
    body: Callable[[Context], Mapping[str, Any] | bytes] | None = None
    expect: tuple[int, ...] = (200, 201)
    #: Read from the response and remembered under this key.
    captures: str | None = None
    #: Which response field holds the id to capture.
    #:
    #: `artifact_id` for the repository surface, where every create receipt names the thing it made
    #: that way. The assurance envelopes name their own — `group_id`, `snapshot_id` — so a fixed field
    #: would have made a captured id silently `None` and failed the *next* step instead of this one.
    captures_field: str = "artifact_id"
    #: Context values this step establishes because it *asked* for them — a rename knows the new slug
    #: because it supplied it, so reading it back out of the response would be ceremony around a fact
    #: the walk already holds. Recorded only once the step answered as declared.
    records: Mapping[str, str] = field(default_factory=dict)
    #: A mutation must report that it wrote. Off where a 2xx is legitimately not a write.
    must_have_written: bool = True


#: Operations this walk does not request, each with its reason. Shrink-only, like every other register
#: here. These are **preconditions this fixture does not build**, not oversights.
#:
#: **Empty as of 2026-08-03.** It held one entry, `assurance/*`, and its three recorded hazards are worth
#: keeping the outcome of because two of the three turned out to be answerable rather than blocking.
#: Nothing calls `_credential_accounts.clear`, so the unscoped-account hazard never arises; the
#: capability sentinel had already been fixed to read the manifest, which honours
#: `ARCH_ASSURANCE_DB_PATH`; and the credential path is redirected to a throwaway Fernet vault inside
#: the workspace, so `init_store` never reaches the OS keychain that the four incidents are about. What
#: the slice actually needed was a *child process*, because `tests/conftest.py` forbids selecting a real
#: credential backend session-wide and `init_store` therefore raises in the walk's own process.
UNWALKED: Mapping[str, str] = {}


#: Operations the walk reaches and finds **broken**, pinned to the behaviour they currently have.
#:
#: Not `UNWALKED`: those are preconditions this fixture does not build. These are requested, reached,
#: and answered wrongly. Pinning the wrong answer is deliberate — a walk that merely failed would be
#: switched off, and one that skipped the route would report a surface that works — so the step declares
#: the defect as its expectation and *fixing* it turns this walk red, which is the signal to remove the
#: entry. Shrink-only, and it has been shrunk once already: `groups_delete_group` was pinned at 500 for
#: exactly as long as it took to read the traceback.
KNOWN_DEFECTS: Mapping[str, str] = {}


#: The BOM the ingest step supplies. Its own, distinct from the fixture's and from the MCP walk's, so a
#: snapshot this walk creates cannot be confused with one it did not — the ingest is idempotent on
#: `request_id` plus payload digest, and two walks supplying the same bytes would replay rather than
#: write.
_WALK_BOM: Mapping[str, Any] = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "serialNumber": "urn:uuid:rest-walk-0000-0000-0000-000000000003",
    "version": 1,
    "metadata": {"component": {"bom-ref": "root", "name": "rest-walk-app", "version": "1.0"}},
    "components": [
        {"bom-ref": "one", "name": "pyyaml", "version": "6.0.1", "purl": "pkg:pypi/pyyaml@6.0.1"},
    ],
    "dependencies": [{"ref": "root", "dependsOn": ["one"]}],
}


def _q(identifier: str) -> str:
    return urllib.parse.quote(identifier, safe="")


def _get(backend: FixtureBackend, path: str) -> tuple[int, Any]:
    """A plain read, for the one argument a write cannot be handed without asking the product first."""
    request = urllib.request.Request(f"{backend.base_url}{path}", method="GET")  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
            return response.status, _decoded_or_none(response.read())
    except urllib.error.HTTPError as error:
        with error:
            error.read()
        return error.code, None


STEPS: tuple[Step, ...] = (
    Step("entities_import_model", "POST", lambda _: "/api/exchange-imports",
         lambda _: ArchimateModelExchangeWriter().write(ExchangeModel(identifier="walk-model"))),
    Step(
        "entities_create_entity", "POST", lambda _c: "/api/entities",
        lambda _c: {
            "artifact_type": "application-component",
            "name": "Walk Created Component",
            # Filed in a collection, and moved out of it by the edit below. The field reached the
            # write path and every MCP tool long before any REST body carried it, so the two
            # transports disagreed about whether a person could choose where their work lives.
            "group": "platform-core",
            "dry_run": False,
        },
        captures="entity",
    ),
    Step(
        "entities_update_entity", "PATCH",
        lambda c: f"/api/entities/{_q(c.created['entity'])}",
        lambda _c: {
            "summary": "Patched by the write walk.",
            # The re-home. `uncategorized` is a real collection, which is why moving *out* of one
            # names it rather than omitting the field — omitting it means "leave it where it is".
            "group": "uncategorized",
            "dry_run": False,
        },
    ),
    Step(
        "documents_create_document", "POST", lambda _c: "/api/documents",
        lambda _c: {"doc_type": "adr", "title": "Walk Created Decision", "body": _ADR_BODY,
                    "dry_run": False},
        captures="document",
    ),
    Step(
        "documents_update_document", "PATCH",
        lambda c: f"/api/documents/{_q(c.created['document'])}",
        lambda _c: {"title": "Walk Patched Decision", "dry_run": False},
    ),
    Step(
        # A row added to the fixture's typed table. An addition, because it is the one row edit that
        # states nothing it was based on and so needs no read before it.
        "documents_update_document_table", "PATCH",
        lambda c: f"/api/documents/{_q(c.backend.workspace.tabled_document)}/tables/{REGISTER_TABLE}",
        lambda _c: {"rows": [{"op": "add", "cells": {"entry": "Added by the write walk."}}], "dry_run": False},
    ),
    Step(
        # 204 as well as 200: a delete that answers "no content" is the correct answer, and my first
        # declaration of (200, 201) reported the product wrong for being right.
        "documents_delete_document", "DELETE",
        lambda c: f"/api/documents/{_q(c.created['document'])}?dry_run=false",
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        "connections_create_connection", "POST", lambda _c: "/api/connections",
        lambda c: {"source_entity": c.created["entity"], "connection_type": "archimate-serving",
                   "target_entity": c.fixture_entity, "dry_run": False},
        captures="connection",
    ),
    Step(
        "connections_update_connection", "PATCH",
        lambda c: f"/api/connections/{_q(c.created['connection'])}",
        lambda _c: {"description": "Patched by the write walk.", "dry_run": False},
    ),
    Step(
        # A delta over a set-valued relation, which is why the route is a PATCH and not a PUT. The
        # *add* branch is what a walk can assert against a fixture: removing an association it did not
        # make would be asserting nothing.
        "connections_update_connection_associations", "PATCH",
        lambda c: f"/api/connections/{_q(c.created['connection'])}/associated-entities",
        lambda c: {"add_entities": [c.fixture_other_entity], "dry_run": False},
    ),
    # ── groups: the whole lifecycle, including the rename that moves the resource's address ───────
    Step(
        "groups_create_group", "POST", lambda _c: "/api/groups",
        lambda _c: {"kind": "model-project", "slug": "walk-project", "name": "Walk Project"},
        must_have_written=False,
    ),
    Step(
        "groups_update_group", "PATCH", lambda c: f"/api/groups/model-project/{c.group_slug}",
        lambda _c: {"name": "Walk Project Renamed"}, must_have_written=False,
    ),
    Step(
        # A POST with an action segment rather than a PATCH field, because a rename re-files every
        # member and changes the resource's own address. Which is why it `records` the new slug: every
        # group step after this one addresses the group where the rename left it.
        "groups_rename_group", "POST",
        lambda c: f"/api/groups/model-project/{c.group_slug}/rename",
        lambda _c: {"name": "Walk Project Moved", "new_slug": "walk-project-moved"},
        records={"group_slug": "walk-project-moved"}, must_have_written=False,
    ),
    Step(
        "groups_archive_group", "POST",
        lambda c: f"/api/groups/model-project/{c.group_slug}/archive",
        lambda _c: {}, must_have_written=False,
    ),
    Step(
        "groups_unarchive_group", "POST",
        lambda c: f"/api/groups/model-project/{c.group_slug}/unarchive",
        lambda _c: {}, must_have_written=False,
    ),
    Step(
        # Two things found here, because nothing had ever requested this operation. `confirm` is a
        # typed-slug confirmation the route requires before destroying a model-project, answering 400
        # and naming the expected value when it is missing — correct, and documented nowhere a caller
        # would look. And with `confirm` supplied it used to answer **500**: the cascade report was
        # returned verbatim under a closed response model. Fixed, and this step is what keeps it fixed.
        "groups_delete_group", "DELETE",
        lambda c: f"/api/groups/model-project/{c.group_slug}?confirm={c.group_slug}",
        expect=(200, 204), must_have_written=False,
    ),
    # ── viewpoints: create one of the walk's own, then replace it ─────────────────────────────────
    Step(
        "viewpoints_create_viewpoint", "POST", lambda _c: "/api/viewpoints",
        lambda _c: {
            "definition": {"slug": "walk-viewpoint", "version": 1, "name": "Walk Viewpoint"},
            "dry_run": False,
        },
        must_have_written=False,
    ),
    Step(
        # The body spells the slug the path addresses, and only that one: a definition naming another
        # would make URL and payload disagree about what is being written, and the route refuses it.
        # A name-only change is descriptive, so it needs no version bump — a scope or query edit would.
        "viewpoints_replace_viewpoint", "PUT", lambda _c: "/api/viewpoints/walk-viewpoint",
        lambda _c: {
            "definition": {"slug": "walk-viewpoint", "version": 1, "name": "Walk Viewpoint Replaced"},
            "dry_run": False,
        },
        must_have_written=False,
    ),
    # ── matrices: their own contract, entity ids and connection-type configs rather than PUML ─────
    Step(
        "matrices_create_matrix", "POST", lambda _c: "/api/matrices",
        lambda c: {
            "name": "Walk Connection Matrix",
            "entity_ids": [c.fixture_entity, c.fixture_other_entity],
            "conn_type_configs": [{"conn_type": "archimate-serving", "active": True}],
            "dry_run": False,
        },
        captures="matrix",
    ),
    Step(
        "matrices_replace_matrix", "PUT",
        lambda c: f"/api/matrices/{_q(c.created['matrix'])}",
        lambda c: {
            "name": "Walk Connection Matrix Replaced",
            "entity_ids": [c.fixture_entity, c.fixture_other_entity],
            "conn_type_configs": [{"conn_type": "archimate-serving", "active": True}],
            "dry_run": False,
        },
    ),
    # ── diagrams: the replace, then the two metadata patches, then the edge label ─────────────────
    Step(
        # A full replacement, so the body restates the whole selection rather than a delta. The entity
        # and connection sets are the fixture diagram's own, because what is under test is the write
        # path and not the walk's ability to invent a different diagram.
        "diagrams_replace_diagram", "PUT",
        lambda c: f"/api/diagrams/{_q(c.fixture_diagram)}",
        lambda c: {
            "diagram_type": "archimate-application",
            "name": "Fixture Application View (replaced)",
            "entity_ids": [c.fixture_entity, c.fixture_other_entity],
            "connection_ids": [c.backend.workspace.ids("connection")[0]],
            "dry_run": False,
        },
    ),
    Step(
        # A delta: the one relation the diagram draws is taken off and drawn again, the lists not restated.
        "diagrams_patch_diagram", "PATCH",
        lambda c: f"/api/diagrams/{_q(c.fixture_diagram)}",
        lambda c: {
            "remove_connection_ids": [c.backend.workspace.ids("connection")[0]],
            "add_connection_ids": [c.backend.workspace.ids("connection")[0]],
            "dry_run": False,
        },
    ),
    Step(
        "diagrams_update_diagram_classifier_metadata", "PATCH",
        lambda c: (
            f"/api/diagrams/{_q(c.annotated[0])}/entities/{_q(c.annotated[1])}/metadata"
        ),
        lambda _c: {"patch": {"note": "Annotated by the write walk."}, "dry_run": False},
    ),
    Step(
        # The deepest write address in the product: diagram → classifier → attribute. `multiplicity`
        # and `note` are meta; the whitelist refuses `type`, so this cannot retype an attribute through
        # a route named for annotation.
        "diagrams_update_diagram_attribute_metadata", "PATCH",
        lambda c: (
            f"/api/diagrams/{_q(c.annotated[0])}/entities/{_q(c.annotated[1])}"
            f"/attributes/{_q(c.annotated[2])}/metadata"
        ),
        lambda _c: {
            "patch": {"multiplicity": "0..1", "note": "Annotated by the write walk."},
            "dry_run": False,
        },
    ),
    Step(
        # Last of the diagram steps, so the replace above cannot drop the override it sets. The key is
        # read from the diagram's own context route rather than derived — see `Context.edge_key_of`.
        "diagrams_set_diagram_edge_label", "PUT",
        lambda c: (
            f"/api/diagrams/{_q(c.fixture_diagram)}"
            f"/edges/{_q(c.edge_key_of(c.fixture_diagram))}/label"
        ),
        lambda _c: {"label": "labelled by the write walk", "dry_run": False},
    ),
    Step(
        "diagrams_sync_diagram_to_model", "POST",
        lambda c: f"/api/diagrams/{_q(c.fixture_diagram)}/sync",
        lambda _c: {"dry_run": False}, must_have_written=False,
    ),
    Step(
        "connections_cleanup_broken_references", "POST",
        lambda _c: "/api/connections/cleanup-broken-refs",
        lambda _c: {"dry_run": False}, must_have_written=False,
    ),
    # ── git: the engagement save, then the promotion and enterprise lifecycle it enables ──────────
    # Last on purpose, and in this order. `commit_engagement_work` refuses when there is nothing
    # uncommitted, so everything above is what it has to commit; and the enterprise branch lifecycle
    # presupposes a promotion having put something in the enterprise repository to commit.
    Step(
        "sync_save_engagement", "POST", lambda _c: "/api/sync/engagement/save",
        lambda _c: {"message": "Saved by the REST write walk", "push": True},
        must_have_written=False,
    ),
    Step(
        # File-level promotion into the fixture's own enterprise repository, and the step that gives
        # the three enterprise operations below something to be about — and the reference the two
        # change operations need, which it now reports as data rather than in prose.
        "promotion_execute_promotion", "POST", lambda _c: "/api/promote/execute",
        # The relation the walk authored points at an entity that stays, so it cannot go along and a
        # promotion that states nothing for it is refused.
        lambda c: {"entity_id": c.created["entity"], "dry_run": False,
                   "relation_outcomes": {c.created["connection"]: "leave_behind"}},
        must_have_written=False,
        captures="reference", captures_field="created_references",
    ),
    Step(
        # The promoted artifact is no longer this repository's to write, so editing it records a
        # change instead. The receipt names the *change*, which is what discarding it takes.
        "entities_update_entity", "PATCH", lambda c: f"/api/entities/{c.created['reference']}",
        lambda _c: {"summary": "Changed through REST, against promoted content.", "dry_run": False},
        captures="change",
    ),
    Step(
        # Before the discard, because a discarded change is not there to rebase. Reports `clean`
        # here: nothing has moved upstream since the edit, which is the honest answer and still
        # exercises the worktree, the replay and the verifier.
        "changes_rebase_change", "POST", lambda c: f"/api/changes/{c.created['change']}/rebase",
        must_have_written=False,
    ),
    Step(
        "sync_save_enterprise", "POST", lambda _c: "/api/sync/enterprise/save",
        lambda _c: {"message": "Promoted by the REST write walk", "push": False},
        must_have_written=False,
    ),
    Step(
        # After the enterprise save, and for a reason the operation states: a submission refuses to
        # publish unsaved enterprise work alongside the proposed kind, so this is the first point in
        # the walk where it can run. It replays the recorded edit upstream, commits it and pushes the
        # branch — the only step here carrying the `enterprise_proposal` intent.
        "changes_submit_changes", "POST", lambda _c: "/api/changes/submit",
        lambda c: {"artifact_ids": [c.created["change"]]},
        must_have_written=False,
    ),
    Step(
        "sync_submit_enterprise", "POST", lambda _c: "/api/sync/enterprise/submit",
        must_have_written=False,
    ),
    Step(
        # Irreversible, and it takes the submitted branch with it — which is exactly why it belongs
        # against a throwaway remote and nowhere else. `confirm` is a typed acknowledgement, not a
        # formality: without it the route answers 400 and says so.
        "sync_withdraw_enterprise", "POST", lambda _c: "/api/sync/enterprise/withdraw",
        lambda _c: {"confirm": True}, must_have_written=False,
    ),
    Step(
        # Last, and after the branch is gone: discarding ends a change, and running it here rather
        # than before the saves is what leaves one alive to submit. A submitted change is still
        # discardable — that is the pending half of the lifecycle.
        "changes_discard_change", "DELETE", lambda c: f"/api/changes/{c.created['change']}",
        must_have_written=False,
    ),
    # ── the confidential store's write surface ────────────────────────────────────────────────────
    #
    # Seventeen operations that were dark for one reason: every `/api/assurance/*` write needs the
    # store unlocked, and until the fixture built one the only unlocked store on this machine held the
    # analyst's evidence. They run against the fixture's disposable store and the content its author
    # wrote there.
    #
    # These come last in the engagement run, and two of them are why the order matters:
    # `assurance_model_this` writes an *entity* into the repository the steps above have been counting,
    # and `assurance_delete_anchor_security_snapshots` removes everything attached to the anchor,
    # including what the fixture ingested.
    #
    # None of them takes `dry_run`: the assurance surface has no preview, so there is no `wrote` flag
    # to check and every step sets `must_have_written=False`.
    #
    # That is safe *here* and would not be on the MCP mount, which is worth knowing. This surface
    # refuses with a status — a typed error envelope, 409 for a conflicting state, 422 for a bad field —
    # so `expect=(200, 201)` is the refusal check, and it is what caught `assurance_model_this` being
    # handed a node whose binding status was `unset`. The same operations invoked as MCP *tools* refuse
    # inside a 200 with a bare `{"error": …}`, a third shape `_answers.refusal` did not recognise until
    # this walk's 409 exposed a write the MCP walk had reported green.
    Step(
        "assurance_create_group", "POST", lambda _c: "/api/assurance/groups",
        lambda _c: {"name": "REST Walk Group", "description": "Authored by the REST write walk."},
        expect=(200, 201), captures="assurance_group", captures_field="group_id",
        must_have_written=False,
    ),
    Step(
        "assurance_file_analysis", "PUT",
        lambda c: f"/api/assurance/analyses/{_q(c.assurance.analysis)}/group",
        lambda c: {"group_id": c.created["assurance_group"]},
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        "assurance_update_analysis", "PATCH",
        lambda c: f"/api/assurance/analyses/{_q(c.assurance.analysis)}",
        lambda _c: {"name": "Fixture FMEA (renamed by the REST write walk)"},
        must_have_written=False,
    ),
    Step(
        "assurance_update_node", "PATCH",
        lambda c: f"/api/assurance/nodes/{_q(c.assurance.hazard_node)}",
        lambda _c: {"content_text": "Edited by the REST write walk."},
        must_have_written=False,
    ),
    Step(
        # Re-asserting the analysis the node already records. That is the idempotent case the route
        # documents and the only one reachable here: the operation exists to repair nodes authored
        # before provenance was mandatory, and the write path cannot produce one.
        "assurance_assign_node_provenance", "PUT",
        lambda c: f"/api/assurance/nodes/{_q(c.assurance.hazard_node)}/provenance",
        lambda c: {"analysis_id": c.assurance.filed_analysis},
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        "assurance_add_participating_node", "PUT",
        lambda c: (
            f"/api/assurance/analyses/{_q(c.assurance.analysis)}"
            f"/participating-nodes/{_q(c.assurance.hazard_node)}"
        ),
        expect=(200, 201, 204), must_have_written=False,
    ),
    Step(
        "assurance_remove_participating_node", "DELETE",
        lambda c: (
            f"/api/assurance/analyses/{_q(c.assurance.analysis)}"
            f"/participating-nodes/{_q(c.assurance.hazard_node)}"
        ),
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        # A VEX assessment before the walk ingests anything of its own, so it is about the component
        # the fixture's snapshot holds. Its canonical spelling is the store's, read back at authoring
        # time rather than reconstructed from the BOM here.
        "assurance_record_vex_assessment", "POST",
        lambda c: f"/api/assurance/arch-artifacts/{_q(c.assurance.security_anchor)}/vex-assessments",
        lambda c: {
            # The purl, not the `SCM@…` id: a VEX assessment is keyed by the package vocabulary's name
            # for the component, which is a different identifier from the one that addresses the row.
            "canonical_component_id": c.assurance.security_component_purl,
            "canonical_vulnerability_id": c.assurance.vulnerability,
            "vex_status": "under_investigation",
            "justification": "Recorded by the REST write walk.",
        },
        expect=(200, 201), must_have_written=False,
    ),
    Step(
        "assurance_ingest_security_signals", "POST",
        lambda c: (
            f"/api/assurance/arch-artifacts/{_q(c.assurance.security_anchor)}/security-snapshots"
        ),
        lambda _c: {
            "bom": dict(_WALK_BOM),
            "request_id": "rest-write-walk-1",
            "source": "rest-write-walk",
        },
        expect=(200, 201), captures="assurance_snapshot", captures_field="snapshot_id",
        must_have_written=False,
    ),
    Step(
        "assurance_record_gsn_publication", "POST",
        lambda c: f"/api/assurance/analyses/{_q(c.assurance.filed_analysis)}/gsn/publications",
        # A real repository diagram: the route reads it back through the model and answers 404 for one
        # it cannot find, so the fixture's own diagram is the only id that works.
        lambda c: {"diagram_id": c.fixture_diagram},
        must_have_written=False,
    ),
    Step(
        "assurance_seal_baseline", "POST", lambda _c: "/api/assurance/baselines",
        lambda c: {
            "analysis_id": c.assurance.filed_analysis,
            "notes": "Sealed by the REST write walk.",
        },
        expect=(200, 201), must_have_written=False,
    ),
    Step(
        "assurance_export_aibom", "POST", lambda _c: "/api/assurance/aibom/export",
        lambda _c: {"notes": "Exported by the REST write walk."},
        expect=(200, 201), must_have_written=False,
    ),
    Step(
        "assurance_model_this", "POST", lambda _c: "/api/assurance/model-this",
        # The binding path, not the separation-of-duties one: with a creator this writes an entity into
        # the repository and *then* binds it — two repositories, never atomic, by the use case's own
        # comment. Which is why it is here rather than among the steps that count entities.
        lambda c: {
            "assurance_node_id": c.assurance.bindable_node,
            "suggested_arch_type": "application-component",
            "suggested_name": "REST Walk Bound Component",
        },
        must_have_written=False,
    ),
    # A reference's life: registered against the fixture's second entity, moved onto its first — which
    # the hazard already references the same way, so the move removes it here and adds none — and the
    # reference left on the first removed. Each address uses the key the store answered with, since the
    # store canonicalises an artifact id.
    Step(
        "assurance_register_arch_ref", "POST", lambda _c: "/api/assurance/arch-refs",
        lambda c: {
            "assurance_node_id": c.assurance.hazard_node,
            "arch_artifact_id": c.fixture_other_entity,
            "ref_type": "evidenced-by-artifact",
        },
        captures="arch_ref_from", captures_field="arch_artifact_id", must_have_written=False,
    ),
    Step(
        "assurance_retarget_arch_refs", "POST", lambda _c: "/api/assurance/arch-refs/retarget",
        lambda c: {
            "from_arch_artifact_id": c.created["arch_ref_from"],
            "to_arch_artifact_id": c.fixture_entity,
            "dry_run": False,
        },
        captures="arch_ref_to", captures_field="to_arch_artifact_id", must_have_written=False,
    ),
    Step(
        "assurance_remove_arch_ref", "DELETE",
        lambda c: "/api/assurance/arch-refs?" + urllib.parse.urlencode({
            "assurance_node_id": c.assurance.hazard_node,
            "arch_artifact_id": c.created["arch_ref_to"],
            "ref_type": "evidenced-by-artifact",
        }),
        expect=(204,), must_have_written=False,
    ),
    Step(
        "assurance_delete_security_snapshot", "DELETE",
        lambda c: f"/api/assurance/security-snapshots/{_q(c.created['assurance_snapshot'])}",
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        # Everything still attached to the anchor, which after the delete above is what the fixture
        # ingested. Last of the signal steps for that reason.
        "assurance_delete_anchor_security_snapshots", "DELETE",
        lambda c: (
            f"/api/assurance/arch-artifacts/{_q(c.assurance.security_anchor)}/security-snapshots"
        ),
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        "assurance_delete_edge", "DELETE",
        lambda c: f"/api/assurance/edges/{_q(c.assurance.edge)}",
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        "assurance_delete_group", "DELETE",
        lambda c: f"/api/assurance/groups/{_q(c.created['assurance_group'])}",
        expect=(200, 204), must_have_written=False,
    ),
)


#: The enterprise write surface, walked by a **second, sequential** run against a second fixture backend
#: started with `--admin-mode`.
#:
#: Two runs rather than more steps in one, because `--admin-mode` is process-wide: `_require_admin`
#: answers 403 without it, and one backend cannot be both. That was recorded in `UNWALKED` as a
#: precondition needing "its own sequential run", and this is it — the cross-process lock in
#: `fixture_backend` is what makes *sequential* a fact rather than a hope.
#:
#: Everything here targets the **enterprise** repository, which is what `/admin/api/*` is for and why
#: these operations cannot be reached from the engagement surface at all: `admin_ops` asserts the
#: enterprise write root at every entry point.
ADMIN_STEPS: tuple[Step, ...] = (
    Step(
        "admin_create_entity", "POST", lambda _c: "/admin/api/entities",
        lambda _c: {
            "artifact_type": "application-component",
            "name": "Admin Walk Component",
            "dry_run": False,
        },
        captures="admin_entity",
    ),
    Step(
        "admin_update_entity", "PATCH",
        lambda c: f"/admin/api/entities/{_q(c.created['admin_entity'])}",
        lambda _c: {"summary": "Patched through the admin surface.", "dry_run": False},
    ),
    Step(
        # A second entity, so the connection below has two enterprise endpoints. The fixture's
        # enterprise repository starts empty of model content on purpose — it is what a promotion
        # target looks like before anything is promoted into it.
        "admin_create_entity", "POST", lambda _c: "/admin/api/entities",
        lambda _c: {
            "artifact_type": "application-component",
            "name": "Admin Walk Counterpart",
            "dry_run": False,
        },
        captures="admin_other_entity",
    ),
    Step(
        "admin_create_connection", "POST", lambda _c: "/admin/api/connections",
        lambda c: {
            "source_entity": c.created["admin_entity"],
            "connection_type": "archimate-serving",
            "target_entity": c.created["admin_other_entity"],
            "dry_run": False,
        },
        captures="admin_connection",
    ),
    Step(
        "admin_create_diagram", "POST", lambda _c: "/admin/api/diagrams",
        lambda c: {
            "diagram_type": "archimate-application",
            "name": "Admin Walk View",
            "entity_ids": [c.created["admin_entity"], c.created["admin_other_entity"]],
            "connection_ids": [c.created["admin_connection"]],
            "dry_run": False,
        },
        captures="admin_diagram",
    ),
    Step(
        "admin_delete_diagram", "DELETE",
        lambda c: f"/admin/api/diagrams/{_q(c.created['admin_diagram'])}?dry_run=false",
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        # Before the entities, because deleting an endpoint out from under a connection is a different
        # thing to test and not this walk's business.
        "admin_delete_connection", "DELETE",
        lambda c: f"/admin/api/connections/{_q(c.created['admin_connection'])}?dry_run=false",
        expect=(200, 204), must_have_written=False,
    ),
    Step(
        "admin_delete_entity", "DELETE",
        lambda c: f"/admin/api/entities/{_q(c.created['admin_entity'])}?dry_run=false",
        expect=(200, 204), must_have_written=False,
    ),
)


def _request(backend: FixtureBackend, step: Step, path: str, body: Any) -> tuple[int, Any]:
    if isinstance(body, bytes):
        data, media_type = body, "application/xml"
    else:
        data, media_type = None if body is None else json.dumps(body).encode("utf-8"), "application/json"
    request = urllib.request.Request(  # noqa: S310 - fixed scheme, local fixture backend
        f"{backend.base_url}{path}",
        data=data,
        method=step.method,
        headers={"Content-Type": media_type} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
            raw = response.read()
            # Not every route answers JSON: `/api/diagram-images/{filename}` serves a PNG, and decoding
            # it would report a working route as broken. The status is what a reachability walk asserts.
            return response.status, _decoded_or_none(raw)
    except urllib.error.HTTPError as error:
        # `HTTPError` is itself a file object: read it, then close it. Leaving it to the collector is
        # `ResourceWarning: Implicitly cleaning up <HTTPError ...>`, which under `filterwarnings =
        # ["error"]` fails whichever test the collector happened to be inside.
        with error:
            raw = error.read()
        try:
            detail: Any = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            detail = raw.decode("utf-8", "replace")
        return error.code, detail


def _decoded_or_none(raw: bytes) -> Any:
    """The body as JSON, or ``None`` where the route legitimately answers something else."""
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def walk(
    backend: FixtureBackend, steps: tuple[Step, ...] = STEPS
) -> tuple[list[str], list[str]]:
    """Run every step in order. Returns (operations that answered as declared, failures).

    `steps` is a parameter rather than always `STEPS` because the enterprise surface needs a backend in
    a different *mode*, not different content — see `ADMIN_STEPS`. The engine is the same; what differs
    is which backend it is pointed at.
    """
    context = Context(backend=backend)
    answered: list[str] = []
    failures: list[str] = []
    roots = local_paths_in_answers.serving_machine_roots(backend.workspace)

    for step in steps:
        try:
            path = step.path(context)
            body = step.body(context) if step.body is not None else None
        except KeyError as missing:
            failures.append(f"{step.operation_id}: needs {missing} from a step that did not run")
            continue
        except (LookupError, IndexError) as missing:
            # A path builder that had to *ask* the product for an argument and did not get one. Its
            # own failure, reported as its own, rather than as the request answering badly.
            failures.append(f"{step.operation_id}: could not address its target: {missing}")
            continue

        status, payload = _request(backend, step, path, body)
        if status not in step.expect:
            failures.append(f"{step.operation_id}: {step.method} {path} -> {status}, body={payload!r}")
            continue
        if (named := local_paths_in_answers.finding(step.operation_id, json.dumps(payload), roots)):
            failures.append(named)

        if step.must_have_written and isinstance(payload, dict) and payload.get("wrote") is False:
            issues = (payload.get("verification") or {}).get("issues") or payload
            failures.append(f"{step.operation_id}: answered {status} but wrote nothing: {issues!r}")
            continue

        answered.append(step.operation_id)
        context.created.update(step.records)
        if step.captures is not None:
            identifier = _captured(payload, step.captures_field)
            if not isinstance(identifier, str):
                failures.append(
                    f"{step.operation_id}: captured no {step.captures_field} from {payload!r}"
                )
                continue
            context.created[step.captures] = identifier

    return answered, failures


def _captured(payload: object, field_name: str) -> object:
    """The id a step takes out of an answer, whether the field holds one or a list of them.

    Promotion reports `created_references` as a list because it can promote several artifacts at
    once; every other capture here names a single id. Reading the first is right for a walk that
    promotes one thing, and stated rather than assumed.
    """
    if not isinstance(payload, dict):
        return None
    value = payload.get(field_name)
    return value[0] if isinstance(value, list) and value else value


def reached_operations(backend: FixtureBackend) -> frozenset[str]:
    """What the *server's own access log* says was requested — the register's measurement, not mine.

    Deliberately not the step list: a walk that reported its own intentions would keep reporting them
    after a route moved, which is the whole failure the register exists to make visible.
    """
    from src.infrastructure.rest.route_policy import ROUTE_POLICY
    from tools.quality.operation_execution import parse_requested_routes, requested_operations

    log_text = backend.log.read_text(encoding="utf-8", errors="replace")
    return requested_operations(parse_requested_routes(log_text), ROUTE_POLICY)


def _report(label: str, steps: tuple[Step, ...], answered: list[str], reached: frozenset[str]) -> None:
    print(f"\n{label}: {len(answered)} of {len(steps)} steps answered as declared:")
    for operation in answered:
        print(f"  {operation}")
    print(f"{len(reached)} manifest operations appear in that server's own log")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--keep", type=Path, default=None, help="keep the fixture workspace here")
    parser.add_argument(
        "--log-out", type=Path, default=None,
        help="copy the backend's access log here, so the operation register can read it",
    )
    parser.add_argument(
        "--admin-log-out", type=Path, default=None,
        help="the same, for the second (admin-mode) run's log",
    )
    args = parser.parse_args(argv)

    failures: list[str] = []

    # Two runs, sequentially, because `--admin-mode` is process-wide and the cross-process lock in
    # `fixture_backend` will not let the second start while the first is up. Each gets its own fresh
    # workspace, which is also what makes the admin run's empty enterprise repository honest: it is what
    # a promotion target looks like before anything has been promoted into it.
    with fixture_backend(args.keep) as backend:
        answered, run_failures = walk(backend, STEPS)
        reached = reached_operations(backend)
        if args.log_out is not None:
            args.log_out.write_text(
                backend.log.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
            )
    _report("engagement surface", STEPS, answered, reached)
    failures.extend(run_failures)

    with fixture_backend(admin_mode=True) as admin_backend:
        admin_answered, admin_failures = walk(admin_backend, ADMIN_STEPS)
        admin_reached = reached_operations(admin_backend)
        if args.admin_log_out is not None:
            args.admin_log_out.write_text(
                admin_backend.log.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
            )
    _report("enterprise surface (--admin-mode)", ADMIN_STEPS, admin_answered, admin_reached)
    failures.extend(admin_failures)

    print(f"\nnot walked, by precondition: {', '.join(UNWALKED) or '(nothing)'}")
    print(f"reached but broken, pinned: {', '.join(KNOWN_DEFECTS) or '(nothing)'}")
    if failures:
        print(f"\n{len(failures)} failure(s):")
        for failure in failures:
            print(f"  {failure}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
