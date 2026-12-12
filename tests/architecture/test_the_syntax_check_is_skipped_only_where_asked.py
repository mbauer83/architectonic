"""`ARCH_SKIP_PUML_SYNTAX` is switched in three places of the test suite, and never for a whole process.

The switch stops PlantUML drawing a diagram to check it, and the rules that read the rendered picture
(W37x–W39x) go with the drawing. `tests/tools/conftest.py` once set it in `os.environ` on import, so it
stayed on for whatever the same xdist worker ran next: a test about the picture in another directory saw
the rules on or off by the company it kept, and each file that noticed took the variable out again in its
own way. There is one place that switches it off (for the modules of `tests/tools`, taken back after each),
one fixture that asks for the check (`plantuml_syntax_check`), and one test of the product's switch itself.
"""

from __future__ import annotations

import re
from pathlib import Path

_TESTS = Path(__file__).resolve().parents[1]
_SWITCH = "ARCH_SKIP_PUML" + "_SYNTAX"

#: Where the switch may be named, and what each does with it.
_NAMED_IN = {
    "conftest.py": "the `plantuml_syntax_check` fixture, which takes it out for one test",
    "tools/conftest.py": "holds it for a module of `tests/tools` and takes it back",
    "application/write/test_verifier_syntax_pure.py": "the test of the switch itself",
}

_SET_FOR_THE_PROCESS = re.compile(r"os\.environ(\.setdefault\(|\[|\.update\(|\.pop\()|os\.putenv|os\.unsetenv")


def _naming_the_switch() -> dict[str, str]:
    return {
        path.relative_to(_TESTS).as_posix(): text
        for path in sorted(_TESTS.rglob("*.py"))
        if path != Path(__file__).resolve() and _SWITCH in (text := path.read_text(encoding="utf-8"))
    }


def test_the_switch_is_named_only_where_the_register_says() -> None:
    assert set(_naming_the_switch()) == set(_NAMED_IN), (
        "a test that needs the syntax check or the rendered picture's rules asks with the "
        "`plantuml_syntax_check` fixture; it does not handle the variable itself"
    )


def test_no_file_sets_the_switch_for_the_whole_process() -> None:
    offenders = [
        f"{name}:{number}"
        for name, text in _naming_the_switch().items()
        for number, line in enumerate(text.splitlines(), start=1)
        if _SWITCH in line and _SET_FOR_THE_PROCESS.search(line)
    ]
    assert not offenders, f"set through a fixture that takes it back, never in os.environ: {offenders}"
