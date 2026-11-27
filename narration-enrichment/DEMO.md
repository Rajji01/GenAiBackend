# DEMO.md — the 5-minute customer demo script

**Who this is for:** the FDE (or Rajat in an interview) standing in front of a customer with a
laptop. Every command below hits a SHIPPED endpoint — there is no slideware step. The script is
ordered so the cheapest "wow" lands first and the LLM-quota-burning steps are few and late.
(`interview-prep/FDE.md` carries the framing; `RUNBOOK.md` is the "if it breaks in the room" net.)

---

## Setup (before the meeting, ~2 minutes)

```bash
cd narration-enrichment
# .env needs GEMINI_API_KEY (free tier is enough for this script: it spends ≤4 LLM calls)
uv sync
uv run uvicorn narration_enrichment.main:app      # http://127.0.0.1:8000
python scripts/create_api_key.py --label demo     # copy the printed key → $KEY below
```

Dry-run the whole script once beforehand — it also pre-warms the corpus the insights steps read.
**Quota honesty:** free Gemini = 5 calls/min; the script is built to fit, but if the room goes
off-script, the 429 + Retry-After you'll hit is itself a demo (step 7).

---

## The click-path (talk track in *italics*)

**0:00 — It's alive, and it's observable.** *"Before any AI: health and what the system knows."*
```bash
curl -s localhost:8000/health
curl -s localhost:8000/health/ready
curl -s localhost:8000/stats
```
Point at: honest `null` (not fake 0.0) on empty aggregates; `/health` vs `/health/ready` =
liveness vs readiness — *"your load balancer gets a real DB probe, and the LLM is deliberately
NOT in it (a provider blip degrades requests, it doesn't evict instances)."* If they run ops:
`GET /ops/version` (auth) shows the exact build sha + uptime — *"you'll never debug code that
isn't running."*

**0:30 — The core trick: mess in, structure out.** *"This is a real UPI narration, with real PII."*
```bash
curl -s -X POST localhost:8000/enrich -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-1' \
  -d '{"narration": "PAID TO SWIGGY*ORDER 9876543210@ybl UPI REF 428811"}'
```
Point at: structured JSON (merchant/category/confidence) — and that the stored/logged text has the
VPA **redacted** (`pii.py` runs before the LLM, the embedding, the cache key, the row). *"Your
customers' identifiers never reach the third-party model."* (1 LLM call.)

**1:30 — Retries are free, twice over.** *"Your gateway times out and retries — what does that cost?"*
```bash
# exact same command again → instant, X-Idempotent-Replay header, zero LLM spend
curl -si -X POST localhost:8000/enrich -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-1' \
  -d '{"narration": "PAID TO SWIGGY*ORDER 9876543210@ybl UPI REF 428811"}' | head -20
# near-identical text, NEW key → semantic cache hit, still zero LLM spend
curl -s -X POST localhost:8000/enrich -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-2' \
  -d '{"narration": "PAID TO SWIGGY*ORDER 9876543211@ybl UPI REF 428902"}'
curl -s localhost:8000/ops/cache -H "X-API-Key: $KEY"
```
Point at: the hit-rate counter just moved. *"Statement data is repetitive — the second Swiggy line
is free. That's the cost model, measured, not promised."*

**2:30 — The zero-LLM wow: insights.** *(Needs history — the dry-run seeded some; a customer demo
runs on a slice of THEIR data ingested beforehand.)*
```bash
curl -s "localhost:8000/insights/recurring" -H "X-API-Key: $KEY"
curl -s "localhost:8000/insights/stopped"  -H "X-API-Key: $KEY"
curl -s "localhost:8000/insights/new"      -H "X-API-Key: $KEY"   # walk 44
```
Point at: `likely_subscription`, the stopped feed's `overdue_ratio`, and the new feed's day-one
guard. *"The room's favorites: the charge that silently STOPPED, and the payee you've NEVER paid
before — pure DB reads, zero AI spend, from data you already have. And note what the new-payee
feed does on an empty account: it says 'still learning' instead of crying wolf — alert design is
false-positive design."*

**3:30 — Your agent can plug in (and can't hurt us).** *"You're building a copilot? Point it here."*
```bash
curl -s -X POST localhost:8000/mcp -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
curl -s -X POST localhost:8000/mcp -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"delete_everything","arguments":{}}}'
```
Point at: discovery lists ONLY read-only tools; the hostile call comes back as a polite tool-error
naming the real menu — *"the dangerous thing is structurally absent, not forbidden by a prompt."*

**4:30 — And here's the bill.** 
```bash
curl -s localhost:8000/ops/llm -H "X-API-Key: $KEY"
```
Point at: per-surface calls + real tokens + estimated spend — *"every number in the cost
conversation comes from this endpoint, from YOUR pilot traffic."* Close.

---

## If the room asks for more (each costs quota — judge the moment)
- **Grounded chat with earned citations:** `POST /chat/session` → `POST /chat/{id}/message` —
  the citation list is overwritten from ground truth in code; the model cannot invent one.
- **The honesty beat — ask it something you KNOW isn't covered (walks 134+138):** invite the
  skeptic to ask the assistant an off-corpus question. The reply says "I don't have that
  information" AND carries `retrieval_confidence: "empty"` on the wire — *"the system knows
  where its knowledge ends, and admits it in the response, not just the prose."* Then the
  follow-through that sells: `GET /ops/gaps` (FREE) shows that exact question sitting in the
  knowledge-gap feed — *"your unanswered questions become our corpus backlog automatically;
  this is how it gets smarter next month, and you can audit that list any day."* One LLM call
  for the question; the gap feed is a pure read.
- **…streamed (walk 42):** the same question via `curl -N POST /chat/{id}/stream` — the room
  WATCHES retrieval → thinking → tool → final arrive as events. *"We stream the work, not raw
  tokens — the answer is validated and its citations earned before you see it."*
- **The dispute agent + the human gate:** create + `/run` a dispute, then show that only a human
  `/approve` moves it — the agent literally has no approve action to emit.
- **Async ingestion:** `POST /policies/ingest-async` → `GET /jobs/{id}` → `GET /ops/ingest` —
  and if a doc poisons, `POST /jobs/{id}/retry` un-parks it live (walk 35).
- **For their SRE in the room (walk 47):** `curl /metrics -H "X-API-Key: $KEY"` — Prometheus
  exposition, zero DB per scrape; *"your existing Grafana eats this as-is."*
- **"How would you upgrade the model under us?" (walks 121–123, FREE):** `GET /ops/shadow` — the
  candidate runs on real traffic post-response, never served; this screen's agreement rate IS the
  go/no-go. Then `GET /ops/drift` — PSI over the live category mix, zero labels, zero quota;
  *"we see your traffic move before anyone files a ticket."* Both are reads — no LLM spend.

## If it breaks in the room
- 429 with Retry-After = the free-tier window doing its job — SAY that, wait it out on the
  insights/MCP steps (they don't touch the LLM).
- 503 + circuit-open = upstream down; show `/health` still green and `/ops/llm` recording the
  failures — *"this is what degrade-not-die looks like"* — then pivot to the zero-LLM steps.
- Anything else: `RUNBOOK.md`, first-5-minutes table. The demo failing INTO its own ops story
  is a better demo than the happy path.
