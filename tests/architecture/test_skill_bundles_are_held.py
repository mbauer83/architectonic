"""What a skill ships beside its `SKILL.md` is held by a test, names only shipped viewpoints, and carries
no id of this repository's own model.

Three rules of the skills rework (B166), each against the product's own declaration:

* **An untested bundled file is not shipped.** A worked example, a script or a reference states facts
  about the product that the tool-name gate cannot read. Each file under `skills/` or `skills-contrib/` other than a
  `SKILL.md` is named by a test under `tests/skills/`, or stands in the register below of files that
  predate the rule. The register only shrinks: a file it names that is gone, or that a test now
  holds, fails here until its row is removed.
* **A viewpoint a skill names is one every deployment has.** A skill is served to deployments whose
  engagement catalogues differ; a slug only one engagement defines answers "unknown viewpoint"
  everywhere else.
* **No self-model id in a shipped skill.** An id resolves in one engagement in the world, this
  repository's own; anywhere else it is a dangling reference an agent will try to read.
"""

from __future__ import annotations

import re
from pathlib import Path

from src.domain.artifact_id import is_entity_id, stable_id
from src.infrastructure.skills.catalog import (
    CONTRIBUTOR_SKILLS,
    SERVED_SKILLS,
    SHARED_DIRECTORY,
    shared_reference_copies,
    stale_shared_copies,
)
from src.infrastructure.viewpoint_declarations import load_module_viewpoint_catalog
from src.ontologies.archimate_4._loader import _PACKAGE_DIR as ARCHIMATE_PACKAGE

REPO_ROOT = Path(__file__).resolve().parents[2]
#: A contributor skill is not served, but its bundled files are followed as literally; paths below are relative to
#: whichever of the two directories holds the skill, and a skill's name is unique across both.
SKILL_ROOTS = (SERVED_SKILLS, CONTRIBUTOR_SKILLS)
SKILL_TESTS = REPO_ROOT / "tests" / "skills"
SELF_MODEL = REPO_ROOT / "engagements"

#: Bundled files shipped before every bundled file needed a test. Shrink-only.
UNTESTED_BEFORE_THE_RULE = frozenset({
    "architecture-modelling/references/task-sequences.md",
    "architecture-modelling/references/tool-examples.md",
    "assurance-case/assets/assurance-case-template.md",
    "assurance-case/references/gsn-method.md",
    "assurance-case/scripts/completeness_check.md",
    "assurance-case/scripts/draft_gsn_from_hazards.md",
    "cast-investigation/assets/cast-investigation-template.md",
    "cast-investigation/references/cast-method.md",
    "grc-management/assets/compliance-statement-template.md",
    "grc-management/assets/risk-assessment-template.md",
    "grc-management/references/grc-method.md",
    "grc-management/scripts/sbom_cve_context_pull.md",
    "stpa-analysis/assets/stpa-analysis-template.md",
    "stpa-analysis/references/stpa-method.md",
    "usability-scenario-run/harness-setup.md",
    "usability-scenario-run/method.md",
})

#: Skill files that still name self-model ids, from before the rule. Shrink-only.
SELF_MODEL_IDS_BEFORE_THE_RULE = frozenset({
    "architecture-modelling/SKILL.md",
    "architecture-modelling/references/task-sequences.md",
})

_SLUG_ARGUMENT = re.compile(r"""\bslug\s*=\s*["']([a-z0-9-]+)["']""")
_ARTIFACT_SUFFIXES = (".outgoing.md", ".md", ".puml")


