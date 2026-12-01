"""The engagement a backend serves, as the assurance stores it opens are told it (`engagement_assignment`).

While exactly one engagement is served, a store opened by this process gives it the items that record none,
and so does attaching a second engagement, first. A process serving none — a command-line tool — tells its
stores nothing.
"""

from __future__ import annotations


def sole_served_engagement() -> str | None:
    """The engagement this process serves, where it serves exactly one: what a store it opens gives the items
    that record no engagement (`engagement_assignment`). None in a process serving none, as a command-line
    tool's is."""
    from src.application.assurance.engagement_assignment import sole_engagement  # noqa: PLC0415
    from src.infrastructure.rest.routers import _served  # noqa: PLC0415

    return sole_engagement([served.name for served in _served.served()])


def assign_before_another_engagement_is_served() -> int:
    """While one engagement is served, give it the items an open store holds that record none — before a second
    is attached, after which they would count as nobody's. Items made since the store opened by work that
    records no engagement are what this reaches; the open itself reached the rest."""
    from src.application.assurance.engagement_assignment import assign_to_the_sole_engagement  # noqa: PLC0415
    from src.infrastructure.assurance.store_factory import cached_stores  # noqa: PLC0415
    from src.infrastructure.assurance.write_serialization import run_write  # noqa: PLC0415
    from src.infrastructure.rest.routers import _served  # noqa: PLC0415

    served = [engagement.name for engagement in _served.served()]
    return sum(
        run_write(lambda store=store: assign_to_the_sole_engagement(store, served)) for store in cached_stores()
    )
