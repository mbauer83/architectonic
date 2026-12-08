"""A repository read by a role on the whole engagement whom a deployment policy keeps from every requirement.

What is out of such a reader's scope is what the policy keeps from them inside it: a goal is theirs to read,
the two requirements it is related to, the relation between them and a diagram drawing them are not. For
the tests of candidate reads and writes made as that reader, over REST and MCP. [B197, B199]
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.artifact_id import connection_id, stable_conn_id
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import INSIDE, OPEN_A, OPEN_B, OPEN_VIEW, diagram_in
from tests.support.search_visibility_fixtures import write_file

GOAL = "GOL@1000000301.Goal.widget-goal"
TOWARDS_A = stable_conn_id(connection_id(GOAL, OPEN_A, "archimate-association"))

NO_REQUIREMENTS = '''
@id("requirements-are-read-by-nobody")
forbid(principal, action in Action::"read", resource)
when { resource is Collection && resource.type == "requirement" };
'''
#: What only the requirements, their relations and the diagram drawing them say.
HIDDEN = ("Widget Alpha", "Widget Beta", "Widget view 1000000207", OPEN_A, OPEN_B, INSIDE, TOWARDS_A, "OpenA", "OpenB")


def entity(root: Path, artifact_id: str, artifact_type: str, name: str, *, to: tuple[str, ...] = ()) -> None:
    """An entity in the group `open`, with the display block a picture draws it by, related to *to*."""
    folder = root / "projects" / "open" / "model" / "motivation" / artifact_type
    prefix, random = artifact_id.split("@")[0], artifact_id.split(".")[1]
    write_file(folder / f"{artifact_id}.md", (
        f"---\nartifact-id: {artifact_id}\nartifact-type: {artifact_type}\nname: {name}\nversion: 0.1.0\n"
        f"status: draft\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n## {name}\n\n"
        f"About the {name}.\n\n"
        f"<!-- §display -->\n\n### archimate\n\n```yaml\nlabel: {name}\nalias: {prefix}_{random}\n```\n"
    ))
    if to:
        write_file(folder / f"{artifact_id}.outgoing.md", (
            f"---\nsource-entity: {artifact_id}\nversion: 0.1.0\nstatus: draft\n---\n\n<!-- §connections -->\n\n"
            + "".join(f"### archimate-association → {target}\n\n" for target in to)
        ))


def corpus(tmp_path: Path) -> Path:
    """A goal related to a requirement, which is related to another; a diagram that draws the two."""
    root = tmp_path / "engagements" / ENGAGEMENT / "architecture-repository"
    entity(root, GOAL, "goal", "Widget Goal", to=(OPEN_A,))
    entity(root, OPEN_A, "requirement", "Widget Alpha", to=(OPEN_B,))
    entity(root, OPEN_B, "requirement", "Widget Beta")
    diagram_in(root, "open", OPEN_VIEW, [OPEN_A, OPEN_B], [INSIDE])
    generate_static_includes(root)
    return root


def serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


@dataclass(frozen=True)
class RestrictedReader:
    """The deployment serving *root*, and the principal `wendy` an agent's token stands for."""

    accounts: ServedAccounts
    root: Path
    wendy: Any


def restricted_reader(tmp_path: Path, root: Path, policies: str = NO_REQUIREMENTS) -> RestrictedReader:
    serve(root)
    repo = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    accounts = out_of_the_way_of_the_limits(serving_accounts(
        tmp_path / "accounts", deployment_policies=policies,
        entity_types=lambda _engagement: {record.artifact_type for record in repo.list_entities()},
    ))
    wendy = account(accounts.identity, "wendy")
    minted = mint_token(
        accounts.identity, wendy.id, name="agent", scope=TokenScope(engagements=frozenset({ENGAGEMENT}), write=True),
        now=NOW,
    )
    return RestrictedReader(accounts, root, principal_of_token(accounts.identity, minted.text, source=None, now=NOW))
