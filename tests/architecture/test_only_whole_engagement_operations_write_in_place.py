"""Which code may send the single-write operations past the transaction, and so past the guard that holds
a write to its writer's space. [4.6, I-20]

`written_in_place` exists for an operation on the whole engagement that calls those operations once per
artifact. Anything that states it is not judged on what it changes, so it must be an operation a role
confined to a space is refused outright. The list is short and each entry says why it is on it; a new
write path cannot join it by importing a name.
"""

from __future__ import annotations

from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
_OWNER = "infrastructure/write/artifact_write/single_write.py"

#: module → why its writes are the whole engagement's and not one artifact's.
MAY_WRITE_IN_PLACE = {
    "infrastructure/exchange/archimate_model_exchange/write_adapter.py":
        "a model import: every element and relation of an exchange file, into the engagement",
}


def test_only_the_registered_operations_state_it() -> None:
    stating = sorted(
        str(path.relative_to(SRC)) for path in SRC.rglob("*.py")
        if "written_in_place" in path.read_text(encoding="utf-8") and str(path.relative_to(SRC)) != _OWNER
    )

    assert stating == sorted(MAY_WRITE_IN_PLACE)


def test_every_entry_is_still_there_and_says_why() -> None:
    for module, why in MAY_WRITE_IN_PLACE.items():
        assert (SRC / module).is_file(), module
        assert why.strip()
