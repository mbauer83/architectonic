"""A restricted reader's store answers every question itself; none falls through unfiltered. [4.4]

`ScopedStore` stands between a repository and the index for a reader with a restricted scope. It is
safe only while it is complete: a store method it did not define, reached through a passthrough, would
answer for the whole repository. So it has no passthrough, and it and the classes it is built from
define each member of the store's interface themselves — a method added to the interface fails here
until someone has decided what a restricted reader is shown by it.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from src.application.artifacts.scoped_store import ScopedStore
from src.application.ports import ReadableArtifactStore

_ARTIFACTS = Path(inspect.getfile(ScopedStore)).parent


def _members(protocol: type) -> set[str]:
    return {
        name for base in protocol.__mro__ if base.__module__.startswith("src.")
        for name, value in vars(base).items()
        if not name.startswith("_") and (callable(value) or isinstance(value, property))
    }


def _defined() -> set[str]:
    """Names defined by the scoped store and the classes of this project it is built from."""
    return {name for base in ScopedStore.__mro__ if base is not object for name in vars(base)}


def test_every_member_of_the_stores_interface_is_defined_on_the_scoped_store() -> None:
    members = _members(ReadableArtifactStore)

    assert len(members) > 40, "the interface was not read"
    assert members - _defined() == set()


def test_it_has_no_passthrough() -> None:
    assert not {"__getattr__", "__getattribute__"} & _defined()


def test_everything_the_repository_asks_its_store_is_defined() -> None:
    asked = {
        node.attr
        for source in _ARTIFACTS.glob("*.py")
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Attribute) and node.value.attr == "_store"
        and isinstance(node.value.value, ast.Name) and node.value.value.id == "self"
    }

    assert asked, "the repository's reads were not found"
    assert asked - _defined() == set()
