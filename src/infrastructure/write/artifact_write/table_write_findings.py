"""What a write of one table's rows answers of the document's findings: those it caused or touched.

A document is verified whole on every write, and the write answered every finding: one misspelled
column on thirty rows of one table made each later write of any other table answer thirty warnings,
about 9 KB, and the one the write itself caused was somewhere among them.

A write that is refused answers every finding, as before: what refuses it may be a finding the document
already had (a link naming nothing stored refuses a row write that leaves it), and the gate that
refuses is the only reader of which. A row write that is allowed answers:

* every **error**, should the gate ever allow one;
* the warnings the write **caused**: those the document did not have as it was stored. A row removed
  from one table leaves a row of another naming it, and that warning is this write's;
* the warnings about the table it **wrote**, which the author is looking at (`details.table`, stated
  by the table verifier);

and counts the other warnings, which stood before and stand unchanged, as `other_warnings`.
`artifact_verify` on the document lists them.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Any

from src.domain.verification_findings import Issue


def _said(issue: Issue) -> tuple[str, str, str]:
    """A finding apart from where it was verified: the two verifications read two temporary files."""
    return (str(issue.severity), issue.code, issue.message)


def table_write_verification(
    verification: dict[str, Any], found: Sequence[Issue], stood: Sequence[Issue], table: str,
) -> dict[str, Any]:
    """*verification* of the document a row write of *table* leaves, with the issues narrowed to the write's.

    *found* are the findings about the document as written, in the order *verification* lists them;
    *stood* those about it as it was stored.
    """
    standing = Counter(_said(issue) for issue in stood)
    kept: list[Any] = []
    for issue, served in zip(found, verification["issues"], strict=True):
        already_there = standing[_said(issue)] > 0
        if already_there:
            standing[_said(issue)] -= 1
        about_the_table = (issue.details or {}).get("table") == table
        if issue.severity == "error" or not already_there or about_the_table:
            kept.append(served)
    return {**verification, "issues": kept, "other_warnings": len(found) - len(kept)}
