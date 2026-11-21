#!/usr/bin/env bash
# P8 D3 (§3-14 walk 38) — the zero-quota smoke test.
#
# Proves the stack is WIRED using only free surfaces (P8_DESIGN.md §5):
# no LLM call, no embedding, no API key needed — so it can run after
# every `docker compose up` (or against a bare uvicorn) without
# touching Gemini quota. What it checks:
#   1. /health answers 200           — the process is up.
#   2. /stats answers 200 + JSON     — the DB is reachable (it's a read).
#   3. an auth-gated route WITHOUT a key answers 401 (never 200/500)
#      — the auth posture survived deployment (P3 invariant #1).
#   4. /docs answers 200             — the OpenAPI surface is served.
#
# Usage: ./smoke.sh            (defaults to http://localhost:8000)
#        BASE_URL=http://localhost:8001 ./smoke.sh
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
fail=0

check() { # check <name> <expected_status> <path>
    local name="$1" expected="$2" path="$3" got
    # On connection failure curl still emits "000" via -w, so don't
    # add a fallback echo — that double-reports as "000000" (caught
    # live on the first run of this script).
    got=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "${BASE_URL}${path}" || true)
    got="${got:-000}"
    if [ "$got" = "$expected" ]; then
        echo "  OK   ${name} (${path} -> ${got})"
    else
        echo "  FAIL ${name} (${path} -> ${got}, expected ${expected})"
        fail=1
    fi
}

echo "smoke: ${BASE_URL}"
check "health (liveness)"              200 "/health"
check "readiness (DB-checked)"         200 "/health/ready"
check "stats (DB read, open by P1)"    200 "/stats"
check "auth posture: insights w/o key" 401 "/insights/recurring"
check "auth posture: digest w/o key"   401 "/insights/digest"
check "auth posture: ops w/o key"      401 "/ops/cache"
check "auth posture: jobs w/o key"     401 "/jobs/smoke-probe"
check "auth posture: metrics w/o key"  401 "/metrics"
check "openapi docs"                   200 "/docs"

if [ "$fail" -ne 0 ]; then
    echo "SMOKE FAILED — see RUNBOOK.md (first 5 minutes)"
    exit 1
fi
echo "SMOKE GREEN — stack wired, zero quota spent"
