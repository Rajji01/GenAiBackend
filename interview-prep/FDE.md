# FDE.md — Forward Deployed Engineer prep

**Pillar 1 of 4.** Grows each self-walk. See [`README.md`](README.md) for the dual mandate.

---

## What an FDE actually is (so prep aims right)

Forward Deployed Engineer (Palantir-origin; now OpenAI / Anthropic / most AI startups).
Core loop: **embed with a customer → understand their messy domain → deploy the platform
on their real data → bridge product/eng/customer.** Interviewers test:

1. **Systems + practical coding** (not always hard DSA — solid, fast, correct).
2. **Product + customer sense** — "the customer actually needs X, not the Y they asked for."
3. **Ambiguity + data wrangling** — real data is dirty, under-specified, huge.
4. **Communication / demo** — can you explain a trade-off to a non-engineer and show it working?

**Why Rajat's narration platform is a strong FDE story:** it's not a toy chatbot — it's a
transaction-enrichment + policy-RAG + agentic-dispute platform with eval gates, async
ingestion, circuit breakers, idempotency, and observability. That is *exactly* the shape of
"a platform you deploy at a customer." The FDE pitch writes itself: **"here's how I'd stand
this up for a fintech customer."**

---

## The anchor scenario (the one to rehearse cold)

> **"A mid-size fintech wants transaction enrichment + a dispute-handling assistant on their
> own statement data and their own policy PDFs. Deploy our platform for them."**

Walk it as an FDE would, in this order (each maps to real code already built):

1. **Ingest their mess.** Their statements aren't my clean DTOs — wrong currencies, missing
   merchant fields, 10× volume, PDF scans. → P4 async pipeline (API returns 202 + job row;
   worker does the heavy embed/LLM), 3-layer idempotency so a retried upload never double-charges
   effort, DLQ for poison rows. *FDE point: the customer's data decides the architecture, not mine.*
