# Narration Enrichment — Learning Notes

Same format as the Java project's notes: what changed, the concept behind
it, and self-check questions — try answering those yourself before we
discuss. Open the referenced files while you read, don't just skim this.

---

## Day 1 — the raw mechanics of an LLM call

**Files:** `src/narration_enrichment/day1_raw_call.py`

**What we did:** wired the `google-genai` SDK directly (no framework, no
Instructor), sent one narration, printed the exact request payload and the
response's token usage.

**What we found (not planned, discovered live):** `gemini-3.6-flash` spends
"thinking" tokens out of the *same* `max_output_tokens` budget as the
visible answer. With `max_output_tokens=300`, 287 tokens went to invisible
thinking, the answer got cut off mid-sentence, and `finish_reason` was
`MAX_TOKENS`. Raising the budget to 1024 fixed it (`finish_reason: STOP`).

**Self-check:**
- Why does raising `max_output_tokens` fix a truncated answer, when the
  problem was thinking, not the visible text?
- The request payload prints as a `contents` list with `role`/`parts`.
  Why does even a single-turn, no-history request need a `role` field at
  all?
- If you were paying per token, what's the actual cost driver here —
  is it the 132 visible output tokens, or something else?

---

## Day 2 — deliberately breaking the naive approach

**Files:** `src/narration_enrichment/day2_naive_json.py`

**What we did:** asked the model for JSON with a deliberately *casual*
prompt (no "return ONLY JSON", no explicit types), then parsed the raw
text with plain `json.loads()` — no schema, no safety net.

