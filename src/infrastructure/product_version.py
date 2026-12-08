"""The version of the product this process runs, as its installed package metadata states it.

Read rather than declared: a version declared beside the package had already diverged from it once (the
OpenAPI document claimed 0.3.0 against a 0.1.0 package), so whatever states the running version reads it here.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version

#: What is stated where the package is not installed, as from a bare source tree.
UNKNOWN_VERSION = "0.0.0+unknown"


def product_version() -> str:
    """The running product's version."""
    try:
        return package_version("architectonic")
    except PackageNotFoundError:
        return UNKNOWN_VERSION
