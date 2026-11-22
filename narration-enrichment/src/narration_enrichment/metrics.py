"""
§3-14 walk 47 — GET /metrics: Prometheus text exposition, hand-rolled.

Why hand-rolled (§3-7): the exposition format is ~"# HELP / # TYPE /
name value" lines over counters and gauges we ALREADY hold in process —
pulling in prometheus_client to render six metrics is ceremony. The
format below is the stable text/plain; version=0.0.4 contract every
scraper (Prometheus, VictoriaMetrics, Grafana Agent, a curl) reads.

What this deliberately IS and ISN'T:
- IS: the in-process health signals an operator graphs and alerts on —
  cache hit/miss/stale counters + the kill-switch state, circuit state,
  in-flight occupancy vs cap, MCP bucket population. Zero DB hit, zero
  network: a scrape costs microseconds and can never add load during
  the incident it exists to observe.
- ISN'T: DB aggregates (enrichment counts, job rollups, token spend) —
  those already live on /stats, /ops/ingest, /ops/llm as JSON and a
  scrape-per-15s of SELECT COUNT(*) would be self-inflicted load.
- Per-replica BY NATURE: every value here is this process's memory.
  N replicas = N scrapes = correct (Prometheus labels by instance);
  summing across replicas is the scraper's job, not ours. (Same
  honesty as the in-process limiter notes.)

Counter vs gauge discipline: monotonically increasing things (hits,
misses) are counters — Prometheus computes rate() over them; things
that go up AND down (in-flight, circuit state) are gauges. Mislabel a
gauge as a counter and rate() silently graphs nonsense.
"""

from narration_enrichment import semantic_cache, token_bucket
from narration_enrichment.circuit_breaker import llm_breaker
from narration_enrichment.config import get_settings
from narration_enrichment.load_shed import enrich_shed

# The circuit's enum → a numeric gauge. The mapping is part of the
# contract (alert rules compare against it), so it is documented in the
# HELP line and NEVER reordered.
_CIRCUIT_VALUES = {"CLOSED": 0, "HALF_OPEN": 1, "OPEN": 2}


def _line(name: str, help_text: str, metric_type: str, value) -> str:
    return (
        f"# HELP {name} {help_text}\n"
        f"# TYPE {name} {metric_type}\n"
        f"{name} {value}\n"
    )


def render() -> str:
    """One scrape = one consistent-enough snapshot (each read is atomic;
    cross-metric skew of a few microseconds is irrelevant at scrape
    resolution)."""
    cache = semantic_cache.get_stats()
    out: list[str] = []

    out.append(_line(
        "narration_semantic_cache_hits_total",
        "Semantic-cache hits (each hit = one full LLM call saved).",
        "counter", cache["hits"]))
    out.append(_line(
        "narration_semantic_cache_misses_total",
        "Semantic-cache misses (novel text, disabled cache, or degraded lookup).",
        "counter", cache["misses"]))
    out.append(_line(
        "narration_semantic_cache_stale_skips_total",
        "Cache entries skipped by the freshness guards (TTL / policy-version bust).",
        "counter", cache["stale_skips"]))
    out.append(_line(
        "narration_semantic_cache_enabled",
        "The walk-29 kill-switch: 1 enabled, 0 disabled (SEMANTIC_CACHE_ENABLED).",
        "gauge", 1 if cache.get("enabled", semantic_cache.CACHE_ENABLED) else 0))

    out.append(_line(
        "narration_llm_circuit_state",
        "Shared LLM circuit breaker: 0=CLOSED 1=HALF_OPEN 2=OPEN.",
        "gauge", _CIRCUIT_VALUES.get(llm_breaker.state, 2)))  # .state is a @property

    # Private-attr reads, acknowledged: the limiter exposes no snapshot
    # API and adding one for a renderer is ceremony — but if these names
    # change, THIS file is the one that breaks, loudly, in its tests.
    out.append(_line(
        "narration_enrich_in_flight",
        "Requests currently inside the enrich path (load shed occupancy).",
        "gauge", enrich_shed._in_flight))
    out.append(_line(
        "narration_enrich_in_flight_max",
        "The load-shed cap (ENRICH_MAX_IN_FLIGHT); occupancy at cap = next request sheds.",
        "gauge", enrich_shed._max))

    out.append(_line(
        "narration_mcp_buckets",
        "Distinct API keys currently holding an MCP token bucket (population, not budget).",
        "gauge", len(token_bucket.mcp_budget._buckets)))

    # §3-14 walk 112 — the Prometheus build_info convention: a constant-1
    # gauge whose LABEL carries the build identity, so dashboards can join
    # any panel against "which sha was running then" and an alert can fire
    # on sha MIX across replicas mid-rollout. Same source of truth as
    # /ops/version (GIT_SHA env, default "unknown" = honestly unstamped).
    # Late import: main imports this module at startup, so a top-level
    # import back into main would be a cycle; by scrape time main is loaded.
    from narration_enrichment.main import _PROCESS_STARTED_AT as _started

    sha = get_settings().git_sha
    out.append(
        f"# HELP narration_build_info Build identity (constant 1; the git_sha label is the payload).\n"
        f"# TYPE narration_build_info gauge\n"
        f'narration_build_info{{git_sha="{sha}"}} 1\n'
    )

    from datetime import datetime, timezone
    uptime = (datetime.now(timezone.utc) - _started).total_seconds()
    out.append(_line(
        "narration_uptime_seconds",
        "Seconds since process start (resets on restart; a fresh deploy shows near-zero).",
        "gauge", round(uptime, 3)))

    return "".join(out)
