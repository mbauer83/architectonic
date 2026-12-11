"""A diagram as `artifact_query_read_artifact` answers it: each part once, and one part by name.

The repository's full read of a diagram carries the stored file whole (`puml_source`, which REST
answers because an editor saves against its revision) beside the record parsed from that file's
frontmatter (`extra`). Sent as they are, a diagram rendered from its own elements — a sequence, an
activity — stated every lifeline, message and binding three times: in the file's frontmatter, in the
record, and in a copy of `diagram-entities` beside it. A sequence of forty messages was 55 KB as sent,
and the read that an edit of it has to start from was refused.

So the answer states each part once: `puml` is the body (what `artifact_edit_diagram(puml=…)` takes),
and `extra` the record beyond the header. `revision` is the stored file's, as REST's read answers it:
what a patch or a replacement sends back as `base_revision`, for a diagram of any type. `sections`
names the parts — `puml`, then each key of the record — and `section=` asks for one of them, as it
asks for one `##` section of a document: the remedy a refusal names for a diagram too large to read
whole.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.artifacts.parsing import parse_diagram_source
from src.application.modeling.diagram_revision import replaced_revision

#: The part of a diagram that is its drawn body rather than a key of its record.
PUML = "puml"


def diagram_sections(extra: Mapping[str, object]) -> list[str]:
    """The parts a diagram can be read by: its body, then each key its record states."""
    return [PUML, *(str(key) for key in extra)]


def diagram_as_read(
    read: Mapping[str, object], extra: Mapping[str, object], section: str | None,
) -> dict[str, object]:
    """The repository's read of a diagram as MCP answers it; with `section`, that part alone.

    `read` is the summary or the full read; `extra` the diagram's record, which names its sections on
    either. Raises `ValueError` naming the sections where `section` is none of them.
    """
    sections = diagram_sections(extra)
    header = {key: value for key, value in read.items() if key not in {"puml_source", "extra"}}
    answer: dict[str, object] = {**header, "sections": sections}
    if "puml_source" not in read:
        return answer
    source = str(read["puml_source"])
    body = str(parse_diagram_source(source)["puml_body"])
    answer["revision"] = replaced_revision(source)
    if section is None:
        return {**answer, PUML: body, "extra": dict(extra)}
    if section == PUML:
        return {**answer, PUML: body}
    if section not in extra:
        raise ValueError(
            f"Diagram {read.get('artifact_id')} has no section {section!r}; it has: {', '.join(sections)}."
        )
    return {**answer, "extra": {section: extra[section]}}
