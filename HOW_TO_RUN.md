# HOW_TO_RUN.md — har project ko chalane/test karne ka master runsheet

> **Kyu (Rajat, 2026-12-30 / AGENTS §3-16):** "maan le mai ek project dkh rha jo tu self walk
> kra usme bhut kch kr chukka ho — to mje pta ho ki mai kaise test kru, kya run steps,
> commands, sab kch hona chahie."
>
> Ye file wahi hai. **Har project ke liye: prereqs → test → run → poke → paid legs.**
> Code padhne ki zaroorat nahi — copy-paste commands. Sab commands repo root se diye hain.
> `$` = Git Bash; PowerShell me bhi same chalenge (path separators auto-handle ho jate hain).
>
> **Legend:** 🟢 FREE (no key, no network cost) · 🔑 needs `GEMINI_API_KEY` (free-tier quota,
> ~5 req/min) · ☁️ needs AWS/real infra = **Rajat's leg** · 🐳 needs Docker (is machine pe
> fragile — AGENTS §7)

---

## 0. One-time machine setup (sab projects ke liye)

| Tool | Check | Install |
|---|---|---|
| **uv** (Python projects: narration, evalops, deep-research, lead-enrichment) | `uv --version` | `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| **Java 17+** (ticketing, backend — `mvnw` wrapper included, Maven install NOT needed) | `java -version` | Temurin 17 |
| **Node 16+** (ticketing frontend only) | `node -v` | nodejs.org |
| **Docker Desktop** (sirf ticketing infra + narration compose) | `docker ps` | already installed, slow — AGENTS §7 |

**Keys:** `narration-enrichment/.env` me `GEMINI_API_KEY=...` (gitignored, kabhi commit nahi).
Test suites ko KOI key nahi chahiye — sab mocked/zero-network. Key sirf live drills ke liye.

**Fastest confidence check (sab kuch ek saath, ~2 min, 🟢):**
```bash
cd narration-enrichment && uv run pytest -q && cd ../evalops && uv run pytest -q \
  && cd ../deep-research && uv run pytest -q && cd ../lead-enrichment && uv run pytest -q \
  && cd ../mcp-hub && uv run pytest -q && cd ../doc-intel && uv run pytest -q