2. **Their policies, their citations.** Their refund/chargeback PDFs → P2 policy RAG, chunk +
   embed, **earned citations** (the LLM physically cannot cite a policy that wasn't retrieved).
   *FDE point: in fintech, an un-grounded answer is a compliance incident, not a bad UX.*
3. **The assistant + the agent.** Grounded chat (P3) + tool-calling (P5, read-only whitelist —
   no tool sums money) + agentic dispute workflow (P6) with a **structural human gate** (the agent
   cannot approve a refund; proven 3 ways incl. an AST tripwire). *FDE point: "the agent can't do
   the dangerous thing" is the first question a fintech asks.*
4. **Prove it before go-live.** LLM-as-judge eval + fail-closed threshold gate (P6) → deploy is
   *gated* on eval pass-rate. *FDE point: this is how you earn the customer's trust to ship.*
5. **Operate it.** Correlation IDs, `/stats`, `/ops/ingest`, `/ops/llm` (token spend + budget
   shout), circuit breaker, load shedding. *FDE point: when it breaks at their 3am, here's the
   dashboard and the runbook.*
6. **Their ceilings.** Cost (token budget telemetry), latency (sync path hardened, async for heavy),
   availability (hybrid retrieval survives an embed outage; fallback model chain). *FDE point:
   every customer has a cost ceiling and an SLA — name them, design to them.*

**Rehearse:** be able to give this as a 3-minute pitch AND a 30-minute deep-dive.

---

## FDE scenario bank (grows each walk)

| # | Scenario | Maps to | Status |
|---|---|---|---|
| S1 | Deploy enrichment+dispute platform for a fintech (the anchor, above) | P2/P3/P4/P5/P6 | drafted 2026-10-25 |
| **S2** | **Customer's data is 10× dirtier than demo — how do you not lose rows?** | intake walks 1/2 + `pii.py` + P4 pipeline + `/jobs/{id}/retry` (walk 35) | **drafted 2026-11-14** ↓ |
| **S3** | **"The customer wants their OWN AI agent (Claude Desktop / a copilot they're building) to query our platform — not use our UI."** | MCP arc (§3H) | **drafted 2026-11-03** ↓ |
| **S4** | **"You put a queue between the customer's services — now THEY have to operate it at 3am."** | Redis Streams EventBus (ticketing walks 20+24) | **drafted 2026-11-08** ↓ |
| **S5** | **"A second customer wants it — what changes?"** | config seams + the tenancy honesty | **drafted 2026-11-15** ↓ |
| **S14** | **"Move the customer to a newer/cheaper model — without anyone noticing if it's worse."** | shadow.py + `/ops/shadow` (walk 121) + model_router + judges | **drafted 2026-11-27 (cloud-port)** ↓ |
| _…_ | _next walk adds one_ | | |

### S2 — "their data is 10× dirtier than the demo" (the no-lost-rows scenario)

> *Week 2 of the embed. The customer's real statement export lands: whitespace-shelled UPI
> strings, duplicated lines, 2MB "narrations" that are actually pasted PDFs, card numbers in
> plain text, and a batch upload that times out and gets re-sent three times. Their question:
> "did we lose anything?" Your answer has to be NO — with receipts.*

The FDE answer is a **ladder of custody** — at every rung, a row is either honestly refused
(the caller is told, nothing half-exists) or durably owned (a state machine knows about it).
There is no third state. Anchored rung-by-rung to shipped code:

1. **Refuse at the door, before any spend.** Whitespace/control-char shells are normalized
   then 422'd; oversized items die per-item in a batch without poisoning their neighbors;
   N duplicate lines in one batch = 1 LLM call with the result replicated (`batch_dedup
   saved_calls=` is the receipt). *(walks 1+2, `normalize_narration` + the shared min/max
   constants both doors read.)* An honest refusal is not a lost row — the caller got told.
2. **Mask before anything downstream sees it.** `pii.redact()` runs before the LLM, the
   embedding, the cache key, the row, the logs — dirty data at a fintech includes data you're
   not allowed to HOLD, and "we never stored it" beats "we deleted it."
3. **Accepted = durable, immediately.** The async door's 202 means a committed job row —
   the queue message is a hint, not the truth; a queue outage delays, never loses (the sweep
   re-sends). The timed-out-and-resent upload costs ONE unit of work: checksum dedup at
   intake, CAS claim at the worker, idempotency keys on the sync door — three layers, each
   catching what the previous one can't see.
4. **Failure is a STATE, not an exception.** Transient failures (429/503/timeouts) burn a
   bounded retry budget as FAILED; everything else — and budget exhaustion — parks as DEAD
   with the real error string on the row. DEAD is a shelf, not a shredder: `GET /ops/ingest`
   shows the count, `GET /jobs/{id}` shows the reason.
5. **The shelf has a door back out.** `POST /jobs/{id}/retry` (walk 35) — after the human
   fixes the upstream cause, one authenticated call CAS-moves FAILED|DEAD → QUEUED with a
   **fresh attempts budget** (without the reset, the sweep would re-DEAD it before the worker
   ran — retry theater). The 10×-dirty story ends here: *parked, visible, reasoned, and
   recoverable without anyone hand-editing a database at the customer's site.*

**The one-sentence close for the room:** "every row is either refused-with-a-reason or owned
by a state machine you can query — 'lost' is not a state this pipeline has."

**Trap Q they'll ask:** *"what if the retry fails again?"* — same ladder, by construction: it
re-parks as DEAD with the new error string, still visible, still retryable. The system never
promises success; it promises custody.

### S3 — "expose the platform to the customer's own agent" (the MCP/FDE scenario)

> *A fintech customer says: "we don't want to live in your dashboard — we're building our own
> internal copilot, and we want IT to be able to ask 'how many disputed Swiggy charges this
> month' and pull our policy rulebooks. Give our agent access."*

This is the **2025 FDE-shaped MCP question**, and the answer is a trust-boundary story, not a
feature list:

1. **The protocol is the easy part.** We speak MCP (Model Context Protocol) — their Claude
   Desktop / Cursor / custom app connects to our server, discovers our tools + policy resources,
   and their model calls them. One `claude_desktop_config.json` entry on their side. *(Anchor:
   `mcp_server.py`, `MCP_DESIGN.md`.)*
2. **The real question is blast radius — and that's where I lead.** "Your agent is code I don't
   control; the moment I expose a tool to it, it's a new injection + abuse surface." So I made
   MCP a **new transport over an already-hardened boundary, not a new boundary**: their agent
   gets exactly what a prompt-injected internal agent gets — read-only whitelisted tools (it can
   COUNT and FIND, it cannot ingest/dispute/approve/delete — there is no MCP method that writes,
   proven by a barrage test), typed-args validation, their own `X-API-Key` identity, and the
   SAME rate-limiter/load-shedder (their agent looping a tool 10k times gets throttled like any
   client — no unmetered side door). *FDE point: "can their agent do the dangerous thing?" is
   the first question their security team asks — and the answer is structural, not a promise.*
3. **Cost is their cost.** Every MCP call is visible in `/ops/llm` telemetry per key — so when
   their agent's bill spikes, we can both see which tool, which key, which day.
4. **The honest edge.** The hand-rolled core proves I understand the wire format; the real stdio/
   HTTP transport + a live Claude-Desktop drill is the deployment step we'd do together in the
   embed. *FDE point: name what's shipped vs what's the go-live checklist — don't oversell.*

**Why this is a strong FDE signal:** it's the exact 2025 "integrate our AI into the customer's
AI" ask, and it shows product-sense (they need API/agent access, not another UI) + security
instinct (blast radius first) + honest scoping — the three things the interview actually tests.

### S4 — "you gave them a queue; now teach them to run it" (the event-bus ops scenario)

> *You decoupled booking→notification with a stream at the customer's site. Three weeks later their
> on-call pages you: "notifications stopped." What did you leave behind so THEY could answer that
> without you?*

The FDE point: shipping the queue is the easy half; shipping its **observability + self-healing
story** is what makes it survive your departure. Anchored to shipped code (ticketing walks 20+24):

**The 3-question triage you teach them (each one command):**
1. `XLEN ticketing.events` — is the producer even producing? (Outbox retries mean a Redis outage
   DELAYS, never loses — check booking's `event_publish_failed` log next.)
2. `XPENDING ticketing.events notification-service` — delivered-but-not-done. A big pending count
   with one consumer name = a dead replica (self-heals: takeover steals entries idle > 30s);
   growing counts across ALL consumers = their DB is down (self-heals on recovery: un-acked work
   re-reads from PEL every tick).
3. `XLEN ticketing.events.dlq` + `XRANGE` — the parked poison, each entry carrying `dlqReason` +
   `srcRecordId` + its delivery count. DLQ growth is the ONE thing that pages a human; everything
   above self-heals.

**What self-heals (say it to kill ghost-hunting, the RUNBOOK.md lesson):** consumer crash
mid-record (PEL re-read), consumer dead permanently (XPENDING+XCLAIM takeover, minIdleTime makes
racing replicas safe), transient DB outage (retry per tick under the delivery budget), duplicate
delivery anywhere (dedup-by-event_id). **What doesn't:** a poison record (parked after 5
deliveries, visible, waits for a human), Redis losing unpersisted data (RDB/AOF honesty — at this
customer's scale, acceptable; at the next scale, the EventBus interface is the Kafka migration).

**The leave-behind artifact:** this table IS the runbook page — symptom → command → "self-heals
or pages". Same embed-trilogy move as the narration RUNBOOK.md, applied to infrastructure you
introduced.

**The dashboard is a leave-behind too (walk 55):** `ticketing-platform/grafana/ticketing-dashboard.json`
ships WITH the platform — import-ready (datasource templated), RED with the refusals-vs-failures
split, and the business gauges pre-wired (`ticketing_outbox_unpublished`,
`ticketing_stream_dlq_length` with the red line AT 1 — "DLQ > 0 pages" is now a threshold, not a
sentence). **FDE framing:** "import this JSON" beats "here's how to build a dashboard" the same
way the runbook beats a wiki — the embed's observability should arrive as an artifact, not advice.

### S5 — "a second customer wants it — what changes?" (the tenancy-honesty scenario)

> *The pilot customer is happy. Sales closes customer #2. The CTO asks: "so we just… give them
> a login?" What's config, what's code, and what do you say about tenancy?*

The FDE answer has three layers, and the third is the one that wins trust:

1. **What's already config (zero code):** models per surface + fallback chain (`model_router`
   env), budgets/caps/TTLs (every walk-44-card lever), the queue backend, their own API keys
   (minted per client, sha256 at rest). The platform was BUILT config-first — a new deployment
   is a `.env`/secrets file, not a fork.
2. **What's per-customer by construction:** chat sessions, disputes, tool audit rows, MCP
   budgets — all keyed to THEIR API key with existence-hiding 404s. Their agents, their
   conversations, their audit trail: isolated today.
3. **The honesty that matters:** the enrichment corpus and the policy corpus are
   **instance-global** — there is no tenant column, BY DESIGN, because the deployment model is
   **single-tenant: one instance per customer** (the classic FDE/Palantir shape — their data
   never shares a process, a DB file, or a RAG index with anyone else's). Say it plainly:
   *"isolation is at the INSTANCE boundary, not the row boundary."* That's a STRONGER guarantee
   for a regulated fintech (no cross-tenant retrieval bug is even possible — the P2 RAG can't
   leak customer A's narrations into customer B's citations because A's rows don't exist there),
   and the zero-secret CI + compose + runsheet (P8) is exactly what makes instance-per-customer
   cheap to operate.
4. **When the answer flips:** hundreds of small customers → multi-tenant SaaS becomes the
   economics; THEN tenant_id lands on enrichments/policies/jobs, every query gains a tenant
   filter (enforced in one repository layer, not sprinkled), the RAG index partitions, and the
   noisy-neighbor story (per-tenant quotas — the token bucket already knows how) becomes real
   work. Name the trigger and the cost; don't pretend the current build secretly supports it.

**The one-liner:** *"today: isolation by instance — stronger and already shippable (P8 made the
per-customer deploy cheap); at SaaS scale: isolation by row — real work, named, not started."*

### S6 — "the customer wants an SLA — what do you sign?" (shipped — `narration-enrichment/SLO.md`, walk 66)

> *Procurement won't close without an SLA. The account exec says "just put 99.99%." What do you
> actually sign, and how do you defend every number?*

The FDE answer (the full sheet is `SLO.md` — the embed quartet's fifth page: *this one signs it*):

1. **Define the SLIs before any target** — the definition IS the negotiation. The one that wins
   the meeting: **guard refusals (429/503 + Retry-After) are a separate budgeted line, never
   inside the availability SLI** — admission control working is not an outage, and a mixed
   "error rate" lets every flash crowd eat the availability budget while users were being
   correctly sequenced (H14's refusals-vs-failures split, now contractual).
2. **Per surface class, never one number**: free DB-only reads (99.9%) ≠ priced LLM paths
   (99.5%, 15s p99) ≠ async intake (signed on the **202 + durability** — "zero silent loss" is
   the committable number, not time-to-DONE; S2's ladder of custody becomes a contract clause).
3. **Error budget as process**: 99.5% = 3.6h/month; >50% burned ⇒ feature flips pause. The
   budget is a trigger, not a penalty negotiation.
4. **The two refusals that build trust**: no out-promising the model supplier (our SLA ≤ the SLA
   we buy; breaker/fallback/cache are the mitigations, "degrade to refusals" is the honest
   floor), and **no accuracy SLA** — probabilistic quality gets an eval-gated process commitment
   (golden sets, calibrated judge, fail-closed release gates), not an uptime-shaped number.

**Why this is an FDE separator:** anyone can say 99.9%. Naming *what you won't sign* and showing
every signed number already measurable from shipped endpoints (`/metrics`, `/ops/*`, access logs)
is what makes the customer's SRE team stop fighting you.

### S7 — "the security questionnaire arrives" (shipped — `narration-enrichment/SECURITY.md`, walk 71)

> *Before the pilot, the customer's security team sends the 40-row questionnaire. The sales
> engineer panics. What do you send back, and what wins the review?*

1. **Answers that cite code, not policy prose.** Every row in `SECURITY.md` points at a shipped
   mechanism or a shipped TEST (the smoke asserts five 401s; the MCP barrage asserts every
   table unchanged; earned-citations is regression-tested on both surfaces). A security team
   can VERIFY these — that's the difference between an answer and a claim.
2. **The LLM-specific section is what they can't get elsewhere**: the model as an untrusted
   component — data-framing, earned-citations-overwritten-in-code, the three-layer structural
   human gate (schema Literal / audited-noop tool / AST tripwire). Most vendors answer the
   OWASP questions; almost none can answer "what happens when your model lies or is injected" —
   having a STRUCTURAL answer is the separator.
3. **The "what we do NOT do" section goes first in the meeting.** No TLS here (proxy's job), no
   key rotation lever yet (named + trigger), regex-not-DLP PII, in-process limits justified by
   the instance-per-customer tenancy (S5). Security reviewers are professional skeptics: the
   vendor who names their own gaps stops being interrogated and starts being consulted.
4. **The reusable move**: this is the embed artifact pattern again — the questionnaire answered
   ONCE as a living page beats answering it per-customer from memory (and drift between what
   you said and what's deployed is itself a finding; a page that cites tests can't drift
   silently).

**The one-liner:** *"we treat the model as untrusted code inside our own system — and every row
of that answer is a test you can run."*

## Compliance / data-residency (shipped — `pii.py`)
**The question a fintech customer asks first:** "when you send our statements to a third-party LLM,
does our customers' card/account/PAN data go with it — to the model, your vector store, your logs?"
**Answer in this platform:** no. `pii.redact()` masks card/account/email/phone/PAN/UPI at the top of
`_enrich_and_persist`, *before* the LLM call, the embedding, the semantic-cache key, the persisted
row, and the logs — the merchant survives so classification is unaffected. **FDE framing:** this is
the deploy-blocker you clear on day one at a regulated customer; say honestly it's best-effort regex
and that production layers a vetted DLP (Presidio) + per-locale tuning + a data-processing agreement.

## "Customer asked for X but needs Y" (shipped — `insights.py`, the product-sense story)
**The ask:** *"give us spend insights — how much goes to each subscription."*
**The honest Y:** the enrichment store has **no amount column by design** ("no tool sums money" — the
same structural-safety rule their security team already liked), so "how much" would be a promise the
data can't keep. What the data DOES back, today: **which payees are recurring** (`/insights/recurring`
— GROUP BY in the DB, cadence math, a conservative subscription hint) and — the part they didn't ask
for but actually need — **which recurring charge just STOPPED** (`/insights/stopped`, silence >2× the
payee's own cadence): the churned-subscription / failed-payment alert that drives engagement, zero LLM
spend, pure read. **FDE framing:** deliver the honest subset immediately, name the upgrade path (amount
capture → spend rollups; gap-variance → true periodicity; merchant normalization), and let the
"we found the charge that silently stopped" demo win the room. Saying *what the data can't support* is
the trust move; shipping the adjacent higher-value thing is the product-sense move. *(Anchor: HLD.md H9.)*

## The customer runbook (shipped — `narration-enrichment/RUNBOOK.md`)
The FDE hand-off artifact: **what the customer's on-call sees at 3am and does about it** — a
"first 5 minutes" triage + a 10-row symptom→check→action table where every check is a SHIPPED
endpoint or log line (`/health`, `/stats`, `/ops/llm`, `/ops/ingest`, `/ops/cache`, correlation ids,
the eval gates), plus the "what this platform will NOT do" section (no ghost-hunting: budget shouts
never blocks, the human gate is structural, citations can't be invented) and the honest in-process
limits. **FDE framing:** the runbook is the trust artifact of the embed — "when it breaks at your
3am, here is the screen and the action, and here is what it will never do to you." Walk it in the
interview as the operate-it chapter of the anchor scenario (§5).

**The refresh discipline (walk 96):** a leave-behind that lags the platform is WORSE than none —
the on-call tries a stale check, it disagrees with reality, and the whole page loses authority.
So every new ops surface lands in the runbook the same arc it ships: walk 96 folded `/health/ready`
(alive → ready split, "stop blaming the app when the DB is the incident") and `/ops/version`
(row 11: "we deployed the fix but nothing changed" → fix the ROLLOUT, don't debug code that isn't
running) into the first-5-minutes ladder — **alive → ready → which build → how busy → which
upstream → which request**, each step ruling out a class before you pay for the next. Say that
ladder in the interview; it's the triage version of the responsibility split.

## The cost model (shipped — the "what will this cost us?" answer) · [2026-11-08]

**The customer's CFO question:** *"10k enrichments/day — what's our monthly AI bill, and what makes
it go up?"* An FDE who answers with a shrug loses the room; one who answers with a FORMULA whose
every variable is already measured by the platform wins it.

**The formula (per surface, per day):**

```
daily cost = calls_that_reach_the_model × (tokens_in × rate_in + tokens_out × rate_out)

calls_that_reach_the_model = requests
    − idempotent replays        (H3 — stored bytes, zero spend)
    − batch dupes               (walk-1 dedup counter: `batch_dedup saved_calls=`)
    − semantic-cache hits       (walk-3, `/ops/cache` hit-rate — each hit = one FULL call saved)
    − refusals                  (429/shed/breaker — refused in microseconds, zero spend)
```

**Where every variable comes from (nothing hand-waved):** `llm_calls` telemetry (P7 D3) records
every wire attempt with REAL usage tokens on enrich; `/ops/llm` rolls up calls + tokens + estimated
spend per surface per day; `/ops/cache` gives the hit rate; the dedup/replay counters are logged.
Rates are the provider's price sheet — a plug-in constant, never memorized in an interview ("I take
today's price sheet and your real token histogram, not an average I invented").

**The levers, ranked by what they cost US to pull:**
1. **Free wins first:** retrieval's BM25 channel costs zero embeds (hybrid survives quota cuts);
   insights endpoints are pure DB reads — the "AI features" that cost nothing are the demo openers.
2. **Cache + dedup:** statement data is repetitive by nature (same UPI shells daily) — the semantic
   cache turns the SECOND "SWIGGY*ORDER…" into a free hit; measured, not promised (`/ops/cache`).
3. **Routing (P7):** cheap/fast model on high-volume enrich, bigger model only where evals justify
   it (`model_for` per surface); the fallback chain is an availability lever, priced separately.
4. **Budget posture:** `LLM_DAILY_BUDGET_USD` **shouts, never blocks** — tell the customer that
   honestly: the estimate undercounts by construction, so it's an alarm, not a meter.

**FDE framing:** the cost conversation IS a trust conversation — show the measured hit-rate and the
per-surface token rollup from THEIR pilot week, multiply honestly, name the undercount. "Your bill
scales with calls that reach the model, and here are the four shipped things that keep calls from
reaching the model."

## The demo script (shipped — `narration-enrichment/DEMO.md`) · [2026-11-08]
The last FDE artifact: **the literal 5-minute click-path** that shows value in a customer room —
every step a shipped endpoint with the curl to type and the sentence to say. Ordered cheapest-wow
first (health/stats → one real enrichment with visible PII redaction → the two FREE retries:
idempotent replay + semantic-cache hit with the counter moving → the zero-LLM insights "the charge
that silently stopped" → MCP discovery + the refused hostile tool → `/ops/llm` as the bill), with
LLM spend capped at ~4 calls so the free tier survives the meeting. Includes the two honest
appendices that make it FDE-grade: "if the room asks for more" (each extra costs quota — judge the
moment) and **"if it breaks in the room"** — a 429 or an open circuit is pivoted INTO the ops story
("this is degrade-not-die"), because the demo failing into its own runbook is a stronger demo than
the happy path. **FDE framing:** the demo script + runbook + cost model are the embed trilogy —
sell it, run it, bill it.

## The go-live runsheet (shipped — `narration-enrichment/P8_DEPLOY.md`) · [2026-11-15]
The embed trilogy becomes the **quartet**: demo (sell it) + runbook (run it) + cost model
(bill it) + **the go-live runsheet (DEPLOY it)** — every live/cloud leg in one ordered
checklist, cheapest-first (quota-only evals → the ₹-free SQS leg → the metered Week-4 stack
with a budget alert + same-day teardown), a fail-closed eval gate before any money ("evals
answer 'is it worth deploying'"), and the honesty markers an FDE's checklist must carry:
what is DESIGN-ONLY vs authored-but-unapplied vs done. **FDE framing:** the go-live is where
embeds die — a runsheet whose every step names its doc, its cost, and its gate is the
difference between "deployment day" and "deployment week". The closing contract is the
interview line: *"when every box is ticked, nothing in the platform is authored-but-never-run."*

**The self-serve twin, track B (walk 60):** narration now has its own collection
(`narration-enrichment/postman/` — 17 requests, 5 folders) with the quota honesty BUILT INTO the
folder names: folders 1/3/4/5 are FREE (wiring, insights, MCP incl. the refused hostile call,
ops), folder 2 is the only one that spends — and its three requests ARE the cost story (one real
call → the idempotent replay → the cache counter moving). The customer's engineer can run the
whole demo except one LLM call without asking anyone's permission — which is the point.

**The self-serve twin (walk 45):** the ticketing Postman collection is the demo script's
hands-on sibling — every guard is a RUNNABLE drill (429 bucket, signed webhook + the walk-34
`duplicate_event` replay, the walk-43 waiting-room queue), each request's description carrying
the talk track. **FDE framing:** a collection the customer's engineers can click through WITHOUT
you is how a demo survives your flight home — requests-as-documentation is the cheapest
leave-behind that keeps selling.

### S8 — "the pilot ends Friday — prove it worked" (shipped — `narration-enrichment/PILOT.md`, walk 80)

> *Four weeks of pilot are ending. The champion needs ammunition for their VP; procurement
> needs a reason to renew. What lands on the table?*

1. **The criteria were agreed on DAY 1** — metric + shipped source endpoint + target + weekly
   reader, per criterion. The FDE discipline: a criterion without a shipped measurement source
   gets renegotiated into one that has it, before traffic flows. (Retro-fitting measurement in
   week 4 is how pilots end in opinions.)
2. **Four value stories, each from the customer's OWN instance**: works (`/stats`,
   `/ops/ingest`), accurate-on-THEIR-data (week-1 labeled golden set → the SAME eval rerun in
   week 4 — comparable numbers), cheap (`/ops/llm` + the cache/dedup/replay savings counters —
   the cost model's variables, now filled with THEIR traffic), operable (paged-vs-self-healed,
   zero silent loss).
3. **Week 1 does the work week 4 needs**: label ~20 of their transactions, snapshot the manual
   baseline (the "before" number is unrecoverable later), stamp the build (`/ops/version`).
4. **The honest section closes the deal**: what 4 weeks CANNOT prove (scale, unlabeled-traffic
   accuracy, rare-event ops) — each with the design evidence offered in its place. The vendor
   who bounds their own claim is the one whose other claims get believed (S7's move, applied
   to value instead of security).

**The one-liner:** *"every number in this report comes from your own instance's endpoints, on
your own data, tied to a build — and the last page says what it can't prove."*

### S9 — "their data is a format you've never seen" (walk 86 — the onboarding playbook)

> *Day 2 at the customer. The "transaction narrations" turn out to be a nightly dump from a
> 1996 core-banking system: fixed-width fields, bank-internal codes, three encodings in one
> file. The demo corpus never looked like this. What's the playbook?*

1. **Get a real sample FIRST, size the gap honestly.** Not the schema doc — 500 real rows
   (PII-handled: redact at ingest is already the pipeline's first step, so the sample can flow
   through the real `pii.redact()` path immediately). Most "unknown format" panics decompose
   into: container format (fixed-width/CSV/XML — an adapter), field semantics (which column IS
   the narration — a mapping), and vocabulary (bank-internal codes — the actual work).
2. **Adapt at the EDGE, never in the core.** The pipeline's contract is "a narration string in,
   structured JSON out" — write a thin extractor to that contract (the P2 chunker + walk-1
   `normalize_narration` already absorb whitespace/control-char junk; the EnrichRequest door
   422s garbage BEFORE spend). The core staying untouched is the architecture's test: a new
   format is an adapter, not a fork — same rule as `PaymentGateway` adapters and the
   `EventBus` seam.
3. **Idempotency makes iteration SAFE.** Checksum-keyed ingest + in-batch dedup + idempotency
   keys mean re-running the whole dump after every extractor fix costs nothing and corrupts
   nothing — "re-ingest freely" is what makes format iteration fast at a customer site
   (S2's ladder of custody doing onboarding work).
4. **Their vocabulary becomes retrieval + evals, not prompt hacks.** Bank-internal codes
   ("TRF/NEFT/ACH-RET") go in as policy docs / seeded examples so RAG grounds the model in
   THEIR language (the P2 design reason, now a deployment move), and ~20 labeled rows become
   the golden set (PILOT.md week-1 task) so "it understands our data" is a pass-rate by
   Friday, not a feeling.
5. **Say what stays unknown**: codes nobody can explain get enriched with honest low
   confidence, not guessed mappings — surface them as a review list (the day-one-guard
   instinct: a wrong confident answer on day 2 costs more trust than "these 40 codes need
   your ops team's glossary").

**The one-liner:** *"the format is an adapter, the vocabulary is retrieval + a golden set, and
idempotency is what lets me iterate on your real dump all afternoon without fear."*

## Shipping UPDATES to an embedded deployment (walk 75 — go-live's day-2 sibling)

Go-live happens once; updates happen weekly, at a customer site, often with THEIR ops team
watching. The FDE update story is H17's five steps said customer-first:

1. **Schema first, expand/contract** — the old version must run on the new schema (Flyway
   validate + additive-only per release); at a customer you may not control WHEN they roll
   back, so never need a down-migration in an emergency.
2. **New flags ship OFF** (Card 8) — the update and the behavior change are SEPARATE events;
   the customer flips levers when THEY are ready, and a rollback of behavior is a config edit,
   not a redeploy.
3. **Drain, don't drop** — both tracks now ship it (`run_forever` SIGTERM drain; Spring
   `server.shutdown: graceful` + 20s phase timeout ×4 services): a routine update never
   manufactures the dangling sagas / burned attempts the crash machinery exists for. Tell the
   customer's ops team the layering honestly: crash-safety is the guarantee, drain is manners.
4. **Smoke after, before you declare done** — zero-quota, zero-credential, so it can run in
   THEIR environment without a security exception (`smoke.sh`; verify.sh on the Java side).
5. **The leave-behind**: the update procedure is a PAGE (this one's shape), not tribal
   knowledge — the customer updating without you is the success condition, same rule as the
   Postman twins.

### S10 — "no data leaves our network" (walk 91 — the air-gapped / your-model scenario)

*The regulated-fintech ask, usually said as one of: "deploy it on-prem", "we can't send
transactions to Google/Anthropic", or "use OUR internal model." The interview is testing whether
your architecture survives the LLM being swapped out from under it.*

**Step 1 — split the ask into its three real questions:**
- **Residency:** where does data REST? (here: their instance's SQLite/RDS + their S3 — already
  instance-per-customer, S5's tenancy story does the heavy lifting.)
- **Transit:** what leaves the network per request? Exactly two flows cross the boundary today —
  LLM calls and embedding calls — and both are **PII-redacted BEFORE the boundary** (`pii.py` at
  the top of the pipeline; SECURITY.md's data-flow section is the evidence page).
- **Provider:** whose model computes? This is the only hard part, and the platform was built for
  it: every surface goes through **`model_router.py`'s per-surface env config** — pointing
  `MODEL_*` at an internal OpenAI-compatible/vLLM endpoint is a config change, not a rewrite.

**Step 2 — the seams that make the swap honest (each shipped):**
1. **Router seam** — per-surface models via env; the fallback chain takes an internal endpoint
   the same way it takes a second vendor.
2. **Eval harness travels with the swap** — the golden sets + `run_eval*.py` re-run against
   THEIR model BEFORE cutover (walk-63's rule: adoption is eval-gated, "the gate measures the
   real lever"). An internal 7B failing the enrichment golden set is a finding to show, not
   to hide — accuracy-vs-residency is THEIR trade to make with numbers in front of them.
3. **Structured outputs get re-tested, not assumed** — Instructor-style schema binding is the
   rung most local models wobble on; the validation-failure-as-retry path + eval gate catch it.
4. **Degrade machinery is provider-agnostic** — breaker/whitelist/budgets wrap the new endpoint
   unchanged (`counts_as_provider_down` keys on error class, not vendor).
5. **What gets WEAKER, said unprompted:** retrieval quality if their embedding model is worse
   (walk-7's recall@k runs offline, free, and answers it), and the semantic-cache threshold was
   tuned on the old embedding space — re-validate 0.985 before trusting it (mock-physics lesson).

**Step 3 — what does NOT change (the reassuring list):** auth, idempotency, outbox/queue, PII
redaction, earned citations, the human gate, eval persistence, dashboards — the entire
correctness story is provider-free by construction. That's the architecture test passing.

**The one-liner:** *"the model is a routed dependency behind one seam, so residency is a config
change plus an eval re-run — and the eval re-run is the part I won't skip, because a model swap
without numbers is a vibes migration."*

### S11 — "the skeptical staff engineer in the room" (walk 101 — the objection map)

*Every demo room has one: arms crossed, has seen three AI vendors this quarter, and their approval
is the actual sale. The FDE mistake is debating them; the FDE move is AGREEING with the risk they
name and answering with an artifact, not an adjective. The map — every row a shipped thing:*

| Their objection | The agreeing pivot + the artifact |
|---|---|
| "It's a GPT wrapper." | "The model call is ~5% of the repo — the product is what makes it safe to operate: show the guard ladder refusing (DEMO's hostile MCP call), the breaker, the idempotency replay. A wrapper can't demo its own failure modes." |
| "LLMs hallucinate." | "Yes — so nothing the model says is trusted by construction: citations are OVERWRITTEN from ground truth in code (regression-tested), the judge's arithmetic is computed not asked, and the one write-path decision has a structural human gate (the schema literally cannot construct an approval). SECURITY.md §LLM-as-untrusted-component is the page." |
| "What happens at 3am?" | Hand them RUNBOOK.md and walk row 1: "the platform degrades, it does not die — and here's the triage ladder YOUR on-call runs without calling us." The runbook existing at all is the answer. |
| "What does it cost at our volume?" | The cost model: every variable in the formula is already measured (`/ops/llm` tokens, cache hit-rate, dedup counters) — "here's the formula, your volume, and the levers in the order I'd pull them." |
| "What do you sign?" | SLO.md — including what we REFUSE to sign (no accuracy SLA; SLA ≤ supplier's) — "a vendor who signs anything is telling you they don't meter anything." |
| "Prove it's not snake oil." | PILOT.md: criteria agreed day 1, measured by endpoints that already exist, honest can't-prove section. "You pick the 20 transactions we're graded on." |
| "Our security team will shred this." | SECURITY.md — answers that cite TESTS, plus the named-gaps list. "Shred it — the gaps we know about are already written down, which tells you how we'll handle the ones you find." |

**The meta-move (say this in the interview):** the skeptic is your best asset in the room — every
objection they raise that lands on a prepared artifact RAISES the room's trust, because it proves
the objections were anticipated before the meeting, not handled in it. The embed family of seven
exists exactly so that no first-meeting objection requires an improvised answer.

**The honest escape hatch:** when they land one you DON'T have (they will), the move is walk-S7's:
"that's real, it's not built, here's the trigger that would build it" — and write it down visibly.
An FDE who improvises a yes is spending the relationship to win the meeting.

### S12 — "you roll off Friday — hand it over" (walk 107 — the offboarding playbook)

*Every embed ends. The interview version: "how do you leave a customer without leaving a time
bomb?" The amateur answer is a two-hour brain-dump meeting. The real answer: **the handover
started on day 1, and Friday is just the audit of it.** Four checks, all against artifacts that
already exist in this repo:*

1. **Can they OPERATE it without you?** The test is behavioral, not documentary: their on-call
   has resolved at least one real incident using RUNBOOK.md alone (the triage ladder + the
   "will-NOT-do" list are exactly the pages that replace calling you at 3am). If every incident
   so far was you driving, schedule a game-day BEFORE you leave: break it on purpose (kill the
   worker, saturate the limiter — the chaos tests name safe breakages) and watch them run the
   book. A runbook that's never been run by its audience is a hypothesis.
2. **Can they CHANGE it without you?** The update procedure is a page (the embedded-update
   story above: expand/contract, flags-OFF, drain, smoke) — their engineer ships one small
   change while you watch, not the reverse. CI being zero-secret matters here: their fork/clone
   runs the whole gate with nothing granted. The eval harness is the part to drill — "before
   you change a prompt or model, this command is the law" (the two-gate line).
3. **Can they EXPLAIN it without you?** The decision records ARE the handover docs — DESIGN
   papers with trade-offs, the honest "what we don't do" sections, LEARNING_NOTES' self-check
   questions (built for exactly this reader). Walk their senior through the one diagram that
   matters (request path + guard ladder) and have THEM present it back to their own team —
   teaching it is the retention test.
4. **Do they know what they BOUGHT and what they didn't?** Re-read SLO.md + the named-gaps
   lists together on the last day. The most expensive post-departure incident is a gap you
   knew about and they didn't — every "we don't do X" that was honest in the sale must be
   RE-SAID at handover, because the people in the room have changed.

**The leave-behind inventory (one page, linked):** runbook · update procedure · demo/Postman
(their onboarding tool for new hires now) · cost model + current `/ops/llm` baseline · eval
gates + golden sets (THEIR labeled data — make sure they know it's theirs) · the escalation
path that replaces you, with response-time honesty.

**The one-liner:** *"a successful embed makes the FDE progressively unnecessary — if leaving
feels dangerous, the artifacts were decoration; every page in the family exists so that Friday
is an audit, not an event."*

### S13 — "it's day 0 on-site — what do you ask before you build?" (walk 118 — the discovery checklist)

*The inverse of S12. Interviewers use it to test whether you build first and discover later (the
junior failure) or spend day 0 buying down the risks that kill embeds in week 3. Five discovery
tracks, each with the question AND why it's asked — and each mapped to the artifact it feeds:*

1. **The data, in its native habitat.** "Show me 50 REAL records, exported the way you'd export
   them for us" — not the schema doc (S9's sample-first rule: the doc describes the data they
   WISH they had). What you're buying: the dirty-data surprises (S2) surface on day 0 instead of
   demo day. Feeds: the golden set (PILOT week-1 task) + the format-adapter scope.
2. **The success number and who reads it.** "In week 4, what number convinces WHOM?" — the
   criterion AND the audience (a VP reads savings; an ops lead reads paged-vs-self-healed).
   Agree it while nobody is defensive (PILOT.md's day-1 rule: a criterion without a shipped
   source gets renegotiated NOW, not in week 4). Feeds: PILOT.md, SLO.md.
3. **The path to production-shaped access.** Environment, auth (who mints OUR API keys?), data
   egress rules (does S10's residency question apply?), who approves a deploy, and THE sleeper:
   "who do we page / who pages us?" — the escalation path is a day-0 artifact, not a go-live
   afterthought. Feeds: RUNBOOK's escalation packet, the go-live runsheet's [them]/[us] boundary.
4. **The incumbent process, timed.** Watch someone do the manual version ONCE, with a stopwatch
   — it's the baseline (PILOT's "unrecoverable later" number) AND the requirements doc nobody
   wrote (the exception-handling they do by hand is your edge-case list). Feeds: the cost
   model's "before" column + the eval set's hard cases.
5. **The skeptic census.** Who wanted this, who inherited it, who gets displaced by it? S11's
   objection map works only if you know which objections are load-bearing in THIS room — and
   the person whose workflow you're automating gets recruited (they label the golden set — the
   displaced-expert-becomes-the-grader move) or they become the pilot's quiet veto.

**The discipline:** day 0 produces a one-page WRITTEN summary of all five answers, shared back to
them for correction ("here's what I heard") — misunderstandings are cheapest before any code
exists, and the page becomes the kickoff record S12's handover eventually audits against.

**The one-liner:** *"day 0 is for buying down the three risks that kill embeds — wrong data,
wrong number, wrong room — and all three are cheaper to fix than any line of code I could have
written that day."*

### S14 — "change the model under a live customer" (the safe-rollout ladder; walk 121, cloud-port)

> *The provider ships a newer, cheaper model. The customer's CFO wants the bill cut; the
> customer's ops lead remembers the last silent regression and wants nobody experimenting on
> production. Both are right. What's your rollout plan?*

The FDE point: a model swap is a **deployment**, not a config tweak — the output distribution
changes while every test stays green (CI mocks the LLM; P8's line: tests gate commits, evals gate
releases). The ladder, each rung anchored to shipped code:

1. **Offline eval first** (`eval/run_eval.py` on the golden set, candidate model) — the cheap
   filter. Exit-1 below threshold means the ladder stops here, zero customer involvement.
2. **Shadow on live traffic** (`shadow.py`, walk 121) — `SHADOW_MODEL=<candidate>`, restart.
   The candidate now answers the customer's REAL narrations (same redacted text, same retrieval
   context) with **zero user exposure**: the primary serves every response, the candidate's
   answers land in `shadow_runs`. The golden set can't contain their traffic's weirdness;
   the shadow sees exactly that weirdness. Bounds already in the design: deterministic
   sampling, its own daily cap (never eats user quota), failures recorded-not-raised, breaker
   untouched — *an experiment must not be able to cause an incident*.
3. **Read the verdict** — `GET /ops/shadow`: agreement rate, signed confidence delta, error
   count (a candidate that 503s on real load fails the audition right there), plus the
   disagreement sample. Run the **judges** (faithfulness/dispute rubric) over disagreements:
   an 85% agreement rate means nothing until you know WHO was right in the 15%.
4. **Flip = an env change, not a deploy** — `MODEL_ENRICH=<candidate>` (model_router: routing
   is data, not code). Flip one surface, not all; keep `FALLBACK_MODEL=<old>` so the first
   provider-down exhaustion retries on the model you trust.
5. **Rollback story before the flip** (the ops lead's real question): revert the env var,
   restart — the old client is still cached in the router. `/ops/llm` per-model telemetry is
   the watch-dashboard; the shadow can then run in REVERSE (old model shadowing the new
   primary) to confirm the rollback reasoning with data.

**The one-line close:** "offline evals audition the model, the shadow auditions it on YOUR
traffic, the flip is one env var, and the rollback is the same var — nobody finds out the hard
way." Google-FDE framing: this ladder IS what "productionizing Gemini at a customer" means.

### S15 — "what does your platform retain, and for how long?" (walk 127 — the retention inventory)

Compliance asks this in week one, usually right after the S7 security review. The losing answer
is "whatever the database holds"; the winning answer is an INVENTORY — every stored table, what's
in it, why it exists, how long it lives, and which lever changes that. This platform can read its
own answer off the code:

| What | Contains | Why kept | Lifetime + lever |
|---|---|---|---|
| `enrichment_records` | redacted narration + classification + embedding + prompt_version | the product (RAG corpus, insights, cache source) | indefinite BY DESIGN — it IS the customer's data asset; deletion = their data-ownership request, not a TTL |
| `idempotency_keys` | request hash + stored 200 bytes | replay safety | forever by default; `IDEMPOTENCY_TTL_HOURS` (walk 52) — expiring one CHANGES semantics (replay becomes fresh request), so it's their call with the Stripe-24h precedent named |
| `shadow_runs` | redacted narration + two models' answers | model-rollout evidence | forever by default; `SHADOW_RETENTION_DAYS` (walk 127) — pure observability, no semantics change, still opt-in because deleting EXPERIMENT HISTORY is an audit decision |
| `llm_calls` | tokens/latency/outcome + (model, prompt_version) — **no narration text** | billing + bisect trail | indefinite and cheap (a few floats/row); the row deliberately holds no payload so retention is a non-event |
| `chat_sessions/turns`, `disputes`, `agent_steps`, `tool_invocations`, `webhook/audit` rows | conversation + decision audit | the audit trail IS the product's trust story | indefinite — an audit log with a quiet TTL isn't an audit log; redaction happens BEFORE storage, so what's kept is already clean |

**The three beats that sell it:** (1) **PII is handled at the DOOR, not at deletion time** —
redaction before the LLM, the embedding, the cache key, the row, and the logs means retention
debates are about clean data, never about "we must purge the card numbers" (there are none).
(2) **Retention levers ship opt-OFF with their semantics named** — expiring idempotency keys
changes replay behavior; expiring shadow runs deletes rollout evidence; both are the customer's
informed call, not a default we chose for them. (3) **The honest gap, said unprompted:** no
per-record right-to-be-forgotten endpoint exists — a subject-erasure request today is a manual
DELETE with a named owner; if their regulator needs it as a product feature, that's a real
backlog item with a trigger, not a hidden hole.

**One-liner:** *"I can tell you every table, every lifetime, and every lever — and the two
places where changing the lifetime changes behavior, because those are the ones that bite."*

### S16 — "what happens when someone asks a question your corpus doesn't cover?" (walk 134 — the abstention story)

The customer's CFO will ask the assistant something off-corpus in the first ten minutes —
usually on purpose. What happens next decides whether the room trusts the product, because
**hallucination risk is highest exactly at the corpus edge**: thin or off-topic retrieval is
where an LLM pattern-completes a confident wrong answer (the ICLR-2025 "sufficient context"
finding: models hallucinate more than they abstain when context is lacking).

**The shipped ladder, bottom-up:**
1. **Earned citations** (P2/P3) — whatever the model invents, it cannot invent SOURCES; a
   fabricated answer ships with an empty citation list. Damage capped, but the text can still lie.
2. **The sufficiency gate** (walk 134, `retrieval_confidence.py`) — retrieval is CLASSIFIED
   before the model speaks: *grounded* (the semantic channel cleared its floor), *weak*
   (keyword-only match — the retrieved rows share tokens with the question but not meaning),
   *empty*, *unknown* (embed outage — strength honestly unjudgeable, never faked). Weak/empty
   put an explicit abstain instruction in the prompt: "say you don't have that information; do
   not guess from unrelated records."
3. **The verdict is SURFACED** — `retrieval_confidence` rides every chat reply, so the UI can
   badge a low-confidence answer instead of presenting every reply with equal authority. The
   system saying "I don't know" is a **feature you demo**, not a failure you hide.

**The three FDE beats:**
- **No new magic number.** Every confidence-gating paper admits thresholds "need per-system
  tuning." This gate reuses the two retrieval floors the corpus already shipped with — the
  tuning decision was made once, where it belonged, and the gate inherits it.
- **Instruct-to-abstain, never block.** The evidence stays in the prompt; conversation memory
  and tool results remain legitimate answer paths (a count question needs no retrieval at all).
  A hard block would break those; an instruction biases only the risky path.
- **The trap-Q, answered before it's asked:** "can't it just always say I-don't-know?" —
  abstain-always is trivially safe and useless. Selective prediction grades BOTH sides: answer
  when grounded, abstain when not; the golden-set evals (walks 7/10) measure each. An assistant
  that abstains on covered questions fails the eval the same way one that guesses on uncovered
  ones does.

**One-liner:** *"the corpus edge is where trust is won — my system knows where its knowledge
ends, says so in the prompt, and admits it on the wire."*

### S17 — "you're gone in a month — how does it keep getting BETTER?" (walk 138/139 — the improvement loop as a renewal artifact)

The buyer's real fear isn't launch quality, it's decay: *"it'll demo great, then our policies
change, our users ask new things, and the vendor's gone."* The answer is not "we'll support
you" (a promise) — it's showing the LOOPS that run without you (artifacts):

1. **Coverage improves itself into a queue.** Every question the corpus couldn't ground lands
   in `GET /ops/gaps` with the question attached — their ops person reads a short list weekly,
   adds the missing policy doc, re-ingests, and the verdict flips grounded. **The customer's
   own users write the roadmap.** No vendor in the loop.
2. **Model churn is survivable without us.** When the provider ships a new model, THEIR team
   runs the shadow (env var), reads `/ops/shadow`'s agreement rate, flips one env var, and can
   flip it back (S14's ladder — handed over, not performed).
3. **Decay is visible before it's felt.** Drift (input + output) and the weak-rate trend say
   "moved" before any user complains; the RUNBOOK rows (13, 15) say what to do about each.
4. **Damage heals.** Outage-era rows get re-embedded by the backfill lever; stale caches bust
   themselves on prompt/policy changes. The system's default state is self-repairing, with
   every lever documented and auth-gated.

**The renewal tie-in (PILOT.md's month-2 chapter):** week-4's renewal meeting shows the gap
feed SHRINKING — questions that failed in week 1 now grounded, with the dates. That's the
"it gets smarter" claim as a queryable table, not a slide. And the S7 honesty move still
applies: what does NOT improve alone is said unprompted — the model itself doesn't learn from
their data (no fine-tuning loop, by design — residency, S10), categories don't expand without
a schema decision. Improvement here means coverage, calibration, and operations — named
precisely, so the renewal claim survives their staff engineer reading it.

**One-liner:** *"I don't promise it gets better — I hand them the queue it gets better FROM,
and a month of dated evidence that the queue drains."*

### S18 — "the customer wants AI to read their paperwork — what do you actually sell them?" (walks 169–176 — the review queue IS the product sense)

The naive pitch is the extractor ("our model reads invoices at 95%!"). The FDE pitch is the
**custody-and-review system around it** — because the enterprise's real question is never
"how accurate is the model", it's *"what happens to the 5%, and how would we even know which
5% it was?"* doc-intel is the whole answer, shipped:

1. **Provenance before accuracy.** Every extracted field carries a verbatim quote the CODE
   verified against the parsed text — a fabricated quote is dropped, capped and flagged
   before anyone sees it. "How do you know?" is answered per field, not per deck.
   And `parse_route` records how the text itself was obtained (text-layer vs OCR vs VLM) —
   the first fork of every extraction post-mortem.
2. **The 5% has an address.** Per-field floors + recomputed rule-validators route failures
   into ONE review queue with NAMED reasons (`below_floor:total:0.6<0.8`, `rule:totals_mismatch`)
   — the reviewer sees the quote in context and acts on one page. Confidence alone is not
   trusted: it's not a calibrated probability, so the floors are PROVEN by eval goldens in CI
   (changing a floor without re-proving it blocks the build).
3. **Review labor compounds.** Every human correction both fixes the row AND mines a golden
   (expected = the human's value) — the eval dataset the gates run on is built from THEIR
   documents by THEIR reviewers during normal work. The auto-approve rate is the tracked
   number: rising = the loop works; flat = it died (and the dashboard says so).
4. **The honesty ledger closes the sale.** Said up front: scans need an OCR rung we name but
   don't fake; no pixel bounding-boxes (text-span provenance only); the multi-reviewer web
   app has a named trigger (≥2 concurrent reviewers). Objections pre-raised are trust earned
   (S11's move).

**The question behind the question:** "do you understand that document AI is a WORKFLOW
product, not a model demo?" GOAL.md said it before the build: *nothing demos product sense
better than a review queue.*

**One-liner:** *"I don't sell the extraction — I sell the system that knows which extractions
to doubt, routes them to a human in one page, and turns every human correction into the eval
that gates the next release."*

### S19 — "what's your latency? can you handle our volume?" (walk 194 — the performance conversation without hand-waving)

The trap is answering with one number. The FDE move is to **decompose the question into the
three latencies that have different owners** — and show measured evidence for the ones you own:

1. **The provider's tail is the provider's.** On the priced path (/enrich with a live model)
   p99 belongs to Gemini/whichever vendor — promising their tail as yours is signing an SLA
   on someone else's infrastructure (the S6 rule: your SLA ≤ your supplier's). What you DO
   promise there: bounded timeouts, a retry budget, and a breaker so their bad day costs the
   customer microseconds, not threads.
2. **The platform's own overhead is measured, not estimated.** `eval/run_loadtest.py` is in
   the repo and runs in minutes on THEIR hardware: framework floor, DB reads, readiness probe
   (this machine: p50 21ms / p99 42ms at 673 rps, single worker). The number in the room is
   whatever the harness prints on THEIR box — which is the point: hand them the harness, not
   a benchmark slide.
3. **Refusal latency is a first-class metric.** The drill hits an auth-gated route WITHOUT a
   key and measures how fast "no" is (p50 30ms here) — because under incident load the guards
   answer most requests, and a slow guard is an outage amplifier (H16). Nobody else measures
   this in the room; it reads as operational scar tissue, because it is.

**The volume half:** don't claim a capacity — show the knee. At 4× concurrency the measured
RPS stayed flat while latency went 4× (Little's law live): that's the demonstration of WHY
the shed cap exists ("past saturation, admitting more makes everyone slower, so we refuse
fast and tell you via Retry-After"). Then the honest sizing path: run the same harness on
prod-shaped hardware with their data volume, set the cap from the measured knee, and wire
the SLO (S6) to the surfaces measured — refusals budgeted separately from failures.

**The question behind the question:** "will you promise us a number you can't control?" The
answer that wins the room is a harness and a decomposition, not a number.

**One-liner:** *"I give you three latencies with three owners — the vendor's tail I bound
with a breaker, my overhead I measure on your hardware, and my refusal speed I'm proudest
of, because that's what you feel during an incident."*

## S20 — "Your model vendor just doubled prices / deprecated the model. What happens to us?" (walk 205)

It stopped being hypothetical this week: Google's Gemini Flash rates **doubled on
2027-01-01** (input, output, caching AND storage), and every provider retires models on
its own clock. The customer's real question is *"did we buy a platform or a bet on one
vendor's pricing page?"* The answer is a list of shipped seams, walked in the order the
incident would actually use them:

1. **You hear about it from the platform, not the invoice.** `llm_calls` rows carry
   est-cost per call and the daily budget SHOUTS when crossed (`llm_budget_exceeded` —
   observe-and-shout, never blocks). A price doubling shows up as the shout firing at half
   the usual traffic — day 1, not month-end. Honesty beat: the price table is an ESTIMATE
   (`est_cost_usd` — the "est" is load-bearing); the invoice is truth, the estimate is the
   tripwire, and the table is updated **alongside** model changes, which the next step makes
   routine.
2. **Model swap = config, not rewrite.** `MODEL_*` env per surface (`model_router`) — the
   cheaper replacement model is an env flip. But a flip without evidence is a gamble, so:
3. **The eval gates the swap.** Golden sets re-run against the candidate (`evalops gate`,
   fail-closed); **shadow mode** (walk 121) runs the candidate on sampled REAL traffic with
   users structurally unaffected — `/ops/shadow`'s agreement rate is the flip input.
   Accuracy-vs-price is the CUSTOMER's trade to make, with numbers on both sides.
4. **The cost levers that don't touch quality come first.** Semantic cache (whole calls
   dodged — hit-rate on `/ops/cache`), in-batch dedup + idempotent replays (counters
   shipped), and now provider prompt caching telemetry (`cached_tokens`, walk 203) — on a
   price hike you first measure how much of the bill is already discounted-or-dodged
   before renegotiating what's left.
5. **Deprecation is the same playbook with a deadline.** Shadow the successor early (the
   vendor's own migration window is your shadow window), gate, flip, keep the old model's
   env value as the documented rollback until the retirement date makes rollback a fiction —
   say that last part out loud; a rollback line past the cutoff is theater.

**The unprompted honesty:** cache-dependent economics move too — a model swap lands on a
COLD provider-cache namespace (lesson 25: caches are model-scoped), so the first day after
a flip costs more than steady state even if the new model is cheaper per token. Budget the
transition, not just the destination.

**One-liner:** *"Vendor churn is a WHEN, not an IF — we built it as a config-and-eval event
with its own dashboard, not a rewrite with its own quarter."*

## Open FDE angles to build (backlog)
- ~~A **cost model**: "10k enrichments/day → token cost → which model routes where"~~ ✅ shipped above (§3-14 walk 17 deposit).
- ~~The **demo script** — the literal click-path that shows value in 5 minutes.~~ ✅ shipped (§3-14 walk 19) → `narration-enrichment/DEMO.md`. **Backlog clear — next FDE deposits come from new walks' material.**
