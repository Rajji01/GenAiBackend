"""MCP Integration Hub (GOAL P-III) — one governed door over N backends.

The 2026 MCP spec deliberately leaves auth granularity, budgets and audit to
the implementer; this package IS that layer: per-key auth (hashed at rest),
per-key token buckets, per-call audit rows, structural tool-poisoning defense
(our static descriptions; every backend byte data-framed), read-only v1."""