**What we found:** all three narrations failed, for three different real
reasons — a markdown ` ```json ` fence around the whole response, a
`"confidence": "High"` (string instead of number), and a fully nested
`{"score": ..., "level": ...}` object where a plain number was expected.
An earlier, more carefully-worded prompt ("Return ONLY a JSON object with
exactly these fields...") had produced clean output on the same
narrations — the failure only showed up once the prompt was less careful.

**Self-check:**
- Why did `json.loads()` fail on *all three* responses, even the one where
  the actual data (`"confidence": "High"`) was arguably still readable by
  a human?
- The careful prompt worked; the casual one didn't. Does that mean
  "write a better prompt" is a sufficient fix? What would make you trust
  or distrust that conclusion across a different narration, a different
  day, or a different model version?
- If this had gone straight to production without Day 3's fix, what's the
  actual failure a real user would have seen?

---

## Day 3 — the fix: Pydantic + Instructor

**Files:** `src/narration_enrichment/models.py`,
`src/narration_enrichment/day3_structured_output.py`

**What we did:** defined `TransactionEnrichment` (a Pydantic model with a
`Literal` category and a `confidence: float` bounded 0–1), wrapped the
same Gemini client with `instructor.from_genai(...)`, and reran the exact
same casual prompt and narrations from Day 2.

**What we found:** all three came back as clean, validated
`TransactionEnrichment` instances. Instructor uses the model's native
tool-calling (`Mode.TOOLS`) to force the shape — it isn't just retrying
`json.loads()` with better luck.

**A real dependency bug along the way:** first run failed with
`ModuleNotFoundError: No module named 'jsonref'`, and the error message
told us exactly how to fix it (`instructor[google-genai]` extras).

**Self-check:**
- Why couldn't the model return `"confidence": "High"` this time, given
  that we used the *exact same prompt* that produced that failure in Day 2?
- `max_retries=3` is still configured on the Instructor client. Given that
  `Mode.TOOLS` already constrains the shape at the schema level, what
  class of failure is that retry actually protecting against?
- `models.py` is now imported by three different day-scripts plus the
  FastAPI service (Day 4). What would go wrong if each of those had
  defined its own slightly-different copy of `TransactionEnrichment`
  instead?

---

## Day 4 — FastAPI service: config, timeout, logging

**Files:** `src/narration_enrichment/config.py`, `service.py`, `main.py`

**What we did:** built `POST /enrich`, with:
- `config.py` — all env-driven settings (model name, timeout, retries,
  API key) in one place, read once via `pydantic-settings`.
- A real HTTP-level timeout: `genai.Client(http_options=HttpOptions(timeout=...))`,
  verified by actually forcing a 1ms timeout and inspecting the real
  exception (`httpx.ConnectTimeout`) rather than guessing its type.
- Logging discipline: `logger.info` logs only `narration_length`, never
  the narration text; the raw narration is logged at `DEBUG` only.
- Exception handling mirroring the Java project's `GlobalExceptionHandler`:
  `InstructorRetryException` → 422, `httpx.TimeoutException` → 504, any
  other exception → a generic 500 that never echoes the real message.

**Self-check:**
- We set the timeout on `genai.Client`'s `http_options`, not with
  `asyncio.wait_for()` around the route handler. What's the actual
  difference in behavior between those two approaches once the timeout
  fires — does the in-flight provider call actually stop?
- Why does the narration length get logged at INFO but the narration
  itself only at DEBUG? What's the argument for logging the length at
  all, versus not logging anything about the input?
- If `InstructorRetryException` were accidentally caught by the generic
  `except Exception` block instead of its own specific one (e.g. because
  of handler ordering), what would the caller see instead of a 422?

---

## Day 5 — tests

**Files:** `tests/test_models.py`, `tests/test_api.py`

**What we did:** a **unit** suite against `TransactionEnrichment` directly
(no FastAPI, no mocking, no network) and an **integration** suite against
the real FastAPI app via `TestClient`, with `enrich_narration` mocked out
(`unittest.mock.patch`) so no test ever calls the real Gemini API.

**Self-check:**
- `test_enrich_rejects_too_short_narration_before_ever_calling_the_llm`
  asserts `mock_enrich.assert_not_called()`. Why does that assertion
  matter — what would still pass without it, that shouldn't?
- None of these 11 tests call the real Gemini API. What's one thing that
  could break in production that this entire test suite would still pass
  against?
- `test_models.py` tests are unit tests; `test_api.py` tests are called
  integration tests here even though the LLM is mocked. What's actually
  "integrated" in the second suite, if not the real LLM call?

---

## Weekend — Docker

**Files:** `Dockerfile`, `.dockerignore`, `docker-compose.yml`

**What we did:** a two-stage-flavored `Dockerfile` (dependency layer
copied and installed before app source, so editing code doesn't
invalidate the slow dependency install), a `docker-compose.yml` with a
healthcheck hitting `/health`, and verified it **live** — built the image,
ran it, hit `/health` and `/enrich` against the actual container (not the
local `uv run uvicorn` process), and confirmed `docker compose ps` showed
`healthy`.

**Self-check:**
- `COPY pyproject.toml uv.lock ./` happens before `COPY src ./src` in the
  Dockerfile, and each is followed by its own `uv sync`. Why split it into
  two copies and two syncs instead of one `COPY . .` and one `uv sync`?
- The container's `/enrich` call still needs a real `GEMINI_API_KEY` at
  runtime (via `env_file: .env` in compose). Why wasn't that key baked
  into the image during `docker build` instead?
- The healthcheck hits `/health`, not `/enrich`. Why is that the right
  choice — what would go wrong with a healthcheck that called `/enrich`
  on a timer?

---

## Where this leaves us (end of Week 1)

Every item in the brief's Definition of Done is met: uv-managed project,
`POST /enrich` returning a validated Pydantic object, malformed-output
handling, a real timeout, config-driven model/prompt, no prompt/PII at
INFO, unit + integration tests (LLM mocked), `docker compose up` working,
this README, and it's pushed to GitHub.

Try the self-check questions above first — pick a few you're least sure
about, write down your actual answer, then we'll go through them together.

---

# Week 2 — Evaluation, Batch + Persistence, Production Reliability

Same format. Each phase: what changed, why, self-check questions.

## Phase 1 — Evaluation & Golden Dataset

**Files:** `eval/golden_dataset.json`, `eval/run_eval.py`, `tests/test_eval_logic.py`

**What we did:** 12 hand-labeled narrations with expected merchant/category/
transaction_type. `run_eval.py` calls the *real* `enrich_narration()` (the
same function `/enrich` uses) against every one, compares the result, and
reports per-field accuracy — separately from the call-failure rate.

**What we found, live:** running all 12 back-to-back hit a **5
requests/minute** free-tier cap immediately. After pacing calls 13s apart,
a second run then hit a **20 requests/day** cap partway through — a
completely different, harder limit that no amount of pacing fixes. Also:
at the original 10s timeout, roughly a third of completed-but-slow calls
timed out (`504 DEADLINE_EXCEEDED`) — raised to 20s afterward, based on
that measurement.

**Self-check:**
- The eval script separates "call failed" from "call succeeded but was
  wrong." Why does collapsing those into one "accuracy" number hide the
  more useful story? Which one is actually a *prompt/schema* problem, and
  which is an *infrastructure* problem?
- `compare_result()` is tested with `tests/test_eval_logic.py` and costs
  nothing to run; `run_eval.py` itself is never run in CI. What's the
  actual dividing line between "goes in the normal test suite" and
  "manual-only script" here?
- The golden dataset's `expected_category` for "UBER TRIP PAYMENT" and
  "NETFLIX SUBSCRIPTION" is `"other"` — neither fits food_delivery,
  shopping, salary, or transfer well. What does a high `other`-rate in a
  real eval run actually tell you about the *schema*, not the model?

## Phase 2 — Batch Processing + Persistence

**Files:** `db.py`, `schemas.py`, `main.py` (`/enrich/batch`, `/enrichments`)

**What we did:** a SQLite-backed `EnrichmentRecord` table, a `save_enrichment`
/ `list_enrichments` repository pair, and `POST /enrich/batch` (up to 50
narrations per call) where each item is tried independently — one failure
doesn't take down the other 49.

**Bugs found, live:**
1. First test run against an in-memory test database failed with
   `sqlite3.OperationalError: no such table: enrichment_records` — SQLite's
   `:memory:` database lives inside a single *connection*, and SQLAlchemy's
   default connection pool hands out a different connection per checkout.
   Fixed with `poolclass=StaticPool`, forcing one shared connection.
2. The original `docker-compose.yml` had no volume — the SQLite file would
   have lived inside the container's writable layer and vanished on every
   `docker compose down`. Added a bind mount (`./data:/app/data`) and
   verified live: saved a row, ran `docker compose down && up`, the row
   was still there.

**Self-check:**
- Why does the *test* database need `StaticPool` but the *real* SQLite
  file (`db.py`'s `engine`) doesn't hit the same problem?
- `/enrich/batch` catches exceptions per-item instead of letting one
  failure raise an `HTTPException` for the whole request. What HTTP status
  code does a batch request return when 40 of 50 items succeed and 10
  fail? Is that the right status code, and why?
- The batch item's `error` field stores `type(exc).__name__` (e.g.
  `"RuntimeError"`), never `str(exc)`. What's the same principle from
  Week 1 being applied here again?

## Phase 3 — Production Reliability (retry-with-backoff)

**Files:** `service.py` (`_is_transient_provider_error`, `_call_llm`), `tests/test_service_retry.py`

**What we did:** wrapped the Instructor call in a `tenacity` retry that
fires *only* for HTTP 429/503/504 (the exact codes hit live in Phase 1),
with exponential backoff, max 3 attempts. A 400 or 404 is never retried.

**Self-check:**
- This is now a *second* retry mechanism sitting right next to Instructor's
  own `max_retries` (Day 3). What exactly does each one retry, and why
  would merging them into a single retry loop be a mistake?
- Why retry 429 (quota exceeded) at all — doesn't retrying immediately
  guarantee the same quota error again? What does `wait_exponential` add
  that makes retrying 429 sometimes actually work?
- `main.py` now has a fourth `except` block, for `APIError`, mapped to
  `503`. Given that `service.py` *already* retried transient errors 3
  times before this exception could even reach `main.py`, what does
  reaching this specific except block actually tell you happened?

---

## Where this leaves us (end of Week 2)

The pipeline is now measured (eval), scales past one-at-a-time (batch),
remembers what it did (persistence), and survives the exact transient
failures observed live on the free tier (retry-with-backoff) — without
reaching for a second LLM provider or a heavier database than the
project's actual scale justifies.

Try the self-check questions above first, same as always.

---

# Week 3, Day 1 — a live run catches a bug 30 passing tests missed

**Files:** `service.py` (`_is_transient_provider_error`), `main.py`, `tests/test_service_retry.py`, `tests/test_api.py`

**What happened:** the daily quota reset overnight, so the first thing
done was re-run `eval/run_eval.py` for a clean baseline. It worked
(11/12 completed, 100% accuracy) — but the one failure's *exact error
string* didn't match what Phase 3's retry-with-backoff was written to
detect.

**The bug:** `_is_transient_provider_error` checked `isinstance(exc, APIError)`.
That's never what `_client.create()` actually raises. Instructor's own
internal retry loop catches *every* exception from the underlying call —
including ones it never actually shape-retried — and re-raises it as
`InstructorRetryException(...) from original_error`. So the real
`APIError` was always sitting one level down, in `exc.__cause__` — and
the retry-with-backoff built in Week 2, Phase 3, had **never once fired**,
in any real request, since the day it was written.

**Why the tests didn't catch it:** `test_service_retry.py` mocked
`_client.create` to raise a *raw* `APIError` directly — which is a
perfectly reasonable-looking mock, and 9/9 tests passed against it. It
just didn't match what `.create()` actually raises in real life. The
tests were internally consistent and completely wrong about the world
outside them.

**The fix:** check both the exception itself and its `__cause__`. Rewrote
the tests to raise the *actual* wrapped shape (confirmed live, by mocking
one level deeper — `_raw_client.models.generate_content`, the real
boundary Instructor itself wraps — and reading what came out).

**A second, related bug this exposed in `main.py`:** the exhausted-retry
case (a real 503 that survived 3 backoff attempts and still failed) was
landing in the *same* `except InstructorRetryException` branch as a
genuine shape/validation failure — both raise the same exception type —
and was being reported to the caller as `422 "Could not extract structured
data"` instead of `503 "provider unavailable"`. Fixed by inspecting
`exc.__cause__` inside that one `except` block.