def _skill_files() -> dict[str, Path]:
    return {
        path.relative_to(root).as_posix(): path
        for root in SKILL_ROOTS
        for path in sorted(root.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def _shared_copies() -> set[str]:
    """Copies of a shared file: held through their source, which `test_a_shared_file_is_held_once` asks for."""
    return {path.relative_to(root).as_posix() for root in SKILL_ROOTS for path in shared_reference_copies(root)}


def _bundled() -> set[str]:
    return {name for name, path in _skill_files().items() if path.name != "SKILL.md"} - _shared_copies()


def _skill_texts() -> dict[str, str]:
    return {
        name: path.read_text(encoding="utf-8")
        for name, path in _skill_files().items()
        if path.suffix in {".md", ".py"}
    }


def _tested(bundled: set[str]) -> set[str]:
    tests = "\n".join(path.read_text(encoding="utf-8") for path in SKILL_TESTS.rglob("test_*.py"))
    return {name for name in bundled if Path(name).name in tests and Path(name).parts[0] in tests}


def _self_model_stems() -> set[str]:
    stems = set()
    for path in SELF_MODEL.rglob("*@*"):
        name = path.name
        for suffix in _ARTIFACT_SUFFIXES:
            name = name.removesuffix(suffix)
        if is_entity_id(name):
            stems.add(stable_id(name))
    return stems


def test_a_skill_name_is_held_by_one_directory() -> None:
    names = [path.parent.name for root in SKILL_ROOTS for path in root.glob("*/SKILL.md")]

    assert names and len(names) == len(set(names))


_BUNDLED_PATH = re.compile(r"\b((?:references|scripts|assets)/[A-Za-z0-9_./-]+\.[a-z]+)\b")


def test_every_file_a_skill_names_is_in_the_skill() -> None:
    """A skill is installed and served as its own directory: a file it names must be in it."""
    unresolved = {
        (skill_file.parent.name, named)
        for root in SKILL_ROOTS
        for skill_file in root.glob("*/SKILL.md")
        for named in _BUNDLED_PATH.findall(skill_file.read_text(encoding="utf-8"))
        if not (skill_file.parent / named).is_file()
    }

    assert unresolved == set()


def test_every_skill_naming_a_shared_file_holds_it_as_written_once() -> None:
    """The change routes, and any other shared file, are one source; each skill holds the copy generator 5 wrote."""
    assert any(shared_reference_copies(SERVED_SKILLS)), "no skill names a shared file: the check reads nothing"
    assert [path for root in SKILL_ROOTS for path in stale_shared_copies(root)] == [], (
        "run uv run tools/docs/generate_mcp_docs.py"
    )


def test_a_shared_file_is_held_once() -> None:
    shared = {f"{SHARED_DIRECTORY}/{path.name}" for path in (SERVED_SKILLS / SHARED_DIRECTORY).glob("*")}

    assert shared and shared <= _bundled()


def test_every_bundled_file_is_held_by_a_test() -> None:
    bundled = _bundled()
    untested = bundled - _tested(bundled) - UNTESTED_BEFORE_THE_RULE

    assert untested == set(), "a bundled file needs a test under tests/skills/ naming it"


def test_the_register_of_untested_files_only_shrinks() -> None:
    bundled = _bundled()
    stale = {name for name in UNTESTED_BEFORE_THE_RULE if name not in bundled or name in _tested(bundled)}

    assert stale == set(), "remove these rows: the file is gone or a test now holds it"


def test_a_viewpoint_a_skill_names_ships_with_the_product() -> None:
    shipped = {definition.slug for definition in load_module_viewpoint_catalog(ARCHIMATE_PACKAGE).entries}
    named = {
        (where, slug) for where, text in _skill_texts().items() for slug in _SLUG_ARGUMENT.findall(text)
    }

    assert named, "no skill names a viewpoint: the check reads nothing"
    assert {(where, slug) for where, slug in named if slug not in shipped} == set()


def test_no_skill_carries_an_id_of_this_repositorys_own_model() -> None:
    stems = _self_model_stems()
    assert stems, "the self-model was not found: the check reads nothing"

    carrying = {where for where, text in _skill_texts().items() if any(stem in text for stem in stems)}

    assert carrying - SELF_MODEL_IDS_BEFORE_THE_RULE == set()
    assert SELF_MODEL_IDS_BEFORE_THE_RULE - carrying == set(), "remove these rows: the ids are gone"
