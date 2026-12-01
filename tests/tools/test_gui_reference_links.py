"""The reference-link helpers, exercised through node because they are shipped JavaScript.

``toGuiArtifactHref`` used to be tested here too, in two cases — one of which asserted
``/document?id=``, a GUI route that has never existed. It was a dead second copy of the
addressing rules; the live one is ``matrixMarkdown.ts``, tested in TypeScript where the type
checker can see it and where it builds its hrefs from the route builders.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_node(expr: str) -> str:
    result = subprocess.run(
        ["node", "--input-type=module", "-e", expr],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def test_build_reference_markdown_uses_relative_path_for_existing_document() -> None:
    output = _run_node(
        """
        import { buildReferenceMarkdown } from './tools/gui/src/ui/lib/referenceLinks.js'
        const value = buildReferenceMarkdown({
          currentPath: 'docs/adr/ADR@1.a.current.md',
          targetPath: 'model/application/components/APP@2.b.target.md',
          title: 'Target Component',
        })
        console.log(value)
        """,
    )
    assert output == "[Target Component](../../model/application/components/APP@2.b.target.md)"


def test_build_reference_markdown_uses_relative_path_for_new_document_draft() -> None:
    output = _run_node(
        """
        import { buildReferenceMarkdown, draftDocumentPath } from './tools/gui/src/ui/lib/referenceLinks.js'
        const value = buildReferenceMarkdown({
          currentPath: draftDocumentPath('adr', 'decisions/adr'),
          targetPath: 'docs/spec/SPE@2.b.target.md',
          title: 'Target Spec',
          section: 'Decision',
        })
        console.log(value)
        """,
    )
    assert output == "[Target Spec - Decision](../../spec/SPE@2.b.target.md#decision)"


def test_draft_document_path_uses_configured_subdirectory() -> None:
    output = _run_node(
        """
        import { draftDocumentPath } from './tools/gui/src/ui/lib/referenceLinks.js'
        console.log(draftDocumentPath('adr', 'decisions/adr'))
        """,
    )
    assert output == "docs/decisions/adr/__draft__.md"


def test_an_entity_in_a_project_can_link_to_a_diagram() -> None:
    output = _run_node(
        """
        import { relativePathBetweenArtifacts } from './tools/gui/src/ui/lib/referenceLinks.js'
        console.log(relativePathBetweenArtifacts(
          'projects/platform/model/technology/nodes/n.md',
          'diagram-catalog/diagrams/d.puml',
        ))
        """,
    )
    assert output == "../../../../../diagram-catalog/diagrams/d.puml"