**Self-check:**
- Why does mocking `_client.create` directly produce a *different*
  exception shape than mocking `_raw_client.models.generate_content`
  (the layer underneath it)? What is `_client.create` actually doing
  between those two points?
- This bug shipped, passed code review (such as it was), passed 9 unit
  tests, and sat untriggered through every request in Week 2 — because
  the failure mode it was meant to handle is inherently rare (transient
  provider errors) and nothing ever exercised it for real until this
  morning's eval run. What's the general lesson about testing failure
  paths that don't happen often, versus ones that happen on every
  request?
- The fix adds a second `isinstance` check on `exc.__cause__`. What
  happens to this detection logic if a future version of Instructor
  changes how it wraps exceptions — does anything here re-break silently,
  or does it fail loudly?

---

# Week 3, RAG — making the model consistent with its own past decisions

**Files:** `rag.py` (new), `db.py`, `service.py`, `main.py`, `tests/test_rag.py` (new), `tests/test_api.py`

**The problem this addresses:** Phase 1's eval already showed the model
can classify the same *kind* of merchant differently on different calls,
and has no way to know about local/unusual merchants it wasn't trained
on. Nothing forces it to agree with an earlier decision about basically
the same narration.

**The design decision made before writing any code:** don't reach for a
vector database. This project already persists every enrichment
(Phase 2, `db.py`). That table already *is* a knowledge base — it just
needed a vector on each row and a similarity search. Adding a dedicated
vector DB for a few hundred/thousand rows would be infrastructure the
project doesn't need yet, not correctness.

**How it works end to end:**
1. A new narration arrives. Before calling the LLM, it's embedded
   (`task_type="RETRIEVAL_QUERY"`) and compared by cosine similarity
   against every past row that has a stored embedding.
