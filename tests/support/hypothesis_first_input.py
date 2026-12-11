"""What Hypothesis reads once per process is read before a property's generation is timed.

Hypothesis does one-off work inside the first input it draws, and counts it as that input's
generation time:

- it collects the literal constants of every local module imported since its last input, so a worker
  that has imported most of the product by the time it reaches its first property reads well over a
  thousand files there;
- it builds the Unicode category table and the set of characters its default codec can encode the
  first time a strategy draws unconstrained text, over every code point where its storage directory
  does not hold them yet — a fresh checkout.

`HealthCheck.too_slow` allows one second of generation, so a strategy that builds an input in
milliseconds was refused for whichever property a worker happened to run first: three different
tests over the change-set generators, in three runs. The fixture below does that reading before the
test starts. It changes no setting, so the health check still holds every strategy to its own cost.

The entry points are Hypothesis internals, imported at module level so that a release which moves
them fails every run at once rather than letting the refusals return.
`tests/architecture/test_a_property_is_not_charged_for_what_hypothesis_reads_once.py` holds the behaviour.
"""

from __future__ import annotations

import pytest
from hypothesis import is_hypothesis_test
from hypothesis.internal.charmap import charmap, intervals_from_codec
from hypothesis.internal.conjecture.providers import _get_local_constants

#: The codec `st.text()` and `st.characters()` draw within unless a strategy names another.
_DEFAULT_CODEC = "utf-8"


def read_what_hypothesis_reads_once() -> None:
    """The constants of the modules imported so far, and the tables unconstrained text is drawn from."""
    _get_local_constants()
    charmap()
    intervals_from_codec(_DEFAULT_CODEC)


@pytest.fixture(autouse=True)
def _hypothesis_has_read_what_it_reads_once(request: pytest.FixtureRequest) -> None:
    if is_hypothesis_test(getattr(request.node, "obj", None)):
        read_what_hypothesis_reads_once()
