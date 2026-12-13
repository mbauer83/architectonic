"""The repository's `Dockerfile`, read one build stage at a time.

Tests that read one stage of it split the file on `AS runtime` and took everything after, which is the stage
only while it is the last, or each carried its own copy of a stage reader. One reading, by the stage's own
`FROM … AS name` line up to the next `FROM`, serves them all.
"""

from __future__ import annotations

import re

from tests.support.source_paths import REPO_ROOT

DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")


def stage(name: str) -> str:
    """The Dockerfile's stage *name*, from its `FROM … AS name` line to the next `FROM`."""
    match = re.search(rf"^FROM\s+\S+\s+AS\s+{name}\s*$(.*?)(?=^FROM\s|\Z)", DOCKERFILE, re.MULTILINE | re.DOTALL)
    assert match is not None, f"the Dockerfile has no stage {name!r}"
    return match.group(1)