2. Matches above a similarity floor (0.70), capped to the top 3, get
   formatted into a short "here's how similar past narrations were
   classified" block and folded into the prompt.
3. After the LLM responds, the *new* narration is embedded again — this
   time with `task_type="RETRIEVAL_DOCUMENT"` — and that vector is stored
   alongside the row, so it becomes a candidate for future lookups.

**The `task_type` asymmetry is not cosmetic.** Gemini's embedding model
optimizes a "this is a document to be found later" vector differently
from "this is a query searching for something" — using the same
task_type for both silently produces worse similarity scores, with no
error to warn you. Confirmed by reading the actual API docs rather than
assuming both calls could just use the same default.

**Cold start, handled honestly:** an empty table (or a genuinely novel
narration with nothing similar enough) returns no examples, and
`build_context_block` returns `None` — the prompt falls back to exactly
the plain Week 1 version. There's no attempt to force in irrelevant
examples just because the feature exists.

**Graceful degradation, proven, not assumed:** both embedding calls
(retrieval and storage) are wrapped in their own try/except in
`_enrich_and_persist`. A test (`test_enrich_degrades_gracefully_when_embedding_call_fails`)
mocks `embed_text` to raise, and confirms `/enrich` still returns 200
with `context=None` — RAG is an enhancement layered on top of a working
system, not a new point of failure for it.

**Live proof, not just unit tests — and reported honestly both ways:**
- First attempt: seeded a fictional local vendor ("Chaiwala Express") as
  `food_delivery`, then sent a new, similar narration with and without
  the RAG context. Both came back identical — the model already got it
  right without help. This was reported as a genuine null result, not
  quietly dropped for a better-looking example.
- Second attempt, deliberately chosen from a case Phase 1's eval had
  already gotten wrong: seeded a past `"UBER TRIP PAYMENT"` row with
  `category="transfer"` (simulating a human correction), then sent a
  fresh, near-identical Uber narration. **Without** RAG context it
  classified as `"other"` (matching the original Phase 1 finding).
  **With** RAG context retrieving the seeded row, it classified as
  `"transfer"` — a clean, real demonstration that the model's output
  changed because of retrieved history, not because anything about the
  model itself changed.

**A loose end noticed, not yet chased down:** the Uber query actually
retrieved *two* seeded rows above the similarity floor (Uber and
Chaiwala), not just the Uber one — both cleared 0.70 even though they're
unrelated merchants. At 256 dimensions and this few real data points,
the similarity floor may be looser than it looks; worth revisiting once
there's enough real usage to tune `MIN_SIMILARITY` on data instead of by
eye.

**Self-check:**
- Why does `build_context_block` return `None` instead of an empty
  string for the no-examples case, and why does `service.py` check
  `if context` rather than `if context is not None` when deciding whether
  to inject the block into the prompt?
- `rag.py` duplicates `_is_transient_provider_error`'s logic as its own
  private `_is_transient`, instead of importing it from `service.py`.
  Given the two retry policies currently behave identically, what's the
  actual argument for the duplication rather than just importing it?
- The embedding column is stored as a JSON-encoded string on the same
  row, decoded and compared in a Python loop for every request. At what
  rough scale (rows, or requests/sec) would this genuinely stop being
  "fine for now" and become a real bottleneck — and what would you reach
  for first when it does?
- Both live tests seeded the "similar past narration" by hand before
  calling `/enrich`. What would have to be different about this feature
  for it to produce a genuinely useful example on someone's *very first*
  real narration, with no seeding at all?

---

# Week 4 — rate limiting the app against its own known quota

**Files:** `rate_limiter.py` (new), `config.py`, `main.py`, `tests/test_rate_limiter.py` (new), `tests/test_api.py`

**The motivation, sourced directly from Phase 1's own data:** the eval
run back in Week 2 discovered the free tier's exact limits by hitting
them live — 5 requests/minute, and a separate 20 requests/day. Phase 3's
retry-with-backoff already handles a transient 429 gracefully, but
retrying still spends a real, doomed API call to confirm something
already knowable in advance — and once the *daily* cap is spent, no
amount of backoff brings it back before tomorrow. Rejecting locally, in
front of the actual call, is strictly better for both the app and the
quota: instant, free, and the caller gets a real `Retry-After` instead of
watching three identical failures.

**The design:** a sliding-window counter over two independent windows
(60 seconds, 86400 seconds) that both must have room before a call is
allowed. Implemented as a `deque` of call timestamps per window — stale
entries are evicted from the front before checking whether there's room
for one more. Deliberately in-process, not Redis-backed: this service
runs as a single process, so a distributed limiter would be solving a
problem that doesn't exist yet — the same "don't build infrastructure
the current scale doesn't need" reasoning as choosing SQLite over a
vector database for RAG in Week 3.

**The one design choice that makes this properly testable:** the clock
is injected (`time_fn`, defaulting to `time.monotonic`), not read via a
bare `time.time()` call buried inside the class. A test proving "the
60-second window actually resets" doesn't need to sleep for a real
minute — it hands the limiter a fake clock and just moves it forward.

**Where the check is placed, and why there specifically:** inside
`_enrich_and_persist`, *after* RAG's retrieval embedding call but
*before* the generative `enrich_narration` call. RAG's embedding call
hits a different model/quota than the one Phase 1 actually measured —
counting it against these specific limits would be conflating two
different things that were never verified to share a cap.