```
Expected: **557 + 60 + 81 + 32 + 36 + 63 passed** (narration/evalops/deep-research/lead/mcp-hub/doc-intel), zero network, zero keys.

---

## 1. `narration-enrichment/` — P-I narration platform (FastAPI + Gemini)

**Kya hai:** transaction narration → structured JSON → RAG → chat assistant → async pipeline
→ tools → agentic disputes → MCP. Notes: `NARRATION_LAB.html` (cards) + `NARRATION_STUDY.html` (Qs).

```bash
cd narration-enrichment
uv sync --locked                 # 🟢 install (fresh clone bhi chalega — lock committed)
uv run pytest -q                 # 🟢 557 passed, ~35s, zero network/keys
```

**API chalao (🔑 boot ke liye key chahiye — .env me GEMINI_API_KEY uncomment karo):**
```bash
uv run uvicorn narration_enrichment.main:app --reload     # http://localhost:8000/docs
python scripts/create_api_key.py --label rajat-laptop     # X-API-Key milegi (auth routes ke liye)
```

**Worker (async ingest drain):** `uv run python -m narration_enrichment.worker`

**Compose (API + worker ek saath, 🐳🔑):**
```bash
GIT_SHA=$(git rev-parse --short HEAD) docker compose up --build
./smoke.sh                       # 🟢 zero-quota wiring check → "SMOKE GREEN"
```

**Poke it:** browser me <http://127.0.0.1:8000/ui> (🟢 walk 195 — thin console, FREE/PRICED badges); `DEMO.md` = 5-min click-path (≤4 LLM calls); `postman/` collection (folder names
me FREE/paid marked); `RUNBOOK.md` = 3am triage. Eval runners (🔑 quota — Rajat's call):
`eval/run_eval.py`, `run_eval_retrieval.py` (default run 🟢 BM25-only!), `run_eval_disputes.py`,
`run_eval_faithfulness.py`. Load shape (🟢 walk 194): boot API with placeholder key → `uv run python eval/run_loadtest.py` — measured p50/p99 on free surfaces + the 401 refusal drill (numbers in README §Load shape).

**☁️ Rajat's legs:** SQS terraform apply (`infra/`), live chaos drill, MCP Claude-Desktop drill.

---

## 2. `evalops/` — P-IV eval platform (standalone product)

**Kya hai:** datasets → scorers → fail-closed `gate` → calibrated judges → candidate mining →
`compare` stats → static HTML report. Notes: `EVALOPS_LAB.html`. Publish runsheet: `PUBLISH.md`. Gate-red triage: `RUNBOOK.md` (walk 196).

```bash
cd evalops
uv run pytest -q                                   # 🟢 60 passed
uv run evalops run examples/smoke_dataset.json --task examples/demo_task.py:classify   # 🟢
uv run evalops gate --config examples/gate.json    # 🟢 exit 0 = release allowed
uv run evalops history                             # 🟢 past runs
uv run evalops report --out report.html            # 🟢 open report.html in browser
```
Gate ka fail-closed proof dekhna ho: gate config me threshold 1.0 kar do → exit 1.

**☁️/🔑 Rajat's legs:** PyPI publish (`PUBLISH.md` boxes — account, naam `evalops-gate`, `uv publish`).
**CI me ye khud ko gate karta hai** + narration CI isko 3 tarike se chalata hai (incl. `action.yml`).

---

## 3. `deep-research/` — P-II multi-agent research worker (CURRENT GOAL FOCUS)

**Kya hai:** context-isolated orchestrator-worker; trail-is-the-memory (SQLite), CAS budgets,
role-scoped tools, crash-safe executor (single-writer resume), earned-citations synthesizer,
critic + conflict surfacing. **P0–P7 code-side COMPLETE** (walks 151–154, 157–160).
Notes: `RESEARCH_LAB.html` (indigo). Design: `P-II_DESIGN.md`.

```bash
cd deep-research
uv sync && uv run pytest -q        # 🟢 81 passed, zero network
uv run research check-providers    # 🟢 FREE live drill (search+fetch, no LLM) → "PROVIDERS GREEN"
uv run research list               # 🟢 recent runs
uv run research show 1             # 🟢 poora trail + sources + cited report (crash markers dikhte hain)
uv run research grade --gate       # 🟢 walk 193: trajectory eval — har stored trail code-graded (structural FAIL = exit 1)
# EvalOps gates (customer #2) — report-trust arithmetic golden-gated, 🟢:
uv run --project ../evalops evalops gate --config eval/evalops/gate_citations.json
uv run --project ../evalops evalops gate --config eval/evalops/gate_conflicts.json
```

**End-to-end live run (🔑 GEMINI_API_KEY — env / deep-research/.env / ../narration-enrichment/.env):**
```bash
uv run research ask "why did the 2024 CrowdStrike outage spread so fast?"
uv run research resume 1 --steal   # crash ke baad uthao (explicit takeover, by design)
```
**🔑 Rajat's legs:** pehla live `ask` + judge-graded quality labels.

---

## 3b. mcp-hub — MCP Integration Hub (P-III)

**Kya hai:** ek governed MCP door, N backends (ticketing/evalops/web) — per-key auth (hashed),
per-key token buckets, per-call audit, structural tool-poisoning defense. Read-only v1.
P0 design + P1 skeleton shipped (walks 162–163). Notes: `HUB_LAB.html`. Design: `P-III_DESIGN.md`.

```bash
cd mcp-hub
uv sync && uv run pytest -q         # 🟢 36 passed, zero network (fixture backends)
uv run hub menu                     # 🟢 FREE: registry-rendered tool menu (JSON schemas)
uv run hub keys create --label me   # 🟢 mint a key (raw ONCE dikhta hai)
uv run hub audit                    # 🟢 FREE: per-call audit tail
MCP_HUB_KEY=<raw> uv run hub serve  # 🟢 stdio MCP server (Claude Desktop isko point karega)
uv run hub check-backends           # 🟢 FREE: live Java stack ki actuator health (exit 1 = down)
# 🐳 live ticketing ke saath (pehle HOW_TO_RUN §5 se stack chalao):
HUB_BACKENDS=live MCP_HUB_KEY=<raw> uv run hub serve
```
**Default backends fixtures hain** (cold serve ko running services nahi chahiye);
`HUB_BACKENDS=live` real ticketing stack wire karta hai — same Protocols, callers unchanged.
**☁️ Rajat's legs (P7):** Claude-Desktop connect drill + live Java-stack drill.

---

## 3c. `doc-intel/` — Document Intelligence Pipeline (P-V, walks 169–170)

```bash
cd doc-intel
uv sync                                    # 🟢 one-time
uv run pytest -q                           # 🟢 63 tests, zero network — sab green hone chahiye
uv run docintel ingest sample.pdf          # 🟢 FREE: checksum-idempotent; same file dobara = DUP same id
uv run docintel parse 1                    # 🟢 FREE: pypdf text-layer ladder; scan = PARSE_FAILED (exit 1, honest)
uv run docintel list                       # 🟢 FREE: newest first
uv run docintel show 1                     # 🟢 FREE: status + parse_route + fields
uv run docintel report -o review.html      # 🟢 FREE: review queue + auto-approve rate (escaped HTML)
uv run docintel review correct 1 total 165.00  # 🟢 FREE: field fix + golden candidate mined
uv run docintel review approve 1           # 🟢 FREE: IN_REVIEW -> APPROVED (audited)
uv run docintel candidates                 # 🟢 FREE: corrections se mined goldens
```

- DB: `docintel.db` (gitignored) ya `--db sqlite:///path.db` ya `DOCINTEL_DATABASE_URL`.
- P5 tak code-side done: extract/route library se chalte hain (live Gemini extractor = P7 [Rajat]); review/report CLI upar hai.
- Notes: `doc-intel/DOCINTEL_LAB.html` + design `doc-intel/P-V_DESIGN.md`.
- ☁️ **Priced leg (ekmatra):** `uv run docintel extract <id> --fields vendor,total,date` — 1 LLM call, GEMINI_API_KEY chahiye ([Rajat] ka P7 drill; poori runsheet doc-intel/README me).
- `uv run docintel route <id> --spec total:0.8` 🟢 FREE — extract ke baad floors+rules.

