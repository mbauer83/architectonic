"""The self-model backend imports guidance as CI's browser job does, into a cache under its own scratch root.

The wizard's composed domain context renders only from imported guidance, and CI imports it before the
browser specs (`arch-import-guidance`); a scratch deployment that did not ran those specs against a product
without it. The import must land in the scratch deployment's own cache: the one a deployment without its
own falls back to (`~/.config/arch-repo/guidance-cache`) is the developer's, and a gate never writes there.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from src.domain.guidance.guidance import GUIDANCE_FORMAT
from tools.quality import fixture_workspace
from tools.quality.self_model_backend import GUIDANCE_CACHE, committed_guidance_source, import_guidance

_SOURCE = f"""
guidance_format: {GUIDANCE_FORMAT}
workspace: "TEST-ONLY workspace text."
meta_ontologies:
  archimate-4:
    motivation:
      context: "TEST-ONLY domain context for motivation"
"""


def test_guidance_is_imported_into_the_scratch_roots_cache_and_nowhere_else(tmp_path: Path) -> None:
    root, home = tmp_path / "scratch", tmp_path / "home"
    home.mkdir()
    settings = fixture_workspace.assurance_settings_document(root)
    settings.parent.mkdir(parents=True)
    settings.write_text(yaml.safe_dump({"backend": {"port": 1}}), encoding="utf-8")
    source = tmp_path / "guidance.yaml"
    source.write_text(_SOURCE, encoding="utf-8")
    env = fixture_workspace.assurance_child_env(root) | {"HOME": str(home)}

    cache = import_guidance(root, env, str(source))

    assert cache == root / GUIDANCE_CACHE
    context = yaml.safe_load((cache / "archimate-4.guidance.yaml").read_text(encoding="utf-8"))
    assert context["meta_ontologies"]["archimate-4"]["motivation"]["context"].startswith("TEST-ONLY")
    assert not any(home.rglob("*")), "the import wrote outside the scratch root"
    stated = yaml.safe_load(settings.read_text(encoding="utf-8"))
    assert stated == {"backend": {"port": 1}, "deployment": {"guidance_cache_root": str(cache)}}


def test_without_a_source_the_committed_settings_default_is_imported() -> None:
    committed = yaml.safe_load((Path(__file__).resolve().parents[2] / "config" / "settings.yaml").read_text())

    assert committed_guidance_source() == committed["guidance"]["default_source"]