**Reused, not reinvented, for the batch endpoint:** `/enrich/batch`
already isolates a per-item failure so one bad narration doesn't sink the
other 49. A `RateLimitExceededError` raised mid-batch falls into that
exact same per-item `except Exception` block, with zero new code — an
item that lands after the quota trips is just reported as that item's
failure, and the rest of the batch is unaffected.

**A deliberate departure from Week 3's "prove it live" habit, explained
rather than skipped quietly:** RAG's proof required a real API call,
because the claim being tested was about the *model's* behavior — no
amount of unit testing plain Python could show whether Gemini's output
actually changed. The rate limiter's claim is different: it's pure
sliding-window arithmetic with no model involved. A fake clock and a
mocked LLM prove this completely and deterministically; spending real,
finite API quota to re-prove arithmetic would be waste, not rigor.

**Self-check:**
- Why does the rate-limit check sit between the RAG retrieval call and
  the generative call, rather than at the very top of the route, before
  RAG runs at all?
- The limiter checks the per-minute window before the per-day window
  inside `acquire()`. Does that ordering change which `retry_after_seconds`
  value a caller sees when *both* windows happen to be full at once — and
  does that ordering choice actually matter to a real caller?
- `RateLimiter.reset()` exists only for tests. What's the actual argument
  for adding a method to production code whose only caller is a test
  fixture, instead of, say, constructing a fresh `RateLimiter` per test?
- This limiter lives entirely in one Python process's memory. What
  specifically would break if this service were ever run as two replicas
  behind a load balancer — and at what point would that actually become
  worth solving, versus staying a known, accepted limitation?

---

# Week 4, continued — correlation IDs, and a real bug found building them

**Files:** `correlation.py` (new), `main.py`, `tests/test_correlation.py` (new), `tests/test_api.py`

**The motivation:** requests now fan out into several internal calls —
RAG retrieval, the rate limiter, the generative call, a DB write — each
logging its own lines. Without something tying them together, reading
the logs for one specific request means guessing from timing alone which
lines belong together. This is the exact same problem the Java
ticketing-platform track solved with `CorrelationIdFilter` and Java's
MDC — same problem, different language's tools.

**The mechanism:** a module-level `contextvars.ContextVar` holds the
current request's correlation id. A `logging.Filter` subclass reads it
and stamps it onto every `LogRecord` as `record.correlation_id`, so the
format string's `%(correlation_id)s` always has something to read. A
FastAPI `@app.middleware("http")` reads an incoming `X-Correlation-Id`
header (or generates a UUID4 if absent), sets the ContextVar for the
duration of the request, and echoes the same id back in the response
header.

**Why no explicit cleanup, unlike Java's `finally { MDC.remove() }`:**
Java's thread-pool-backed servers reuse worker threads across requests,
so an MDC value left behind by one request leaks into whichever
unrelated request lands on that same thread next — that's exactly why
the Java version's cleanup is load-bearing, not defensive style. Python's
asyncio gives this isolation for free: Starlette runs each request in
its own Task, and a `ContextVar.set()` inside one Task never becomes
visible to a different, concurrently running Task. Same guarantee,
opposite reason — no shared, reused execution context to leak across
here in the first place.

**The real bug, found live, not by inspection:** the first version
attached the filter with `logging.getLogger().addFilter(CorrelationIdLogFilter())`.
This imported cleanly, read as obviously correct, and would have been
very easy to ship without ever noticing anything wrong — until the very
first `logger.info()` call from any module *other than* `main.py` itself
(which is to say: nearly every log line this project has ever written)
hit `KeyError: 'correlation_id'` inside Python's own logging internals.

**Why it actually breaks, mechanically:** `Logger.handle()` calls
`self.filter(record)` — using only the filters attached to the logger
that *originated* the call. Propagation up to an ancestor logger (via
`Logger.callHandlers`) calls each ancestor's *handlers* directly; it
never calls the ancestor's own `.filter()` a second time. So a filter
added to the root logger only ever runs for messages logged directly
via the root logger itself — every other logger's messages walk straight
past it. The fix: attach the filter to the *handler* instead
(`handler.addFilter(...)`) — `Handler.handle()` checks its own filters
for every record that reaches it, regardless of which logger it
originated from.

**How this was actually confirmed** (not assumed from reading the
docs): running `main.logger.info(...)` directly in a fresh interpreter
reproduced the exact `KeyError` with the original code, and produced
clean, correctly-formatted output after the fix — both checked by
actually running it, in that order.

**Self-check:**
- Python's logging module caught the `KeyError` internally and printed
  "--- Logging error ---" to stderr instead of raising it up to the
  caller. What does that failure mode mean for how likely this bug would
  have been to get noticed in a real deployment, versus a language where
  a broken format string raises immediately?
- The two regression tests for this bug build their own private logger
  hierarchy (`logging.getLogger("test_isolated_wrong_place_parent")`)
  instead of using the real root logger directly. What would have gone
  wrong if they'd used the real root logger the way the first reproduction
  attempt (informally, in a REPL) did?
- `correlation.py`'s `CorrelationIdLogFilter.filter()` always returns
  `True`. What would it mean, in Python's logging model, for a filter's
  `filter()` method to return `False` — and is there ever a legitimate
  reason *this specific* filter would want to?

---

# Week 4, continued — a /stats endpoint

**Files:** `db.py`, `rate_limiter.py`, `schemas.py`, `main.py`, `tests/test_db.py` (new), `tests/test_rate_limiter.py`, `tests/test_api.py`

