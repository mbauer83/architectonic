"""A picture's suggestions — what is one and two steps from what it draws — are read from the neighbours by id.

They were read from each element's whole context: every connection of every element projected into the read
model, its file named by repository path. Each of those asks SQLite and the filesystem, and each call lets
another request thread in; with five picture reads at once, a read that took 0.16 s alone took 6.5 s, and
the stress-analysis canvas missed its wait. A hop needs only the ids at the far end of each relation, which
the index answers directly (`find_neighbors`).
"""

from __future__ import annotations

from pathlib import Path

from src.domain.ontology_representation.artifact_types import RepoMount
from src.infrastructure.artifact_index.service import ArtifactIndex
from src.infrastructure.picture_reading.picture_context import hop_suggestions
from tests.infrastructure.artifact_index._combined_fixtures import write_connection, write_entity
from tests.support.typed_table_documents import runtime_catalogs

_ALPHA, _BETA, _GAMMA = "REQ@1.alpha.alpha", "REQ@2.beta.beta", "REQ@3.gamma.gamma"


class _ContextsCounted(ArtifactIndex):
    """The index, counting the whole-context reads asked of it."""

    contexts_read = 0

    def read_entity_context(self, artifact_id: str):  # type: ignore[no-untyped-def]  # noqa: ANN201
        type(self).contexts_read += 1
        return super().read_entity_context(artifact_id)


def test_a_suggestion_is_one_and_two_steps_away_and_reads_no_elements_context(tmp_path: Path) -> None:
    root = tmp_path / "engagements" / "ENG" / "architecture-repository"
    folder = root / "model" / "motivation" / "requirement"
    for artifact_id, name in ((_ALPHA, "Alpha"), (_BETA, "Beta"), (_GAMMA, "Gamma")):
        write_entity(folder / f"{artifact_id}.md", artifact_id, name)
    write_connection(root, _ALPHA, _BETA)
    write_connection(root, _BETA, _GAMMA)
    index = _ContextsCounted([RepoMount(root=root, scope="engagement", engagement_label="ENG")])
    try:
        index.refresh()
        _ContextsCounted.contexts_read = 0
        groups = hop_suggestions(index, [_ALPHA], runtime_catalogs(), max_hops=2, limit_per_hop=25)
    finally:
        index.close()

    assert [(group["hop"], [item["artifact_id"] for item in group["items"]]) for group in groups] == [
        (1, [_BETA]), (2, [_GAMMA]),
    ]
    assert _ContextsCounted.contexts_read == 0, "a suggestion read whole element contexts to find neighbour ids"
