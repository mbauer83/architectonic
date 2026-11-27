"""Measure a running container's memory while every diagram of its repository is drawn.

    uv run python tools/deployment/measure_render_memory.py <container> <base-url> [--workers 4]

The load is what a team opening diagrams produces, all at once: every diagram the backend lists is
fetched as SVG and as PNG by several concurrent clients, which starts the SVG and the PNG PlantUML
processes and keeps them busy, and `docker stats` is sampled throughout. The peak and the settled
figure afterwards are what `ARCH_MEMORY_LIMIT` and `ARCH_PLANTUML_MAX_HEAP` are sized from. The
requests carry a legend, so none is answered from a picture already on disk; measure a freshly
started container for the cold figure.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3, "kB": 1000, "MB": 1000**2, "GB": 1000**3}


def _bytes(text: str) -> int:
    for unit in sorted(_UNITS, key=len, reverse=True):
        if text.endswith(unit):
            return int(float(text[: -len(unit)]) * _UNITS[unit])
    return int(float(text))


def _sample(container: str) -> tuple[int, int]:
    out = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", container],
        capture_output=True, text=True, check=True, timeout=30,
    ).stdout.strip()
    used, limit = (part.strip() for part in out.split("/"))
    return _bytes(used), _bytes(limit)


def _jvms(container: str) -> int:
    out = subprocess.run(
        ["docker", "exec", container, "sh", "-c", "ls /proc/*/cmdline | xargs -n1 cat 2>/dev/null | tr '\\0' ' '"],
        capture_output=True, text=True, check=False, timeout=30,
    ).stdout
    return out.count("plantuml.jar")


def _diagram_ids(base: str) -> list[str]:
    with urllib.request.urlopen(f"{base}/api/diagrams?limit=1000", timeout=120) as response:
        body = json.load(response)
    items = body.get("items", body) if isinstance(body, dict) else body
    return [item["artifact_id"] for item in items]


def _fetch(url: str) -> tuple[int, float]:
    started = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=180) as response:
            response.read()
            return response.status, time.monotonic() - started
    except urllib.error.HTTPError as exc:
        return exc.code, time.monotonic() - started


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("container")
    parser.add_argument("base_url")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    idle, limit = _sample(args.container)
    ids = _diagram_ids(base)
    # With a legend: a lensed request is drawn for the reader, never served from the picture on disk,
    # so every request reaches PlantUML. SVG is the display, PNG the export.
    urls = [f"{base}/api/diagrams/{i}/svg?legend=true" for i in ids] + [
        f"{base}/api/diagrams/{i}/download?format=png&legend=true" for i in ids
    ]

    samples: list[int] = []
    jvm_peak = 0
    done = threading.Event()

    def sampler() -> None:
        nonlocal jvm_peak
        while not done.is_set():
            samples.append(_sample(args.container)[0])
            jvm_peak = max(jvm_peak, _jvms(args.container))

    watcher = threading.Thread(target=sampler, daemon=True)
    watcher.start()
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(_fetch, urls))
    elapsed = time.monotonic() - started
    done.set()
    watcher.join()
    statuses: dict[int, int] = {}
    for status, _ in results:
        statuses[status] = statuses.get(status, 0) + 1
    settled = _sample(args.container)[0]

    mib = 1024**2
    print(json.dumps({
        "diagrams": len(ids),
        "requests": len(urls),
        "workers": args.workers,
        "seconds": round(elapsed, 1),
        "statuses": statuses,
        "slowest_seconds": round(max((t for _, t in results), default=0.0), 2),
        "limit_mib": round(limit / mib),
        "idle_mib": round(idle / mib),
        "peak_mib": round(max(samples, default=idle) / mib),
        "settled_mib": round(settled / mib),
        "plantuml_processes_peak": jvm_peak,
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