**The motivation:** there was no way to answer "how is this doing" without
manually reading raw rows from `/enrichments` or the SQLite file directly.
`/stats` aggregates what's already persisted — total count, average
confidence, a per-category breakdown — plus a live peek at the rate
limiter's remaining headroom, all from data that already exists.

**Where the aggregation happens, and why it matters:** `get_category_counts`
and `get_total_and_average_confidence` use SQL `GROUP BY`/`COUNT`/`AVG`
directly, not "fetch every row and count them in Python." At this
project's current scale the difference is invisible; the habit of
pushing aggregation into the database rather than the application layer
is the part worth keeping regardless of scale.

**A small but real correctness detail:** `AVG()` over zero rows is SQL
`NULL`, not `0`. Reporting `average_confidence: 0.0` on an empty table
would actively mislead a caller into thinking there's data averaging to
zero, rather than no data at all. `get_total_and_average_confidence`
returns `None` in that case, and the response schema types the field as
`float | None` to make that distinction visible in the API contract
itself, not just in a comment.

**`RateLimiter.remaining()` — read without mutating:** exposing the rate
limiter's internal state for `/stats` needed a method that reports
headroom *without* recording a call the way `acquire()` does — checking
your remaining quota shouldn't itself spend quota. It still evicts stale
entries first, so it reports the *current* truth rather than a stale
count from whenever `acquire()` was last called.

**Verified live, on the actual empty-table case:** ran a real instance
and hit `/stats` cold — `total_enrichments: 0`, `average_confidence: null`,
`category_breakdown: []`, full rate-limit headroom (`5`, `20`) — matching
exactly what the unit tests assert for the same starting state.

**Self-check:**
- Why does `get_category_counts` order by count descending in the SQL
  query itself, rather than sorting the already-small result list in
  Python after fetching it?
- `RateLimiter.remaining()` and `acquire()` both call `evict_stale()`
  under the same lock. What would go wrong — or would anything go wrong
  at all — if `remaining()` didn't take the lock, on the theory that it's
  "just reading"?
- The `/stats` response embeds live rate-limiter state (headroom that
  changes with every `/enrich` call) inside the same response as
  historical DB aggregates (which only change on a successful save).
  Is mixing "live" and "historical" data in one response a reasonable
  design, or does it deserve to be two separate endpoints — and what
  would the actual argument be, either way?

---

# P2 — Policy RAG: retrieval over documents, citations earned in code

**Files:** `chunker.py` (new), `policy_ingest.py` (new), `s3_store.py`
(new), `models.py` (Citation), `db.py` (PolicyDoc + PolicyChunk),
`rag.py`, `service.py`, `main.py`, `eval/policy_seeds.json` (new),
`tests/test_chunker.py`, `tests/test_policy_ingest.py`,
`tests/test_policy_api.py`, `tests/test_policy_retrieval.py`,
`tests/test_s3_store.py` (all new)

**The shift from P1's RAG:** Week 3's RAG retrieved the service's *own
past enrichments* — self-retrieval, no new data entering the system. P2
retrieves from *documents someone ingested*: policy text that is chunked,
embedded, stored, and then woven into the `/enrich` prompt as a second,
separately-labeled context block ("applicable policy excerpts" vs
"similar past classifications"). Same cosine code in `rag.py` reads both,
because both stores persist embeddings in the same JSON-encoded shape —
a deliberate reuse, not an accident.

**Chunking is a pure function, and that's the whole design:**
`chunk(text, chunk_size, overlap) → list[Chunk]` takes no DB, no
network, no config object. Every boundary condition (empty input,
whitespace-only, exact-fit final chunk, overlap ≥ chunk_size rejected)
is a plain unit test that runs in microseconds. The API layer was not
allowed to touch the chunker until those tests existed. Fixed-size +
overlap, not semantic chunking — the same anti-overengineering rule as
"SQLite over a vector DB": reach for the clever version only when the
eval proves the boring version is losing accuracy.

**Idempotent-by-checksum ingest:** `POST /policies/ingest` hashes the
incoming content. Same `doc_id` + same checksum → `unchanged: true`, no
re-embedding, no quota spent. Same `doc_id` + different checksum →
replace (old chunks cascade-deleted via the FK). This is the same
idempotency instinct as the ticketing track's consumer dedup, applied at
the point where re-running an ingest script is the *expected* usage
pattern, not an error.

**S3 backing is optional and off by default:** an empty
`POLICY_S3_BUCKET` means raw docs simply aren't backed to S3 and
`source_uri` stays NULL — the feature degrades to "SQLite holds
everything," which is exactly what dev needs. Tests run against `moto`'s
mock S3; the real bucket is Rajat's to create (standing rule 3-2 — this
codebase wires boto3 but never creates AWS resources).

**The P2 headline — citations are earned, not decorated:** the response
schema gained `policy_citations: list[Citation]`, but the LLM does not
get to decide what goes in it. `_enrich_and_persist` *overwrites*
whatever citations the model emitted with ground truth: only the chunks
that were actually retrieved and actually placed in the prompt. The
regression test `test_llm_provided_citations_are_overwritten_not_appended`
pins this — a model hallucinating a plausible-looking citation cannot
smuggle it past the code. Hallucination fixed by architecture, not by
prompt-engineering pleas.

