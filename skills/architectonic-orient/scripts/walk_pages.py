#!/usr/bin/env python3
"""Walk a paged Architectonic REST listing to its end and write one JSON object per row.

Every listing answers `{items, next_cursor, total}`; the next page is asked for by passing
`next_cursor` back as `cursor`, and the walk ends when it is null, or absent (a route that omits
nulls leaves it out on the last page). This does that loop once, so a
script or pipeline step does not have to: it adds the engagement to the address, sends the token,
and stops on a repeated cursor instead of looping forever.

    walk_pages.py --base https://arch.example.com --engagement shop \
        --path /api/entities --param artifact_type=requirement --output requirements.jsonl

The token is read from --token-file, else from the ARCH_TOKEN environment variable; a deployment
without accounts needs none. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from typing import IO, Any

Fetch = Callable[[str, Mapping[str, str]], Mapping[str, Any]]


class NotAPage(ValueError):
    """The address answered something other than a page of rows."""


class Refused(ValueError):
    """The deployment refused the request; the message is its own, which names what to change."""


def refusal(status: int, body: bytes) -> Refused:
    """The refusal a non-200 answer carries: the error's message, and each field error with it.

    A query key the operation does not declare is refused with 422 `validation_error`, whose
    message lists the keys the operation accepts.
    """
    try:
        answer = json.loads(body)
    except ValueError:
        return Refused(f"{status}: {body[:200]!r}")
    error = answer.get("detail") if isinstance(answer, dict) else None
    if not isinstance(error, dict) or "message" not in error:
        return Refused(f"{status}: {answer}")
    return Refused(f"{status} {error.get('code', 'refused')}: {error['message']}")


def walk(fetch: Fetch, path: str, params: Mapping[str, str], limit: int = 200) -> Iterator[Mapping[str, Any]]:
    """Every row of the listing at `path`, page after page, in the order the listing serves them."""
    query = {**params, "limit": str(limit)}
    seen: set[str] = set()
    while True:
        page = fetch(path, query)
        if not isinstance(page, Mapping) or not isinstance(page.get("items"), list) or "total" not in page:
            raise NotAPage(f"{path} did not answer a page ({{items, next_cursor, total}})")
        yield from page["items"]
        cursor = page.get("next_cursor")
        if cursor is None:
            return
        if cursor in seen:
            raise NotAPage(f"{path} answered the cursor {cursor!r} twice")
        seen.add(cursor)
        query = {**query, "cursor": str(cursor)}


def address(base: str, engagement: str | None, path: str) -> str:
    """The URL of `path` on the deployment at `base`, inside `/e/<engagement>` when one is named."""
    prefix = f"/e/{urllib.parse.quote(engagement, safe='')}" if engagement else ""
    return f"{base.rstrip('/')}{prefix}/{path.lstrip('/')}"


def http_fetch(base: str, engagement: str | None, token: str | None) -> Fetch:
    def fetch(path: str, params: Mapping[str, str]) -> Mapping[str, Any]:
        url = f"{address(base, engagement, path)}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - the caller names the deployment
                answer: Mapping[str, Any] = json.load(response)
                return answer
        except urllib.error.HTTPError as refused:
            raise refusal(refused.code, refused.read()) from None

    return fetch


def write_rows(rows: Iterator[Mapping[str, Any]], out: IO[str]) -> int:
    count = 0
    for row in rows:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
        count += 1
    return count


def _param(text: str) -> tuple[str, str]:
    key, sep, value = text.partition("=")
    if not sep or not key:
        raise argparse.ArgumentTypeError(f"expected key=value, got {text!r}")
    return key, value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="the deployment's address, e.g. https://arch.example.com")
    parser.add_argument("--engagement", help="the engagement's name; needed where several are served")
    parser.add_argument("--path", required=True, help="the listing, e.g. /api/entities")
    parser.add_argument("--param", type=_param, action="append", default=[], help="a query key=value; repeatable")
    parser.add_argument("--limit", type=int, default=200, help="rows per page (at most 200)")
    parser.add_argument("--token-file", help="a file holding the access token; default: $ARCH_TOKEN")
    parser.add_argument("--output", help="write rows here instead of standard output")
    args = parser.parse_args(argv)

    token = os.environ.get("ARCH_TOKEN")
    if args.token_file:
        with open(args.token_file, encoding="utf-8") as handle:
            token = handle.read().strip()
    rows = walk(http_fetch(args.base, args.engagement, token), args.path, dict(args.param), args.limit)
    try:
        if args.output:
            with open(args.output, "w", encoding="utf-8") as out:
                count = write_rows(rows, out)
        else:
            count = write_rows(rows, sys.stdout)
    except (Refused, NotAPage) as stopped:
        print(stopped, file=sys.stderr)
        return 2
    print(f"{count} rows", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
