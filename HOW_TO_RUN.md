# HOW_TO_RUN.md â€” har project ko chalane/test karne ka master runsheet

> **Kyu (Rajat, 2026-12-30 / AGENTS Â§3-16):** "maan le mai ek project dkh rha jo tu self walk
> kra usme bhut kch kr chukka ho â€” to mje pta ho ki mai kaise test kru, kya run steps,
> commands, sab kch hona chahie."
>
> Ye file wahi hai. **Har project ke liye: prereqs â†’ test â†’ run â†’ poke â†’ paid legs.**
> Code padhne ki zaroorat nahi â€” copy-paste commands. Sab commands repo root se diye hain.
> `$` = Git Bash; PowerShell me bhi same chalenge (path separators auto-handle ho jate hain).
>
> **Legend:** ðŸŸ¢ FREE (no key, no network cost) Â· ðŸ”‘ needs `GEMINI_API_KEY` (free-tier quota,
> ~5 req/min) Â· â˜ï¸ needs AWS/real infra = **Rajat's leg** Â· ðŸ³ needs Docker (is machine pe
> fragile â€” AGENTS Â§7)

---

## 0. One-time machine setup (sab projects ke liye)

| Tool | Check | Install |
|---|---|---|
| **uv** (Python projects: narration, evalops, deep-research, lead-enrichment) | `uv --version` | `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| **Java 17+** (ticketing, backend â€” `mvnw` wrapper included, Maven install NOT needed) | `java -version` | Temurin 17 |
| **Node 16+** (ticketing frontend only) | `node -v` | nodejs.org |
| **Docker Desktop** (sirf ticketing infra + narration compose) | `docker ps` | already installed, slow â€” AGENTS Â§7 |

**Keys:** `narration-enrichment/.env` me `GEMINI_API_KEY=...` (gitignored, kabhi commit nahi).
Test suites ko KOI key nahi chahiye â€” sab mocked/zero-network. Key sirf live drills ke liye.

**Fastest confidence check (sab kuch ek saath, ~2 min, ðŸŸ¢):**
```bash
cd narration-enrichment && uv run pytest -q && cd ../evalops && uv run pytest -q \
  && cd ../deep-research && uv run pytest -q && cd ../lead-enrichment && uv run pytest -q \
  && cd ../mcp-hub && uv run pytest -q && cd ../doc-intel && uv run pytest -q
