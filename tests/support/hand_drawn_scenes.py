"""A generated scene of the rendered-pictures model given a box drawn by hand, and nothing else to say so.

The diagram states no `manual-layout`: only its body tells that it draws what its generated body would not,
which is the case a flag cannot answer for (`diagram_body_ownership.written_by_hand`).
"""

from __future__ import annotations

from pathlib import Path

from tests.support.rendered_pictures import RenderedModel

#: The box drawn by hand round the customer, as a team box is drawn on a hand-laid picture.
TEAM_BOX = 'rectangle "Team / Project A" <<BusinessGrouping>> {'


def drawn_by_hand(model: RenderedModel, scene: str = "top-to-bottom") -> Path:
    """*scene*'s file, its body given a team box round the customer by hand; the frontmatter is untouched."""
    path = Path(model.scenes[scene].path)
    customer = model.alias("customer")
    lines = path.read_text(encoding="utf-8").splitlines()
    at = next(index for index, line in enumerate(lines) if line.rstrip().endswith(f"as {customer}"))
    lines[at:at + 1] = [TEAM_BOX, lines[at], "}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
