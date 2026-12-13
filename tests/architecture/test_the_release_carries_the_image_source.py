"""No image is published without its corresponding source, attached to the same release and proved the same way.

`release.yml` builds the image in `publish`, collects the source of every third-party binary in it from inside
it (`image_source_bundle produce`), and attaches that bundle to the GitHub release beside the GUI bundle: in
`SHA256SUMS` and under the one build-provenance attestation step every asset goes through. `publish-deployment`
needs `publish`, so nothing is pushed before the release holds the source; it builds from the layers `publish`
cached, and the pushed digest is tagged, signed and charted only after its own statement of its sources is
found identical to the one in the released bundle. These tests hold that order.
"""

from __future__ import annotations

from typing import Any

from src.application.software_update.release import image_source_asset_name
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.bootstrap import image_source_notice as notice
from src.infrastructure.bootstrap.image_source_bundle import IMAGE_JDK_ORIGIN, IMAGE_STATEMENT, STATEMENT
from tests.support.dockerfile_stages import stage
from tests.support.source_paths import REPO_ROOT

_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"
_PRODUCE = "-m src.infrastructure.bootstrap.image_source_bundle produce"
_VERSION = "${{ steps.version.outputs.version }}"


def _jobs() -> dict[str, Any]:
    document = parse_yaml(_WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document["jobs"]


def _steps(job: str) -> list[dict[str, Any]]:
    return _jobs()[job]["steps"]


def _index(steps: list[dict[str, Any]], predicate: Any, what: str) -> int:
    found = [i for i, step in enumerate(steps) if predicate(step)]
    assert len(found) == 1, f"expected one step that {what}, found {len(found)}"
    return found[0]


def _runs(text: str) -> Any:
    return lambda step: text in str(step.get("run", ""))


def _uses(action: str) -> Any:
    return lambda step: str(step.get("uses", "")).startswith(action)


def test_publish_collects_the_source_from_the_image_it_built_before_stating_any_digest() -> None:
    steps = _steps("publish")
    built = _index(steps, lambda step: step.get("name") == "Build the image this release publishes", "builds it")
    collected = _index(steps, _runs(_PRODUCE), "collects the source")
    digests = _index(steps, _runs("> SHA256SUMS"), "writes SHA256SUMS")
    assert built < collected < digests
    assert steps[built]["with"]["tags"] in steps[collected]["run"], "the source is collected from the image built"
    # The build reads the clean checkout: before dependencies, the GUI build or anything else writes into it.
    first_writer = min(
        _index(steps, _runs("uv sync"), "syncs dependencies"), _index(steps, _runs("npm run build"), "builds the GUI")
    )
    assert built < first_writer


def test_the_source_bundle_is_in_sha256sums_attested_by_the_one_step_and_released() -> None:
    steps = _steps("publish")
    in_shell = image_source_asset_name("${version}")
    digests = steps[_index(steps, _runs("> SHA256SUMS"), "writes SHA256SUMS")]["run"]
    assert f'"{in_shell}"' in digests.split("> SHA256SUMS")[0]
    attest = _index(steps, _uses("actions/attest-build-provenance"), "attests build provenance")
    assert f"release/{image_source_asset_name(_VERSION)}" in steps[attest]["with"]["subject-path"]
    release = _index(steps, _runs("gh release create"), "creates the release")
    assert f'"release/{in_shell}"' in steps[release]["run"]
    assert attest < release
    every_job = [step for job in _jobs().values() for step in job.get("steps", [])]
    assert sum(1 for step in every_job if _uses("actions/attest-build-provenance")(step)) == 1, (
        "one attestation step signs every release asset"
    )


def test_nothing_is_pushed_before_the_release_holds_the_source() -> None:
    jobs = _jobs()
    assert jobs["publish-deployment"]["needs"] == "publish"
    publish = jobs["publish"]["steps"]
    assert _index(publish, _runs(_PRODUCE), "collects the source") < _index(
        publish, _runs("gh release create"), "creates the release"
    )


def test_the_pushed_image_is_checked_against_the_released_source_before_it_is_named() -> None:
    steps = _steps("publish-deployment")
    pushed = _index(steps, _uses("docker/build-push-action"), "pushes the image")
    checked = _index(steps, _runs("cmp "), "compares the statements")
    script = steps[checked]["run"]
    assert 'gh release download "$GITHUB_REF_NAME"' in script and "sha256sum --check" in script
    assert f" {IMAGE_STATEMENT} " in script and '"$IMAGE@$DIGEST"' in script
    assert f'"${{asset%.tar}}/{STATEMENT}"' in script
    assert image_source_asset_name("${VERSION}") in script
    signed = _index(steps, _runs("cosign sign"), "signs and tags")
    charted = _index(steps, _runs("helm push"), "publishes the chart")
    assert pushed < checked < signed < charted
    assert "push-by-digest=true" in steps[pushed]["with"]["outputs"], "the image has no tag until it is checked"


def test_the_pushed_image_is_built_from_the_layers_the_source_was_collected_from() -> None:
    publish = _steps("publish")
    built = publish[_index(publish, lambda step: step.get("name") == "Build the image this release publishes", "")]
    deployment = _steps("publish-deployment")
    pushed = deployment[_index(deployment, _uses("docker/build-push-action"), "pushes the image")]
    scope = built["with"]["cache-to"].removeprefix("type=gha,mode=max,")
    assert scope.startswith("scope=")
    assert pushed["with"]["cache-from"] == f"type=gha,{scope}"
    for same in ("context", "platforms"):
        assert built["with"][same] == pushed["with"][same], same


def test_the_image_statement_names_the_release_asset() -> None:
    sources = notice.ImageSources(jdk=notice.DebianSource("openjdk-21", "21.0.9+10-1~deb13u1"), runtime=())
    text = notice.render(sources, version="9.9.9")
    assert f"`{image_source_asset_name('9.9.9')}`" in text
    assert "GitHub release `v9.9.9`" in text


def test_the_licensing_guide_names_the_asset() -> None:
    guide = (REPO_ROOT / "docs" / "reference" / "licensing.md").read_text(encoding="utf-8")
    assert image_source_asset_name("<version>") in guide


def test_the_bundle_reads_the_statement_and_the_jdk_record_where_the_dockerfile_writes_them() -> None:
    assert f"--output {IMAGE_JDK_ORIGIN}" in stage("builder")
    runtime = stage("runtime")
    assert f"--jdk-origin {IMAGE_JDK_ORIGIN}" in runtime and f"--output {IMAGE_STATEMENT}" in runtime