## 4. `lead-enrichment/` — sales-lead enrichment (YT project ka free rebuild, walk 155)

**Kya hai:** CSV leads → keyless search ladder (DDG lite → Google News RSS) → urllib fetch →
Gemini structured scoring (ICP 1-10, tier, cold email) → CSV out. Notes: `LEAD_LAB.html`.

```bash
cd lead-enrichment
uv sync && uv run pytest -q          # 🟢 32 passed, zero network
uv run leads --check-providers       # 🟢 LIVE search+fetch drill (no LLM) → "PROVIDERS GREEN"
```

**Full live run (🔑 — .env me GEMINI_API_KEY chahiye; ../narration-enrichment/.env bhi padh leta hai):**
```bash
uv run leads --csv sample_leads.csv --limit 1    # output: sample_leads.enriched.csv
uv run leads --company "Linear" --website https://linear.app    # single lead, JSON print
```

---

## 5. `ticketing-platform/` — Track C microservices (Java/Spring Boot)

**Kya hai:** inventory + booking + payment + notification; saga, outbox, Redis guards, webhooks.
Notes: `SEAT_LOCK / SAGA_LAB / PAYMENT_LAB / WEEK4_CLOUD / REDIS_LAB / ARCHITECTURE.html` +
`RUNBOOK.md` (on-call triage).

**Tests (🟢 Docker-free slice — wahi jo CI chalata hai):**
```bash
cd ticketing-platform/payment-service && ./mvnw test          # 41 tests
cd ../notification-service && ./mvnw test                     # 5 tests
cd ../booking-service && ./mvnw test -Dtest='OutboxEventTest,OutboxServiceTest,OutboxPublisherTest,BookingRecoveryServiceTest'   # 16 tests
```
(inventory + baki booking tests Testcontainers/Docker mangte hain — `./mvnw test-compile` 🟢.)

**Poora stack chalao (🐳 — AGENTS §7 pattern: infra Docker me, services host pe):**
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
HMAC khud compute karta hai) · **frontend:** `cd frontend && npm install && npm run dev`
(TicketDesk UI — seat grid, saga timeline, ⚡ flash-sale drill) · Redis drills: `REDIS_LAB.html`
me copy-paste transcripts.

**☁️ Rajat's legs:** Week-4 terraform (`infra/terraform/` — init/validate/plan/apply).

---

## 6. `backend/` — Track A Java baseline (reference)

UFC/betting Spring Boot app — reference architecture (RFC-7807, correlation IDs). Mostly complete,
rarely touched. `cd backend && ./mvnw test`.

---

## 7. Not-runnable folders (padhne ke liye)

- `interview-prep/` — FDE/GENAI/HLD/LLD + `dsa/` (DSA files runnable hain: `javac X.java && java -ea X`)
- `anthropic-course/` — course concepts; `concepts/*.py` runnable (🔑 dono keys .env me)
- `GOAL.md` / `AGENTS.md` / `JARVIS_CHAIN.md` / `FILE_GUIDE.md` — bootstrap/state

---

## 8. CI — push pe kya-kya chalta hai (sab 🟢 zero-secret)

| Workflow | Kab | Kya |
|---|---|---|
| `ci-narration.yml` | `narration-enrichment/**` | uv sync --locked + 557 tests + 3× EvalOps gates (ek `action.yml` ke through) |
| `ci-ticketing.yml` | `ticketing-platform/**` | payment 41 + notification 5 + booking subset 16 + test-compile |
| `ci-evalops.yml` | `evalops/**` | 60 tests + self-gate + report artifact + `uv build` |
| `ci-deep-research.yml` | `deep-research/**` + `evalops/**` | locked sync + 81 tests + 2 EvalOps gates (customer #2) |
| `ci-mcp-hub.yml` | `mcp-hub/**` + `evalops/**` | locked sync + 36 tests + 2 EvalOps gates (customer #3) |
| `ci-doc-intel.yml` | `doc-intel/**` + `evalops/**` | locked sync + 63 tests + 2 EvalOps gates (customer #4) |
| `ci-lead-enrichment.yml` | `lead-enrichment/**` | locked sync + 32 tests |

**Rule (AGENTS §3-16a):** jo bhi walk naya runnable surface add kare, usi walk ye file update hogi.
Stale runsheet = not done.
