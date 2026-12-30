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
  && cd ../deep-research && uv run pytest -q && cd ../lead-enrichment && uv run pytest -q
```
Expected: **556 + 60 + 35 + 32 passed**, zero network, zero keys.

---

## 1. `narration-enrichment/` — P-I narration platform (FastAPI + Gemini)

**Kya hai:** transaction narration → structured JSON → RAG → chat assistant → async pipeline
→ tools → agentic disputes → MCP. Notes: `NARRATION_LAB.html` (cards) + `NARRATION_STUDY.html` (Qs).

```bash
cd narration-enrichment
uv sync --locked                 # 🟢 install (fresh clone bhi chalega — lock committed)
uv run pytest -q                 # 🟢 556 passed, ~35s, zero network/keys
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

**Poke it:** `DEMO.md` = 5-min click-path (≤4 LLM calls); `postman/` collection (folder names
me FREE/paid marked); `RUNBOOK.md` = 3am triage. Eval runners (🔑 quota — Rajat's call):
`eval/run_eval.py`, `run_eval_retrieval.py` (default run 🟢 BM25-only!), `run_eval_disputes.py`,
`run_eval_faithfulness.py`.

**☁️ Rajat's legs:** SQS terraform apply (`infra/`), live chaos drill, MCP Claude-Desktop drill.

---

## 2. `evalops/` — P-IV eval platform (standalone product)

**Kya hai:** datasets → scorers → fail-closed `gate` → calibrated judges → candidate mining →
`compare` stats → static HTML report. Notes: `EVALOPS_LAB.html`. Publish runsheet: `PUBLISH.md`.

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
role-scoped tools, deterministic fallback planner. P0–P3 shipped (walks 151–154).
Notes: `RESEARCH_LAB.html` (indigo). Design: `P-II_DESIGN.md`.

```bash
cd deep-research
uv run pytest -q          # 🟢 35 passed, zero network
uv run research --help    # CLI stub (P7 me poora hoga)
```
**Abhi runnable kya hai:** sirf tests + CLI stub — executor (P4) ke baad end-to-end run aayega.
**🔑 Rajat's legs (P7 pe):** live search API key + LLM quota + judge labels.

---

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
| `ci-narration.yml` | `narration-enrichment/**` | uv sync --locked + 556 tests + 3× EvalOps gates (ek `action.yml` ke through) |
| `ci-ticketing.yml` | `ticketing-platform/**` | payment 41 + notification 5 + booking subset 16 + test-compile |
| `ci-evalops.yml` | `evalops/**` | 60 tests + self-gate + report artifact + `uv build` |
| `ci-deep-research.yml` | `deep-research/**` | locked sync + 35 tests |
| `ci-lead-enrichment.yml` | `lead-enrichment/**` | locked sync + 32 tests |

**Rule (AGENTS §3-16a):** jo bhi walk naya runnable surface add kare, usi walk ye file update hogi.
Stale runsheet = not done.
