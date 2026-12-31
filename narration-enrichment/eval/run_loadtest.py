"""Load-test harness (walk 194) — the GOAL P-I "load numbers" gap.

Measures p50/p95/p99 + RPS for the surfaces WE own the latency of. The honest
framing first: on the priced path (/enrich with a live key) p99 belongs to the
PROVIDER — Gemini's tail is the tail. What this platform owns and must answer
for is (a) framework + DB overhead on free reads, (b) the readiness probe under
load, and (c) REFUSAL latency — a guard that takes 50ms to say 503 is itself an
outage amplifier (H16: the check may cost less than the work it refuses).

Zero dependencies (stdlib threads + urllib), zero LLM quota, zero writes:
every scenario is a GET, or an unauthenticated probe whose 401 is the point.

Run (two shells):
    # 1) boot the API (placeholder key is fine - nothing priced is called)
    cd narration-enrichment
    GEMINI_API_KEY=placeholder uv run uvicorn narration_enrichment.main:app --port 8002
    # 2) hammer it
    uv run python eval/run_loadtest.py --base-url http://127.0.0.1:8002 \
        --concurrency 16 --requests 400 [--api-key <key>]

Honesty: numbers from a dev laptop + uvicorn single worker are a SHAPE
(which surface is 10x which, where the knee is), not a capacity claim.
Capacity numbers need prod-like hardware and a worker count — named, not faked.
"""

from __future__ import annotations

import argparse
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

import ssl
import certifi

_CTX = ssl.create_default_context(cafile=certifi.where())


def _percentile(sorted_ms: list[float], pct: float) -> float:
    if not sorted_ms:
        return float("nan")
    idx = min(len(sorted_ms) - 1, max(0, round(pct / 100 * (len(sorted_ms) - 1))))
    return sorted_ms[idx]


def hammer(
    url: str,
    *,
    requests_total: int,
    concurrency: int,
    headers: dict[str, str] | None = None,
    expect_status: int | None = None,
) -> dict:
    """Fire requests_total GETs at url across concurrency threads; collect latencies."""
    latencies_ms: list[float] = []
    statuses: Counter = Counter()
    errors: Counter = Counter()
    lock = threading.Lock()
    per_thread = requests_total // concurrency

    def worker() -> None:
        local_lat: list[float] = []
        local_status: Counter = Counter()
        local_err: Counter = Counter()
        for _ in range(per_thread):
            req = urllib.request.Request(url, headers=headers or {})
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=10, context=_CTX) as resp:
                    resp.read()
                    local_status[resp.status] += 1
            except urllib.error.HTTPError as exc:
                # An expected refusal (401/429/503) is a MEASUREMENT, not an error.
                exc.read()
                local_status[exc.code] += 1
            except Exception as exc:  # noqa: BLE001 - load tool reports, never dies
                local_err[type(exc).__name__] += 1
                continue
            local_lat.append((time.perf_counter() - t0) * 1000.0)
        with lock:
            latencies_ms.extend(local_lat)
            statuses.update(local_status)
            errors.update(local_err)

    threads = [threading.Thread(target=worker) for _ in range(concurrency)]
    wall0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - wall0

    latencies_ms.sort()
    done = len(latencies_ms)
    unexpected = (
        sum(n for code, n in statuses.items() if code != expect_status)
        if expect_status is not None
        else 0
    )
    return {
        "n": done,
        "rps": round(done / wall, 1) if wall > 0 else None,
        "p50_ms": round(_percentile(latencies_ms, 50), 1),
        "p95_ms": round(_percentile(latencies_ms, 95), 1),
        "p99_ms": round(_percentile(latencies_ms, 99), 1),
        "statuses": dict(statuses),
        "transport_errors": dict(errors),
        "unexpected_statuses": unexpected,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="FREE load shapes for the narration platform")
    ap.add_argument("--base-url", default="http://127.0.0.1:8002")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--requests", type=int, default=400)
    ap.add_argument("--api-key", default=None, help="optional: adds the authed /insights/digest scenario")
    args = ap.parse_args()

    scenarios: list[tuple[str, str, dict[str, str] | None, int | None]] = [
        # (name, path, headers, expected status)
        ("liveness (framework floor)", "/health", None, 200),
        ("readiness (SELECT 1 probe)", "/health/ready", None, 200),
        ("stats (DB aggregation)", "/stats", None, 200),
        ("enrichments list (DB read)", "/enrichments?limit=20", None, 200),
        # The refusal drill: an unauthenticated hit on an auth-gated surface.
        # 401 IS the expected result - we are measuring how fast "no" is.
        ("auth refusal latency (401)", "/metrics", None, 401),
    ]
    if args.api_key:
        scenarios.append(
            ("insights digest (4 scans, authed)", "/insights/digest",
             {"X-API-Key": args.api_key}, 200)
        )

    print(f"target {args.base_url}  concurrency {args.concurrency}  "
          f"requests/scenario {args.requests}")
    print("NOTE: dev-machine numbers are a SHAPE, not a capacity claim.\n")
    header = f"{'scenario':<34}{'n':>5}{'rps':>8}{'p50':>8}{'p95':>8}{'p99':>8}  statuses"
    print(header)
    print("-" * len(header))
    worst_unexpected = 0
    for name, path, headers, expect in scenarios:
        r = hammer(
            args.base_url + path,
            requests_total=args.requests,
            concurrency=args.concurrency,
            headers=headers,
            expect_status=expect,
        )
        worst_unexpected = max(worst_unexpected, r["unexpected_statuses"])
        print(f"{name:<34}{r['n']:>5}{r['rps']:>8}{r['p50_ms']:>8}{r['p95_ms']:>8}"
              f"{r['p99_ms']:>8}  {r['statuses']}"
              + (f"  transport_errors={r['transport_errors']}" if r["transport_errors"] else ""))
    print("\ndone. unexpected statuses across scenarios:", worst_unexpected)
    return 0 if worst_unexpected == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