```
Expected: **556 + 60 + 74 + 32 + 33 + 35 passed** (narration/evalops/deep-research/lead/mcp-hub/doc-intel), zero network, zero keys.

---

## 1. `narration-enrichment/` â€” P-I narration platform (FastAPI + Gemini)

**Kya hai:** transaction narration â†’ structured JSON â†’ RAG â†’ chat assistant â†’ async pipeline
â†’ tools â†’ agentic disputes â†’ MCP. Notes: `NARRATION_LAB.html` (cards) + `NARRATION_STUDY.html` (Qs).

```bash
cd narration-enrichment
uv sync --locked                 # ðŸŸ¢ install (fresh clone bhi chalega â€” lock committed)
uv run pytest -q                 # ðŸŸ¢ 556 passed, ~35s, zero network/keys
```

**API chalao (ðŸ”‘ boot ke liye key chahiye â€” .env me GEMINI_API_KEY uncomment karo):**
```bash
uv run uvicorn narration_enrichment.main:app --reload     # http://localhost:8000/docs
python scripts/create_api_key.py --label rajat-laptop     # X-API-Key milegi (auth routes ke liye)
```

**Worker (async ingest drain):** `uv run python -m narration_enrichment.worker`

**Compose (API + worker ek saath, ðŸ³ðŸ”‘):**
```bash
GIT_SHA=$(git rev-parse --short HEAD) docker compose up --build
./smoke.sh                       # ðŸŸ¢ zero-quota wiring check â†’ "SMOKE GREEN"
```

**Poke it:** `DEMO.md` = 5-min click-path (â‰¤4 LLM calls); `postman/` collection (folder names
me FREE/paid marked); `RUNBOOK.md` = 3am triage. Eval runners (ðŸ”‘ quota â€” Rajat's call):
`eval/run_eval.py`, `run_eval_retrieval.py` (default run ðŸŸ¢ BM25-only!), `run_eval_disputes.py`,
`run_eval_faithfulness.py`.

**â˜ï¸ Rajat's legs:** SQS terraform apply (`infra/`), live chaos drill, MCP Claude-Desktop drill.

---

## 2. `evalops/` â€” P-IV eval platform (standalone product)

**Kya hai:** datasets â†’ scorers â†’ fail-closed `gate` â†’ calibrated judges â†’ candidate mining â†’
`compare` stats â†’ static HTML report. Notes: `EVALOPS_LAB.html`. Publish runsheet: `PUBLISH.md`.

```bash
cd evalops
uv run pytest -q                                   # ðŸŸ¢ 60 passed
uv run evalops run examples/smoke_dataset.json --task examples/demo_task.py:classify   # ðŸŸ¢
uv run evalops gate --config examples/gate.json    # ðŸŸ¢ exit 0 = release allowed
uv run evalops history                             # ðŸŸ¢ past runs
uv run evalops report --out report.html            # ðŸŸ¢ open report.html in browser
```
Gate ka fail-closed proof dekhna ho: gate config me threshold 1.0 kar do â†’ exit 1.

**â˜ï¸/ðŸ”‘ Rajat's legs:** PyPI publish (`PUBLISH.md` boxes â€” account, naam `evalops-gate`, `uv publish`).
**CI me ye khud ko gate karta hai** + narration CI isko 3 tarike se chalata hai (incl. `action.yml`).

---

## 3. `deep-research/` â€” P-II multi-agent research worker (CURRENT GOAL FOCUS)

**Kya hai:** context-isolated orchestrator-worker; trail-is-the-memory (SQLite), CAS budgets,
role-scoped tools, crash-safe executor (single-writer resume), earned-citations synthesizer,
critic + conflict surfacing. **P0â€“P7 code-side COMPLETE** (walks 151â€“154, 157â€“160).
Notes: `RESEARCH_LAB.html` (indigo). Design: `P-II_DESIGN.md`.

```bash
cd deep-research
uv sync && uv run pytest -q        # ðŸŸ¢ 74 passed, zero network
uv run research check-providers    # ðŸŸ¢ FREE live drill (search+fetch, no LLM) â†’ "PROVIDERS GREEN"
uv run research list               # ðŸŸ¢ recent runs
uv run research show 1             # ðŸŸ¢ poora trail + sources + cited report (crash markers dikhte hain)
# EvalOps gates (customer #2) â€” report-trust arithmetic golden-gated, ðŸŸ¢:
uv run --project ../evalops evalops gate --config eval/evalops/gate_citations.json
uv run --project ../evalops evalops gate --config eval/evalops/gate_conflicts.json
```

**End-to-end live run (ðŸ”‘ GEMINI_API_KEY â€” env / deep-research/.env / ../narration-enrichment/.env):**
```bash
uv run research ask "why did the 2024 CrowdStrike outage spread so fast?"
uv run research resume 1 --steal   # crash ke baad uthao (explicit takeover, by design)
```
**ðŸ”‘ Rajat's legs:** pehla live `ask` + judge-graded quality labels.

---

## 3b. mcp-hub â€” MCP Integration Hub (P-III)

**Kya hai:** ek governed MCP door, N backends (ticketing/evalops/web) â€” per-key auth (hashed),
per-key token buckets, per-call audit, structural tool-poisoning defense. Read-only v1.
P0 design + P1 skeleton shipped (walks 162â€“163). Notes: `HUB_LAB.html`. Design: `P-III_DESIGN.md`.

```bash
cd mcp-hub
uv sync && uv run pytest -q         # ðŸŸ¢ 33 passed, zero network (fixture backends)
uv run hub menu                     # ðŸŸ¢ FREE: registry-rendered tool menu (JSON schemas)
uv run hub keys create --label me   # ðŸŸ¢ mint a key (raw ONCE dikhta hai)
uv run hub audit                    # ðŸŸ¢ FREE: per-call audit tail
MCP_HUB_KEY=<raw> uv run hub serve  # ðŸŸ¢ stdio MCP server (Claude Desktop isko point karega)
uv run hub check-backends           # ðŸŸ¢ FREE: live Java stack ki actuator health (exit 1 = down)
# ðŸ³ live ticketing ke saath (pehle HOW_TO_RUN Â§5 se stack chalao):
HUB_BACKENDS=live MCP_HUB_KEY=<raw> uv run hub serve
```
**Default backends fixtures hain** (cold serve ko running services nahi chahiye);
`HUB_BACKENDS=live` real ticketing stack wire karta hai â€” same Protocols, callers unchanged.
**â˜ï¸ Rajat's legs (P7):** Claude-Desktop connect drill + live Java-stack drill.

---

## 3c. `doc-intel/` â€” Document Intelligence Pipeline (P-V, walks 169â€“170)

```bash
cd doc-intel
uv sync                                    # ðŸŸ¢ one-time
uv run pytest -q                           # ðŸŸ¢ 23 tests, zero network â€” sab green hone chahiye
uv run docintel ingest sample.pdf          # ðŸŸ¢ FREE: checksum-idempotent; same file dobara = DUP same id
uv run docintel parse 1                    # ðŸŸ¢ FREE: pypdf text-layer ladder; scan = PARSE_FAILED "NoTextLayer" (exit 1, honest)
uv run docintel list                       # ðŸŸ¢ FREE: newest first
uv run docintel show 1                     # ðŸŸ¢ FREE: status + parse_route + fields
```

- DB: `docintel.db` (gitignored) ya `--db sqlite:///path.db` ya `DOCINTEL_DATABASE_URL`.
- Abhi P2 tak: parse ke baad row `PARSED` pe rehti hai â€” extract (P3) / review (P5)
  aane pe ye section usi walk update hoga.
- Notes: `doc-intel/DOCINTEL_LAB.html` + design `doc-intel/P-V_DESIGN.md`.
- â˜ï¸ Priced legs abhi ZERO â€” Gemini extraction P7 pe aayegi ([Rajat]).

