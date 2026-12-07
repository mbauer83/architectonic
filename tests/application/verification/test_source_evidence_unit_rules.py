"""The source-evidence block's unit rules are verifier findings, on elements and connections alike."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.application.artifacts.schema import clear_schema_cache
from src.application.verification._verifier_rules_schema import (
    check_connection_metadata_schema,
    stated_property_issues,
)
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.domain.repository.repo_default_source_evidence_schemata import source_evidence_properties
from src.domain.source_evidence.block import StatedWithoutRepository, block_breaches

_REVISION = "0123456789abcdef0123456789abcdef01234567"
_REPOSITORY = "https://github.com/example/shop"
_SCHEMA = DEFAULT_SCHEMATA["attributes.application-component.schema.json"]


def _codes(props: dict[str, str]) -> list[str]:
    issues = stated_property_issues(
        props, _SCHEMA, artifact_type="application-component", attribute_types={}, loc="here",
    )
    return [issue.code for issue in issues]


class TestTheUnit:
    def test_a_repository_alone_is_a_valid_block(self) -> None:
        assert block_breaches({"Source Repository": _REPOSITORY}) == ()

    def test_nothing_stated_breaks_nothing(self) -> None:
        assert block_breaches({"Owner": "team"}) == ()

    def test_a_revision_and_paths_each_need_the_repository(self) -> None:
        assert block_breaches({"Source Revision": _REVISION, "Source Paths": ["src/"]}) == (
            StatedWithoutRepository("Source Revision"),
            StatedWithoutRepository("Source Paths"),
        )

    def test_an_empty_path_list_states_nothing(self) -> None:
        assert block_breaches({"Source Paths": []}) == ()


class TestOnAnElement:
    def test_the_whole_block_is_silent(self) -> None:
        assert _codes({
            "Source Repository": _REPOSITORY, "Source Revision": _REVISION, "Source Paths": '["src/shop/"]',
        }) == []

    @pytest.mark.parametrize("attribute", ["Source Revision", "Source Paths"])
    def test_a_part_without_the_repository_is_w051(self, attribute: str) -> None:
        value = _REVISION if attribute == "Source Revision" else '["src/shop/"]'

        assert _codes({attribute: value}) == ["W051"]

    def test_a_revision_that_is_not_a_full_hash_is_refused(self) -> None:
        assert _codes({"Source Repository": _REPOSITORY, "Source Revision": "v1.2.0"}) == ["W042"]


class TestOnAConnection:
    def _check(self, tmp_path: Path, metadata: dict[str, object]) -> list[str]:
        clear_schema_cache()
        schemata = tmp_path / ".arch-repo" / "schemata"
        schemata.mkdir(parents=True)
        (schemata / "connection-metadata.archimate-serving.schema.json").write_text(
            json.dumps({"type": "object", "properties": source_evidence_properties()}), encoding="utf-8",
        )
        result = VerificationResult(path=tmp_path / "x.outgoing.md", file_type="connection")
        check_connection_metadata_schema(metadata, "archimate-serving", tmp_path, result, "here")
        return [issue.code for issue in result.issues]

    def test_the_whole_block_is_silent(self, tmp_path: Path) -> None:
        assert self._check(tmp_path, {
            "Source Repository": _REPOSITORY, "Source Revision": _REVISION, "Source Paths": ["src/"],
        }) == []

    def test_paths_without_the_repository_is_w051(self, tmp_path: Path) -> None:
        assert self._check(tmp_path, {"Source Paths": ["src/"]}) == ["W051"]


class TestThePaths:
    def test_a_range_needs_a_revision(self) -> None:
        assert _codes({"Source Repository": _REPOSITORY, "Source Paths": '["src/a.py#L1-L9", "src/b.py"]'}) == [
            "W052"
        ]

    def test_a_pinned_range_is_silent(self) -> None:
        assert _codes({
            "Source Repository": _REPOSITORY, "Source Revision": _REVISION, "Source Paths": '["src/a.py#L1-L9"]',
        }) == []

    @pytest.mark.parametrize("path", ["src/*.py", "/src/a.py", "src/../a.py", "src/#L1"])
    def test_a_path_the_syntax_does_not_permit_is_w053(self, path: str) -> None:
        assert _codes({
            "Source Repository": _REPOSITORY, "Source Revision": _REVISION, "Source Paths": json.dumps([path]),
        }) == ["W053"]

    def test_each_breach_is_its_own_finding(self) -> None:
        assert _codes({"Source Paths": '["src/a.py#L3", "src/*"]'}) == ["W051", "W053", "W052"]
