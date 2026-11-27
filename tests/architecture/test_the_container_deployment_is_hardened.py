"""The shipped compose deployment runs read-only, takes its secrets as files, and backs up every volume.

These read the files an operator deploys — `docker-compose.yml`, the `Dockerfile`, the entrypoint and
`docker/backup-volumes.sh` — because those are the deployment; a test of the code beneath them would
pass while the image wrote to its own root filesystem or a backup missed a volume added later.
`tools/deployment/exercise_backup_restore.sh` runs the backup and the restore against a real container.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

import yaml  # type: ignore[import-untyped]

from src.infrastructure.rendering.plantuml_runner import MAX_HEAP_ENV, heap_ceiling
from tests.support.source_paths import REPO_ROOT

_COMPOSE = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
_APP = _COMPOSE["services"]["app"]
_DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
_BACKUP = (REPO_ROOT / "docker" / "backup-volumes.sh").read_text(encoding="utf-8")
_GUIDE = (REPO_ROOT / "docs" / "reference" / "docker-compose.md").read_text(encoding="utf-8")

#: Derived again on the next start that needs it, so not worth a backup.
_NOT_BACKED_UP = {"arch-models", "caddy-config"}


def _image_env(name: str) -> str:
    match = re.search(rf"^\s*{name}=(\S+?)(?:\s*\\)?$", _DOCKERFILE.split(" AS runtime", 1)[1], re.MULTILINE)
    assert match, f"the runtime stage sets no {name}"
    return match.group(1)


def _named_volumes(service: str = "app") -> dict[str, str]:
    """A service's named volumes and where it mounts them."""
    mounts = (entry.split(":") for entry in _COMPOSE["services"][service]["volumes"])
    return {parts[0]: parts[1] for parts in mounts if parts[0] in _COMPOSE["volumes"]}


def _tmpfs_paths() -> set[str]:
    return {entry.split(":", 1)[0] for entry in _APP.get("tmpfs", [])}


def test_the_root_filesystem_is_read_only() -> None:
    assert _APP.get("read_only") is True


def test_the_live_settings_document_is_on_a_tmpfs() -> None:
    """The entrypoint writes it on every start; a read-only root would refuse it anywhere else."""
    settings = PurePosixPath(_image_env("ARCH_SETTINGS_PATH"))

    assert str(settings.parent) in _tmpfs_paths()
    assert "/tmp" in _tmpfs_paths()


def test_every_writable_location_the_image_prepares_is_mounted() -> None:
    """A directory the image prepares for writing that compose does not mount is a read-only one."""
    prepared = re.search(r"RUN mkdir -p ([^\n\\]+)", _DOCKERFILE.split(" AS runtime", 1)[1])
    assert prepared
    mounted = set(_named_volumes().values()) | _tmpfs_paths()

    assert set(prepared.group(1).split()) <= mounted


def test_the_identity_store_has_a_volume_of_its_own() -> None:
    assert _named_volumes().get("arch-identity") == "/app/.arch-identity"


def test_secrets_are_mounted_read_only_and_none_is_passed_inline() -> None:
    secrets = [entry for entry in _APP["volumes"] if ":/run/secrets" in entry]
    inline = [name for name in _APP.get("environment", {}) if re.search(r"PASSWORD$|TOKEN$|SECRET$", name)]

    assert secrets and secrets[0].endswith(":ro")
    assert not inline, f"compose passes {inline} through the environment; name a file instead"


def test_the_backup_covers_every_volume_but_the_derived_ones() -> None:
    """Of the app and of Caddy, whose internal CA the clients trust; PocketBase keeps its own."""
    listed = set(re.findall(r"^([a-z]+):([a-z-]+):(/\S+)$", _BACKUP, re.MULTILINE))
    expected = {
        (service, name, path)
        for service in ("app", "caddy")
        for name, path in _named_volumes(service).items()
        if name not in _NOT_BACKED_UP
    }

    assert listed == expected


def test_the_guide_describes_every_volume() -> None:
    for name in _named_volumes():
        assert f"`{name}`" in _GUIDE, f"docs/reference/docker-compose.md does not describe {name}"


def test_the_image_caps_the_plantuml_heap_with_a_value_the_runner_accepts(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    stated = _image_env(MAX_HEAP_ENV)
    monkeypatch.setenv(MAX_HEAP_ENV, stated)

    assert heap_ceiling() == (f"-Xmx{stated}",)


def test_the_container_has_a_memory_limit() -> None:
    assert _APP["deploy"]["resources"]["limits"]["memory"]