**Degrade, never fail:** policy retrieval failing (embedding down, empty
corpus) logs and proceeds without policy context — `/enrich` still
returns 200 with empty citations. Same rule as Week 3's RAG: a broken
retrieval path must never turn a working classification into a 500.

**Where this landed:** 128 tests green at P2 close (up from 68), the
golden dataset grew 5 policy-driven cases seeded from
`eval/policy_seeds.json`, and the live before/after classification-flip
proof was deferred to a Rajat-driven run because it burns real Gemini
quota — the mocked contract test covers the code-side invariant
meanwhile. Honest deferral, documented, not skipped quietly.

**Self-check:**
- The chunker rejects `overlap >= chunk_size` with a ValueError instead
  of clamping it. What infinite-loop shape is that guard actually
  preventing, and why is failing loud better than clamping here?
- Re-ingesting a changed doc replaces all its chunks rather than diffing
  old vs new chunks and updating only what moved. What would diffing buy,
  what would it cost, and at what corpus size does that trade flip?
- The citation overwrite happens in the service layer, *after* the LLM
  call returns. Why is validating citations with a Pydantic validator on
  the response model (reject if unknown chunk id) a weaker design, even
  though it "catches" the same hallucination?
- `source_uri` is nullable and S3 is optional. If the bucket is
  configured but the S3 PUT fails mid-ingest, what *should* happen to
  the chunks already embedded — commit without the backing, or roll
  back? What does the degrade-not-fail rule say, and does it even apply
  to an ingest (vs a read) path?

---

# P3 — Knowledge assistant: auth, memory, and eval as a system

**Files:** `auth.py` (new), `scripts/create_api_key.py` (new),
`chat_service.py` (new), `db.py` (chat_sessions, chat_turns, eval_runs,
eval_results), `schemas.py` (ChatReply), `main.py`, `eval/run_eval.py`,
`tests/test_auth.py`, `tests/test_chat_api.py`, `tests/test_chat_llm.py`,
`tests/test_eval_history.py`, `tests/test_eval_logic.py` (all new)

**Auth first, chat second — ordering as a design decision:** the chat
endpoints did not exist for a single commit without
`Depends(auth.require_api_key)` on them. "Add auth later" is how an
unauthed API reaches prod; building the auth layer on Day 2, before any
chat route, made auth the default posture every later route inherits
for free.

**What the auth actually does, and the three deliberate choices in it:**
keys are stored as sha256 hashes — a leaked DB leaks no usable keys.
Comparison goes through `hmac.compare_digest`, not `==` — a string
compare that short-circuits on the first differing byte leaks, through
timing, how much of a guessed key was right. And a *missing* key and a
*wrong* key both return 401 with the *same* body — a different message
for "key format recognized" would confirm to an attacker that they're
getting warmer. Key creation is a CLI script, not an HTTP endpoint: an
endpoint that mints keys needs auth, which needs a key, which needs the
endpoint — the bootstrap circle is broken by stepping outside HTTP
entirely.

**Existence-hiding on 404:** "no such session" and "session exists but
belongs to a different key" return the identical 404 body. If those two
cases were distinguishable (404 vs 403), an attacker with any valid key
could enumerate which session UUIDs exist by watching status codes.
Same pattern as `/policies/{id}` — by P3 this is a codebase-wide
convention, not a per-route choice.

**Stub before LLM — Day 3's `[stub-echo]` answer:** the session/turn
plumbing (UUIDv4 ids, FK CASCADE, role CHECK constraint at the DB
level, memory cap) was proven with a deterministic echo responder
before any real LLM call entered the path. When the real integration
landed on Day 4, every failure could only be in the new code — the
plumbing already had green tests. Cost and flakiness enter the system
one layer at a time.

**The chat prompt is built from three sources, with one embed:**
`chat_service.answer_message` takes the last N=6 turns (window memory —
the simplest of the three memory strategies, chosen because nothing yet
justifies summary- or vector-recall memory), plus retrieved enrichments,
plus retrieved policy chunks. The user message is embedded *once* and
that one vector searches both stores — two retrievals, one quota spend.
`ChatReply.cited_enrichment_ids` / `cited_policy_chunk_ids` are then
overwritten from retrieval ground truth — the P2 rule, applied to its
second surface, with its own regression test
(`test_llm_provided_citations_get_overwritten_from_ground_truth`). The
LLM chooses the answer; the service chooses the citations.

**Eval graduated from a script to a system:** `run_eval.py` still prints
and still writes its dated JSON report, but now also persists an
`eval_runs` row + per-case `eval_results` rows. Persistence is
deliberately non-fatal — a DB hiccup must not kill an eval run that
just spent real API quota. `GET /eval/history` reads it back in two
modes from one endpoint: no params → per-case pass-rate rollup across
every run; `case_id=` → that case's newest-first history with latency.
This is the same "observability persisted alongside expensive ops"
shape the ticketing track's outbox established, and the pattern P4's
queue-depth/DLQ metrics will replicate.

**Where this landed:** 168 tests green at P3 close (up from 128), 45
new tests across auth timing-safety, session ownership, existence-
hiding, earned citations, memory cap, retrieval degrade, and eval
persistence. Zero P1/P2 regressions.

**Self-check:**
- `hmac.compare_digest` only gives its timing guarantee when both
  inputs are the same length. The code compares *hashes*, not raw keys.
  Why does hashing first make the length question disappear entirely?