## 4. `lead-enrichment/` â€” sales-lead enrichment (YT project ka free rebuild, walk 155)

**Kya hai:** CSV leads â†’ keyless search ladder (DDG lite â†’ Google News RSS) â†’ urllib fetch â†’
Gemini structured scoring (ICP 1-10, tier, cold email) â†’ CSV out. Notes: `LEAD_LAB.html`.

```bash
cd lead-enrichment
uv sync && uv run pytest -q          # ðŸŸ¢ 32 passed, zero network
uv run leads --check-providers       # ðŸŸ¢ LIVE search+fetch drill (no LLM) â†’ "PROVIDERS GREEN"
```

**Full live run (ðŸ”‘ â€” .env me GEMINI_API_KEY chahiye; ../narration-enrichment/.env bhi padh leta hai):**
```bash
uv run leads --csv sample_leads.csv --limit 1    # output: sample_leads.enriched.csv
uv run leads --company "Linear" --website https://linear.app    # single lead, JSON print
```

---

## 5. `ticketing-platform/` â€” Track C microservices (Java/Spring Boot)

**Kya hai:** inventory + booking + payment + notification; saga, outbox, Redis guards, webhooks.
Notes: `SEAT_LOCK / SAGA_LAB / PAYMENT_LAB / WEEK4_CLOUD / REDIS_LAB / ARCHITECTURE.html` +
`RUNBOOK.md` (on-call triage).

**Tests (ðŸŸ¢ Docker-free slice â€” wahi jo CI chalata hai):**
```bash
cd ticketing-platform/payment-service && ./mvnw test          # 41 tests
cd ../notification-service && ./mvnw test                     # 5 tests
cd ../booking-service && ./mvnw test -Dtest='OutboxEventTest,OutboxServiceTest,OutboxPublisherTest,BookingRecoveryServiceTest'   # 16 tests
```
(inventory + baki booking tests Testcontainers/Docker mangte hain â€” `./mvnw test-compile` ðŸŸ¢.)

**Poora stack chalao (ðŸ³ â€” AGENTS Â§7 pattern: infra Docker me, services host pe):**
```bash
cd ticketing-platform
docker compose up -d postgres redis
# 4 terminals (ya background me):
(cd inventory-service && ./mvnw spring-boot:run)      # :8081
(cd booking-service && ./mvnw spring-boot:run)        # :8082
(cd payment-service && ./mvnw spring-boot:run)        # :8083
(cd notification-service && ./mvnw spring-boot:run)   # :8084
```

**Poke it:** `postman/` collection (saga flow auto-chains ids; 429 drill; signed-webhook request
HMAC khud compute karta hai) Â· **frontend:** `cd frontend && npm install && npm run dev`
(TicketDesk UI â€” seat grid, saga timeline, âš¡ flash-sale drill) Â· Redis drills: `REDIS_LAB.html`
me copy-paste transcripts.

**â˜ï¸ Rajat's legs:** Week-4 terraform (`infra/terraform/` â€” init/validate/plan/apply).

---

## 6. `backend/` â€” Track A Java baseline (reference)

UFC/betting Spring Boot app â€” reference architecture (RFC-7807, correlation IDs). Mostly complete,
rarely touched. `cd backend && ./mvnw test`.

---

## 7. Not-runnable folders (padhne ke liye)

- `interview-prep/` â€” FDE/GENAI/HLD/LLD + `dsa/` (DSA files runnable hain: `javac X.java && java -ea X`)
- `anthropic-course/` â€” course concepts; `concepts/*.py` runnable (ðŸ”‘ dono keys .env me)
- `GOAL.md` / `AGENTS.md` / `JARVIS_CHAIN.md` / `FILE_GUIDE.md` â€” bootstrap/state

---

## 8. CI â€” push pe kya-kya chalta hai (sab ðŸŸ¢ zero-secret)

| Workflow | Kab | Kya |
|---|---|---|
| `ci-narration.yml` | `narration-enrichment/**` | uv sync --locked + 556 tests + 3Ã— EvalOps gates (ek `action.yml` ke through) |
| `ci-ticketing.yml` | `ticketing-platform/**` | payment 41 + notification 5 + booking subset 16 + test-compile |
| `ci-evalops.yml` | `evalops/**` | 60 tests + self-gate + report artifact + `uv build` |
| `ci-deep-research.yml` | `deep-research/**` + `evalops/**` | locked sync + 74 tests + 2 EvalOps gates (customer #2) |
| `ci-mcp-hub.yml` | `mcp-hub/**` + `evalops/**` | locked sync + 33 tests + 2 EvalOps gates (customer #3) |
| `ci-doc-intel.yml` | `doc-intel/**` | locked sync + 35 tests (P-V; EvalOps gates P6 pe judenge) |
| `ci-lead-enrichment.yml` | `lead-enrichment/**` | locked sync + 32 tests |

**Rule (AGENTS Â§3-16a):** jo bhi walk naya runnable surface add kare, usi walk ye file update hogi.
Stale runsheet = not done.