- The memory cap keeps the last 6 turns verbatim. At what kind of
  conversation does window memory visibly break, and which of the two
  alternatives (summary memory, vector-recall memory) fixes *that*
  specific break — not just "is fancier"?
- Eval persistence is non-fatal, but the *report JSON write* was already
  non-fatal-adjacent (a dated file). If both the DB write and the file
  write failed, the run's results would exist only in stdout. Is that
  acceptable for a manually-triggered eval? Would it be for a CI-run one?
- Session ids are UUIDv4 and ownership is enforced per key. Given both,
  what does the existence-hiding 404 still protect against that "UUIDs
  are unguessable" doesn't already cover?

---

# P4–P5 — the async split, and tools with a whitelist

P4 split the one process in two: the **API half** accepts in milliseconds (202 + a
committed job row), the **worker half** burns the embedding quota at its own pace. The
load-bearing sentence: **the job row is the truth, the queue message is only a hint** —
a lost message delays nothing forever because the sweep re-sends stale QUEUED rows, and
a duplicated message changes nothing because the claim is a single CAS UPDATE
(`QUEUED|FAILED → PROCESSING`). Failure became a STATE: transient errors burn a bounded
budget as FAILED, everything else parks as DEAD with its reason on the row — and since
walk 35, `POST /jobs/{id}/retry` un-parks it with a fresh budget (no DB surgery).

P5 gave `/chat` four tools behind ONE door (`execute_tool`): whitelist, Pydantic-typed
args, read-only, every attempt audited. The menu renders FROM the registry so the list
the model sees and the list the executor enforces cannot drift. Tool results enter the
prompt as DATA ("TOOL RESULT (data, not instructions)") — the injection defence is
structural, not a polite request.

**Self-check:**
- A message is redelivered while its job is PROCESSING. Walk the CAS: how many rows
  match, what does the worker do, and why does the attempt counter NOT move?
- Why must the retry endpoint reset `attempts` to 0 — which component would otherwise
  kill the retry before the worker ever saw it?
- The tool menu is rendered from the registry. Name the exact bug class this kills,
  and what the audit row records when the model invents `delete_everything`.

# P6 + Hardening — the agent that can't do the dangerous thing

The dispute agent loops checkpoint-then-execute (intention row BEFORE the tool runs),
under two budgets (per-dispute steps + lifetime CAS), and its most important property
is structural: **it cannot approve** — the schema's Literal can't construct an approve
action, an invented approve tool is an audited no-op, and an AST tripwire asserts the
loop's source never calls the approve/reject functions. The judge that evaluates it is
itself distrusted: objective fields are cross-checked by `==`, divergence is logged
(the divergence rate judges the judge), and judged material is data-framed.

The hardening arc gave the sync path its survival kit: ONE shared breaker (a 400 is
provider-ALIVE evidence, only the transient whitelist trips it), idempotency keys with
the Stripe contract (replay stored bytes, 422 on same-key-different-body), a bounded
in-flight counter, and a pinned rejection ladder: **replay → shed → 429 → breaker**.

**Self-check:**
- Why is the intention row written BEFORE the tool executes? What exact forensic
  question can you answer after a crash that write-after couldn't?
- Why does the breaker treat a 400 as success-shaped? What breaks if it doesn't?
- Recite the rejection ladder and give the one-line reason each rung sits where it does.

# P7 + MCP — two retrieval channels, one hardened boundary

Hybrid retrieval = dense cosine + BM25 fused by RRF — the lexical channel catches the
exact-token questions embeddings blur, and it costs zero embeds, so retrieval SURVIVES
an embedding outage (rows saved during one are even resurrected by their tokens).
Telemetry writes every wire attempt as a row (`llm_calls`), and the router picks models
per surface with a one-attempt fallback chain that only fires on provider-down — an
OPEN circuit skips it (same vendor, shared fate). MCP then exposed the platform to
EXTERNAL agents as a **new transport over the already-hardened boundary**: an outside
client gets exactly what a prompt-injected internal agent gets, plus a per-key token
bucket at the door.

**Self-check:**
- RRF fuses RANKS, not scores. Why does score-mixing fail across channels whose score
  distributions differ, and what does k=60 do to a #1-vs-#3 disagreement?
- Why does an OPEN circuit skip the fallback chain here, and what per-vendor change
  would flip that decision?
- Tool error vs protocol error on MCP: who recovers from each, and why must they
  never share an encoding?

# P8 + the feature walks — the delivery arc, and signals from data you already hold

P8 shipped no feature: zero-secret CI (tests gate commits), deliberate evals (they gate
releases), compose running BOTH halves, a zero-quota smoke that ASSERTS a 401, and the
go-live runsheet. The walk features meanwhile built an insights family on pure reads —
recurring (cadence), stopped (silence vs own cadence), duplicates (gap vs own cadence),
new-payee (first canonical sighting + the day-one guard) — plus the semantic cache with
its invalidation ladder and kill-switch, PII redaction ahead of every downstream, and
SSE progress streaming that deliberately streams WORK, not tokens.

**Self-check:**
- Each insight signal is a ratio against the payee's OWN rhythm, never an absolute.
  Take any two signals and show the false positive an absolute threshold would create.
- Why does the smoke test treat a 200 on a gated route as WORSE than a 500?
- "Streaming is a contract decision, not a UX decision" — reconstruct the argument
  from the earned-citations rule alone.

---

Try the self-check questions above first, same as always.
