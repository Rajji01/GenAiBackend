# GENAI.md — GenAI-role interview prep

**Pillar 2 of 4.** Grows each self-walk. See [`README.md`](README.md) for the dual mandate.

The project already *contains* the answers — this file pulls them into **interview shape**
(the way the question actually gets asked) instead of code shape.

> **Anthropic-course lesson Qs** live in one common file: `anthropic-course/INTERVIEW.md`
> (first request, multi-turn, system prompts, …). Reference it, don't copy it here.

> **Study/revision layer:** [`GENAI_STUDY.html`](GENAI_STUDY.html) (added 2026-11-11) — basics→advanced
> ladder, 24 cards with easy-way descriptions + diagrams + dry-runs + "interview mein bol" one-liners.
> Padhai wahan; role-shaped Q-map yahan.

> **No duplication:** the granular per-day Qs live in
> `narration-enrichment/NARRATION_STUDY.html` (rule §3-11). This file holds the **big,
> cross-cutting, "design/debug this" questions** an interviewer actually opens with, and
> links down to the STUDY entries for detail.

---

## Topic map — what's asked ↔ what's built

| Interview topic (how it's asked) | Built in | The crisp answer anchor |
|---|---|---|
| **"How do you get structured output reliably from an LLM?"** | P1 | Instructor + Pydantic schema as the contract; retry only on malformed; the `InstructorRetryException`-wraps-everything bug (live-caught) → inspect `__cause__`, not the blanket |
| **"Design a RAG system."** (2026's #1 AI system-design Q) | P1-W3, P2, P7 | self-RAG → policy RAG w/ chunking + **earned citations** → **hybrid BM25+dense, RRF-fused**; retrieval survives an embed outage · course pipeline walkthrough: [L21](../anthropic-course/concepts/21_rag_pipeline.md) |
| **"How do you stop hallucinated citations?"** | P2 D5, P3 D4 | earned-not-decorated: code overwrites LLM-provided citations from ground truth; regression-tested on both surfaces — the LLM *cannot* smuggle one past the code |
| **"How do you evaluate an LLM app / gate a deploy?"** | P2/P3/P6 | golden dataset → eval-as-a-system (`eval_runs`/`/eval/history`) → **LLM-as-judge** + **fail-closed threshold gate** (exit 1 on fail); the judge's judge = divergence rate |
| **"Tool / function calling — design + guardrails."** | P5 | whitelist registry, Pydantic-typed args as the gate, bounded loop + forced-final, **no tool sums money**, earned tool-trail, prompt-injection = data-not-instructions framing |
| **"When do you reach for an agent — and when NOT?"** | P6 | the 3-condition when-NOT-to-agent framework (P4 ingestion is the deliberate counter-example); checkpoint-then-execute; dual budgets; safe-default-escalate; structural human gate |
| **"Multi-model / routing / cost."** | P7 | per-surface model via config; narrow fallback chain (fires only on provider-down); open circuit skips fallback; token telemetry + budget shout |
| **"Async ML pipeline / idempotency / exactly-once."** | P4 | API+Worker split; job-row-is-truth + message-is-hint; CAS claim = idempotent consumer; retry budget → DEAD; DLQ vs DB-DEAD; recovery sweep; backpressure |
| **"Observability for an LLM app."** | P1/P4/P7 | correlation IDs (ContextVar); `/stats`, `/ops/ingest`, `/ops/llm`; token-spend telemetry; PII-at-DEBUG; degrade-not-fail everywhere |
| **"Production failure modes for LLM systems."** | Hardening (P5.5) | 10-class catalog (retry storm, metastable overload, poison pill, dual write, gray failure…) → circuit breaker, idempotency keys, load shedding, chaos suite |
| **"Expose your platform's tools/context to an external agent (MCP)."** | MCP arc (§3H) | hand-rolled MCP JSON-RPC core over the P5 registry; **the blast-radius answer** below is the FDE-separating one |

---

## MCP — exposing a platform over the Model Context Protocol

**Q it answers:** *"What is MCP and why does it matter?"* / *"You added an MCP server —
what's the security model?"* / *"How do you expose your tools to a customer's agent?"* —
the 2025 hot GenAI/agentic interview topic, and the FDE-shaped one.

**One-line what:** MCP (Model Context Protocol) is JSON-RPC 2.0 between an LLM *host*
(Claude Desktop, Cursor, a customer app) and a *server* (you). The server advertises three
primitive kinds — **tools** (`tools/list`, `tools/call`), **resources** (`resources/list`,
`resources/read`), **prompts** (`prompts/get`) — and the host's model decides when to use
them. Handshake: `initialize` → `notifications/initialized` → the client may call.

**The FDE-separating answer (memorise this shape):** *"An MCP client is untrusted code I
don't control. The moment I expose a tool over MCP, that client is a new injection + abuse
surface. So I made MCP a **new transport over an already-hardened boundary, not a new
boundary** — an external MCP client gets exactly the blast radius a prompt-injected internal
agent already had, no more."* The inherited guards:

| Guard | Inherited from | How MCP reuses it |
|---|---|---|
| **Whitelist** | P5 `execute_tool` (the only door) | `tools/call` routes straight into it; a name not in the registry = a tool-error, never execution |
| **Typed-args gate** | P5 per-tool Pydantic model | `tools/list.inputSchema` = `args_model.model_json_schema()`; bad args die in validation |
| **Read-only** | every registry fn is a `SELECT` | there is **no MCP method that writes** — structural, the P6 human-gate proof shape; a barrage test asserts every table unchanged after hostile calls |
| **Auth** | P3 `X-API-Key` → `require_api_key` | remote (HTTP) `tools/call` needs a resolved key; local stdio = transport-is-the-boundary |
| **Cost/abuse** | P7 telemetry + Hardening rate-limit/shed | an MCP client flooding a tool hits the SAME limiter — no unmetered side door |
| **Injection framing** | P5 "results are data, not instructions" | every result is `json.dumps` of a typed query; no free-text passthrough |

**The one distinction interviewers probe — tool error vs protocol error:**
- Bad **tool** (unknown name, bad args, fn raised) → MCP `{content, isError:true}` — the
  client's *model* sees it and recovers. The transport was used correctly.
- Bad **protocol** (unknown method, missing `name`, malformed envelope) → JSON-RPC
  `-32600/-32601/-32602` *error object* — the transport itself was misused.
- Confusing them breaks the client: a model that gets a `-32601` for a typo'd tool name
  can't recover; a transport that gets `isError:true` for a malformed envelope hangs.

**"Multi-model platform / MCP with one vendor — honest?"** The router/fallback/telemetry
trio + MCP server prove the *seams* are real single-vendor (per-surface routing is config,
fallback slots a second model in, MCP exposes the registry) — what they cannot prove until a
second provider key / a live Claude-Desktop drill exists is the *live* behaviour. Name both
halves; the code shows exactly what slots in where with zero refactor.

**Honest gap to name:** the hand-rolled core implements the wire format (proves understanding,
no dep — §3-7); the real stdio/HTTP transport shell + the `mcp` SDK's `FastMCP` + a live
Claude-Desktop connection are the deployment leg (Rajat's `pip install mcp`). Anchors:
`narration-enrichment/mcp_server.py`, `MCP_DESIGN.md`.

---

## How an LLM actually generates text (+ what an "embedding" really is)

**Q it answers:** *"Explain how an LLM produces the next word"* / *"What is an embedding?"* /
*"Why is LLM output non-deterministic and how do you handle it?"* — all classic GenAI-role openers.

**The pipeline:** `text → tokens → initial embeddings → contextualization → output layer →
probabilities → sampling → next token` → (repeat, autoregressive).

**1. Contextualization (self-attention).** Each token starts as a context-free vector (lookup).
Then many transformer layers let each token *attend to its neighbours* and adjust its vector to the
in-context meaning. "river **bank**" vs "cash **bank**" — same start vector, pulled apart by the
surrounding words. The final vector at each position = "this word's meaning *in this sentence*."

**2. Generation (output layer + sampling).** The last position's contextualized vector is scored
over the whole vocabulary → **softmax** → a probability per possible next token. The model does
**not** always take the argmax — it mixes probability with **controlled randomness** so text reads
natural, not robotic. Knobs: **temperature** (0 = deterministic/argmax; ~0.7 = natural; high =
creative/risky) and **top-p / top-k** (only sample from the top candidates). Pick one → append →
run the whole pipeline again for the next token.

> Analogy: contextualization = a word listening to the room to fix its meaning; generation = a
> *loaded die* — same faces, probable words weighted bigger, but you still roll (hence variety).

**The clarity that signals seniority — two different "embeddings" in this repo:**

| | RAG embedding (what I use for retrieval) | In-LLM embedding (the pipeline above) |
|---|---|---|
| Model | `gemini-embedding-001` (separate model) | inside the generative Gemini |
| Output | **one** vector per text, for cosine similarity | a contextualized vector per token |
| Used in | P1-W3 self-RAG, P2 policy RAG, P7 hybrid | producing the enrichment/chat text |

Same "embedding + attention" idea, **different job** — conflating them is a common miss; naming the
split is the senior answer.

**Grounded in my project — temperature ↔ idempotency (the real bridge):**
- `/enrich` needs a deterministic JSON (merchant/category) → run it at **low temperature**, else the
  same input yields different output.
- But an LLM is **still** non-deterministic by construction (that "controlled randomness" above) →
  that is exactly *why* I built **idempotency keys** (Hardening H3): "a nondeterministic LLM ⇒
  idempotent must mean ONE canonical stored answer, replayed verbatim." The generation step's
  randomness is the root cause the idempotency design defends against. 🔗 `circuit_breaker`/`H3`.

## LangChain fluency — speak it, even though this repo was built raw

**The framing (say this in interviews):** *"I built the RAG / tool-calling / agent / memory
primitives from scratch (Instructor + Pydantic + raw Gemini) rather than reaching for LangChain —
so I understand exactly what the framework abstracts, and I can pick it up or decide against it on
evidence."* Building the primitive > using the wrapper. Almost every LangChain concept has a
shipped counterpart here — this table lets you answer a LangChain question in LangChain's vocabulary.

| LangChain concept | What I built (this repo) | Interview point |
|---|---|---|
| LLM integrations (OpenAI/Claude/Gemini/Llama) | `model_router.py` — per-surface model, cached clients, fallback chain | I built multi-provider routing + fallback, not just a wrapper call |
| Prompt templates / structured output | Instructor + Pydantic schema-as-contract; **earned citations** | My structured output *can't* smuggle a hallucinated citation — code enforces it |
| Chains / LCEL / Runnables | plain composed Python in `service.py` / `chat_service.py` | LCEL is sugar over function composition; I compose explicitly + test each step |
| Memory management | P3 `chat_sessions`/`chat_turns` + memory-cap N=6 | I chose the cap + schema deliberately; no hidden buffer growth |
| Tools / function calling | P5 `tools.py` — whitelist registry, Pydantic-typed args, single door | my tool layer is read-only + injection-defended by construction |
| Agents / AgentExecutor | P6 `dispute_agent.py` — bounded loop, checkpoint-then-execute, dual budgets | I control the loop + the human gate structurally, not via a framework default |
| Document loaders | P2 policy ingest (PDF/text) + S3 backing | loaders are I/O; the hard part (chunking + grounding) I own |
| Text splitters / chunking | P2 `chunker.py` (pure function) | testable chunking, not a black-box splitter — strategy menu + traps: course lesson [`19_chunking.md`](../anthropic-course/concepts/19_chunking.md) |
| Embeddings & vector stores (FAISS/Chroma/Pinecone/Qdrant) | `gemini-embedding` + cosine over SQLite + P7 BM25 hybrid | **deliberate** §3-7 call — no vector DB until scale needs it; pgvector planned (P7-AWS) |
| RAG | P2 policy RAG + P7 **hybrid BM25+dense (RRF)** + earned citations | production-grade RAG incl. survives-embed-outage, not a tutorial chain |
| LangGraph / multi-agent | single agent loop (P6); multi-agent = future | honest: I have the loop, not the graph framework (yet) |
| LangSmith (eval/tracing) | eval-as-a-system (`eval_runs`, LLM-as-judge, threshold gate) + `telemetry.py` + `/ops/llm` + correlation IDs | I built the observability LangSmith sells — self-hosted |
| Best practices (latency/token/cache/security) | Hardening arc + P7 token telemetry + prompt-injection defence | I hit these as real prod problems, with code |

**Honest gaps to own (don't bluff):** hands-on LangChain/LangGraph/LangSmith *themselves*, and
named vector stores (Pinecone/Chroma/FAISS/Qdrant). Close-if-needed (Rajat's call): port the RAG
Q&A slice to LangChain+LangGraph for a "hands-on" line — see JARVIS_CHAIN §2. Backlog, not urgent.

## Retrieval evaluation — recall@k + MRR (shipped — `retrieval_eval.py`, Walk 7)

**The question:** *"how do you know your RAG retriever works — and that hybrid actually beat dense?"*
The answer must be a **number from a harness**, not a vibe. Shipped: `retrieval_eval.py` (pure,
code-graded — rank arithmetic, no model in the loop, deterministic, free, CI-able) + a 5-case golden
set + `eval/run_eval_retrieval.py` binding it to the real channels.

**The beats interviewers probe:**
- **Why eval retrieval separately from generation?** Generation quality is CAPPED by retrieval — if
  the right chunk never enters the prompt, nothing downstream can recover it (earned-citations makes
  that structural). So retrieval gets its own upstream, cheaper eval; the LLM-judge eval (P6) sits
  downstream. **Code-graded vs model-graded is itself the interview distinction:** rank math needs no
  judge; faithfulness does.
- **recall@k vs MRR** — recall@k = "did the relevant docs make the top-k (the prompt)?"; MRR = "how
  HIGH was the first hit?" Position-blind vs position-sensitive; MRR reads past k, so "right doc,
  ranked too low" stays diagnosable. **Macro-average** so one easy query can't paper over a hard one.
- **Golden-set hygiene** — cases name relevant rows **by content** (substrings → ids resolved at run
  time, portable across DBs); an empty/unmatchable relevant set **raises** (a dataset bug must fail
  loudly, or every retriever scores perfectly on it).
- **The P7 thesis in numbers** — the exact-token case (long UPI digit run): dense blurs it, BM25
  nails it; the semantic case reverses; **hybrid (RRF) covers both blind spots** → recall 1.0 where
  each single channel scores 0.5 (pinned in `test_retrieval_eval.py`).
- **Cost honesty** — the BM25 channel evals for FREE (no embedding); dense/hybrid cost one live embed
  per case (`--channels all` = Rajat's quota call, rule 3-6). Offline-free + live-gated split is the
  prod-shaped answer.

## CI/CD for an LLM system — tests gate commits, evals gate releases (P8, Walk 36)

**The interview question:** *"your product's core is a nondeterministic model — what does your
CI even prove?"* The answer is a **two-gate split**, and this repo ships both halves:

- **Gate 1 — the correctness gate (CI, every commit, free):** 468 tests with the LLM/embedding
  **mocked at the boundary**. They prove the *contract around the model*: auth posture, earned
  citations overwritten in code, budget CAS, breaker trips only on the transient whitelist,
  idempotent replay, the agent structurally can't approve. None of that needs a real model —
  and because the suite needs no key, no network, no Docker, **CI holds zero secrets** (the
  workflow that can't leak a key is the one that never has it). A green CI + a terrible
  product is possible — CI proves the cage, not the animal.
- **Gate 2 — the quality gate (evals, deliberate trigger, priced):** the 5 harnesses
  (enrichment golden set, dispute judge, retrieval recall@k/MRR, faithfulness, policy cases)
  burn real quota, move with the provider, and the model-graded ones need **calibration before
  they gate anyone** (Walk 10). They run before a release or a prompt/model change — threshold-
  checked, fail-closed via exit codes — never per-commit. Per-commit evals = flaky, slow,
  secret-holding, quota-bankrupt CI.

**One-sentence close:** *"deterministic tests block merges; priced, probabilistic evals block
releases — mixing the two gates breaks both."* Design: `narration-enrichment/P8_DESIGN.md` §3–4.

**The capstone story (P8 closed, walk 41):** the rehearsable "my capstone was the DELIVERY
arc" paragraph + its fallback one-liner live in `P8_DESIGN.md` §8 — built for the "walk me
through your project" opener: platform-exists → the two-gate line → zero-secret CI (green on
its first real run) → compose + zero-quota smoke (the 401 assert) → the go-live runsheet →
the honest authored-vs-run boundary. Rehearse it as the 60-second version of the FDE anchor
scenario.

## Safe change management for an LLM system — shadow + prompt versions (walks 121–122, cloud-port)

The interview shape: *"your tests mock the LLM, so a model swap or a prompt edit keeps CI
green while production quality silently moves. How do you manage change?"* The answer is a
pair of shipped primitives — one per silent-regression source:

**Model changes → shadow mode** (`shadow.py`, `GET /ops/shadow`). The candidate model
auditions on live traffic post-response: same redacted narration, same retrieval context,
answer never served, agreement verdict persisted. The experiment structurally cannot cause
an incident (never raises, breaker untouched, own daily cap, deterministic sampling). Full
rollout ladder: `FDE.md` S14 — offline eval → shadow → judge the disagreements → env-var
flip → rollback.

**Prompt changes → content-derived versions** (`prompt_registry.py`). A template registers
itself and its version IS its sha256 prefix — editing the text is the bump, forgetting to
bump is impossible (the idempotent-by-checksum move applied to prompts). Telemetry stamps
the version on every `llm_calls` row, so each output is traceable to **(model,
prompt_version)** — the pair a quality regression bisects over. `/ops/llm` shows versions
seen today next to the registry's current ones: two versions on one surface in one day =
a prompt deploy happened mid-traffic, there's your changepoint.

The one-liner that lands: *"version what you deploy (the template), not what varies per
call (the rendered prompt) — and stamp it where the money is spent (the call log), not in
a doc."* Named tools in this space, for fluency: LangSmith / PromptLayer / MLflow prompt
registry — we built the 60-line core they wrap. The third leg (changes NOBODY makes —
vendor updates, traffic shifts) is the drift monitor: `HLD.md` H25's five-layer pyramid.

## Query rewriting — the retrieval-quality ladder (shipped, Walk 51 — `_rewrite_query`)

**The problem:** users ask conversationally ("wait, how much did that food place charge me??");
retrieval matches declaratively ("Swiggy food delivery charges"). Embeddings blur some of the gap;
BM25 none of it. **The ladder (recite it, defend your rung):**
1. **Query rewrite (shipped):** one small LLM call turns the question into keyword-bearing search
   text. Cheap, provider-agnostic, helps BOTH channels (dense + BM25).
2. **HyDE:** generate a hypothetical ANSWER document and embed THAT (answers live nearer answers
   in embedding space). Costs more tokens, helps dense only — the named next rung, not built.
3. **Multi-query:** N rewrites fused by RRF (the walk-7/P7 math reused). N× the call cost — for
   when recall@k says one rewrite isn't enough.

**The three shipped design beats (the interview meat):**
- **Rewrite feeds RETRIEVAL ONLY** — the prompt, memory, and persisted turn keep the user's
  ACTUAL question (test-pinned: the rewritten text appears in the embed call, never in the
  prompt). The model answers what was asked; retrieval just searches smarter — mixing these
  rewrites the user's intent.
- **Degrade-not-fail, structurally:** circuit open / provider error / junk output → `None` → the
  original text searches. A retrieval-quality lever must never become an availability liability
  (and the rewrite call gets `max_retries=1` — a nicety never deserves the full retry budget).
- **Ships OFF** (`CHAT_QUERY_REWRITE=false`, the Card-8 rule): it adds an LLM call per message —
  a cost lever flips ON deliberately, after the retrieval eval (walk 7) shows the recall win on
  THIS corpus, not because a blog said HyDE is cool (§3-7). **The gate is now RUNNABLE (walk 63):**
  `eval/run_eval_retrieval.py --rewrite` measures every channel twice — raw query vs rewritten —
  using the SAME production `_rewrite_query` the chat path uses; flip the flag only if the `*_rw`
  rows win. Eval-gated adoption went from a sentence to a command.

## Context assembly — what goes in the prompt, in what order, under what budget (walk 78)

**The question:** *"you have retrieval, history, examples, and rules — how do you actually
BUILD the prompt?"* Most candidates answer "concatenate them". The senior answer is that
context assembly is a BUDGETED, ORDERED, TRUST-LABELED pipeline:

1. **Order is policy.** This repo's chat prompt: system rules first (the contract — incl. the
   data-not-instructions rule), then retrieved policy/context blocks, then similar-example
   blocks, then capped history, then the user's ACTUAL question last. Instructions the model
   must obey sit where they're hardest to override; untrusted retrieved text sits in the
   middle, explicitly framed as data. (Framing is load-bearing: the injection tests prove
   retrieved text can't instruct its own consumer.)
2. **Every section has a CAP, so the sum has a ceiling.** TOP_K=3 retrieval (judged at the
   depth the prompt actually uses — the eval's k matches it), memory cap N=6 turns,
   MAX_NARRATION_CHARS at the door (both doors — the batch loophole walk). The prompt's worst
   case is therefore ARITHMETIC, not hope: no input can blow the context window or the bill.
   Uncapped history is the classic failure — a long chat silently evicts the system rules or
   409s at the provider.
3. **What leaves the window is GONE — say the upgrade honestly.** N=6 means turn 7 forgets
   turn 1; the ladder is cap → summarize-the-evicted (one cheap call, lossy) → retrieval-over-
   own-history (the chat's own turns become a corpus). Shipped: the cap; named: the rest
   (§3-7 — build when a real conversation outgrows 6 turns).
4. **Context is EARNED, not decorated.** Retrieval happens once (one embed, two searches —
   the economy beat), results carry ids, and the model's claimed citations are overwritten
   from what was ACTUALLY retrieved. The prompt pipeline and the honesty pipeline are the
   same pipeline.
5. **The question goes LAST** — recency bias is real; the thing you want answered sits
   closest to the generation point, after all its context.

**Trap Q:** *"why not stuff the whole corpus now that context windows are 1M tokens?"* —
cost scales with input tokens per CALL (the drill's arithmetic), lost-in-the-middle degrades
retrieval-free answers, access control disappears (you just showed the model everything), and
citations become unverifiable. Long context makes RAG cheaper to be sloppy with, not obsolete.
*(Anchors: `chat_service.py` prompt assembly + memory cap, `rag.TOP_K`/eval K comment,
`MAX_NARRATION_CHARS` both-doors walk, earned-citations tests.)*

## Structured outputs — getting a SCHEMA out of a model, reliably (walk 69; shipped since P1 day one)

**The question:** *"the model returns prose and your code needs JSON — how do you make that
reliable?"* The answer is a 4-rung ladder, and this platform lives on rung 3 with a rung-4
insight bolted on:

1. **Prompt + parse (don't).** "Reply in JSON" + `json.loads` + regex rescue. Works in demos,
   dies in prod: markdown fences, trailing commentary, invented fields, drift per model update.
2. **Tool-calling as a schema channel.** Declare one "function" whose arguments ARE your output
   schema; the provider's constrained argument generation does the shaping. Reliable, slightly
   indirect — you're borrowing the tool channel for output.
3. **Schema-bound client (what this repo ships).** Instructor + Pydantic: `response_model=
   TransactionEnrichment` — the model's output is PARSED then **VALIDATED** (types, enums,
   ranges, field validators), and a validation failure becomes an automatic retry whose error
   text is fed back to the model ("self-healing", bounded by `max_retries`). The schema is
   simultaneously the validation gate AND the API contract (`models.py` is both). Gemini twin:
   `response_schema` / native structured output; OpenAI twin: `response_format=json_schema`.
4. **Constrained decoding (know it exists).** The runtime masks illegal TOKENS during sampling
   (grammar/FSM — outlines/llguidance-style), so invalid JSON is unrepresentable. Strongest
   guarantee, needs runtime control — name it as where rung 3 goes at self-hosted scale.

**The beat interviewers reward — validation does NOT end at the schema:** a response can be
schema-perfect and still LIE. This repo's earned-citations rule is exactly that insight:
`policy_citations` passes Pydantic and is STILL overwritten from ground truth in code
(`_enrich_and_persist`) because "well-typed" ≠ "true". Same family: the faithfulness judge's
phantom-quote check, the dispute agent's safe-default action on garbled steps. Say it as:
*"schema validation catches malformed; semantic validation catches well-formed fabrication —
you need both, and the second one lives in YOUR code."*

**Failure modes to name from scars:** (1) the retry wrapper masks the real error —
`InstructorRetryException` wrapped an exhausted 503 as a 422 until the fix inspected
`exc.__cause__` (bug bank #1); (2) validation-retries are PRICED calls — every retry is quota
(the whitelist discipline applies: a schema miss retries, a 429 backs off); (3) streaming
tension — a validated object exists only when COMPLETE, which is why `/chat/stream` streams
progress, not tokens (card above); (4) too-strict schemas (an enum the model can't satisfy →
infinite retry burn; `confidence: float` with no range beats a forced 10-way taxonomy).

**Anchors:** `models.py` (`TransactionEnrichment`), `service.py` (`create_with_completion` +
retry whitelist), `chat_service._ChatLLMReply` (the flat step model — `action` defaults to
`final_answer`, so a garbled step degrades safely), `dispute_judge.JudgeVerdict` (ge=1 counts).

## "Prompt vs RAG vs fine-tune?" — the adaptation ladder (walk 110)

*The most-asked GenAI architecture question, and most candidates answer it as a taxonomy. Answer
it as a LADDER with triggers — each rung tried, measured, and only then escalated (the H22
discipline applied to model adaptation). This platform's own history IS the ladder's first three
rungs; rung 4 is deliberately un-climbed (§3-7).*

1. **Prompting + structured outputs (the default rung).** System contract + schema binding +
   few-shot examples when needed. Covers more than people admit — format, tone, taxonomy,
   extraction. *Escalate when:* the model lacks KNOWLEDGE the prompt can't carry (too big, too
   fresh, access-controlled) — a knowledge gap, not a behavior gap.
2. **RAG (knowledge injection at read time).** Facts live OUTSIDE the weights: updatable without
   touching the model, per-tenant access control enforced in retrieval (the air-gap S10 point),
   citations possible — and citations must be EARNED in code, not decorated. *Escalate when:*
   knowledge is present but BEHAVIOR is wrong in ways instructions can't fix (style drift on
   every output, a domain dialect, a classification taxonomy the model fights, latency/cost of a
   huge prompt paid on every call).
3. **Eval harness BEFORE any tuning (the rung people skip).** You cannot claim rung-2 failed
   without a golden set + gates (walks 7/10/63: code-graded retrieval, calibrated judge,
   runnable `--rewrite`-style comparisons). "The prompt wasn't working" without numbers = you
   don't know WHICH rung is failing. The eval harness is also the only thing that makes rung 4
   SAFE — tuning without a held-out gate is vibes with a GPU bill.
4. **Fine-tuning (behavior into weights).** PEFT/LoRA on labeled pairs for: consistent style/
   format at scale (cheaper than a 2k-token system prompt paid per call — the amortization
   argument), a fixed classification taxonomy, a domain dialect. **What it does NOT fix, say
   unprompted:** fresh/changing facts (retraining per policy update loses to one `/policies/
   ingest`), access control (weights can't do row-level security — a tuned model leaks its
   training tenant's data to every caller), hallucination (tuning shapes HOW it answers, not
   whether it knows). Costs beyond GPU: eval regression per base-model upgrade (you now own a
   fork), data pipeline, and the rollback story.
5. **The combo answer for the senior close:** they compose — a tuned model for the house style
   + RAG for the facts + prompts for the per-request contract. The question is never either/or;
   it's which GAP each rung closes: *instructions fix behavior-per-request, retrieval fixes
   knowledge, tuning fixes behavior-at-scale — and the eval harness is what tells you which gap
   you actually have.*

**Anchors:** the platform sits on rungs 1–3 by DESIGN (fintech facts change weekly → RAG;
instance-per-customer → retrieval-level isolation; no tuning data a customer has approved);
`model_router.py` means a tuned model, when earned, is a config change (S10's seam).

## Agent evals — grade the TRAJECTORY, not just the answer (walk 193; Anthropic "Demystifying evals for AI agents")

**The framing interviewers now use:** an agent eval harness = run the task + **record every
step** + grade + aggregate, with three grader types — **code** (cheap, objective, always-on),
**model** (judgment calls, priced, calibration-gated), **human** (ground truth, scarcest). And
two jobs that must not be confused: **regression evals** ("did the invariants hold") vs
**capability evals** ("how well did it do").

**Shipped shape (P-II `trajectory.py` + `research grade --gate`):** the trail IS the recording
(trail-is-memory means the eval reads the same rows resume reads — nothing re-asks the model),
so grading is pure code, zero LLM, zero network → every stored run gets graded, not a sample.
Regression checks GATE (budgets respected, checkpoint discipline — a NULL observation on a
DONE run = decided-but-never-executed, per-task step budgets, clean finish); capability
metrics REPORT (citation yield, unverified rate, source utilization, step efficiency) because
a threshold without a baseline is a faked verdict — P-IV's INSUFFICIENT-never-faked rule at
the trajectory level. None-never-fake-0.0 holds: no report → yield is `None`, not 0.

**Interview beats:** (1) *"a passing result can come from durable capability, a flawed test,
or luck"* — which is why structural checks and quality numbers are separated; (2) code-graders
first because they're free and unbiased — the model-graded rubric is a named next rung
(faithfulness-judge pattern: decompose + verbatim quotes + calibration before power);
(3) the trap-Q "why not gate on citation yield ≥ 0.8?" → where did 0.8 come from? Baseline it
first, then gate — eval-gated adoption applies to eval thresholds too.
1. **`InstructorRetryException` masked an exhausted 503 as a 422** — fix inspects `exc.__cause__`. (P1-W3)
   **Full STAR (walk 83):**
   - **Situation:** P1 week 3, live testing against real Gemini on the free tier. Under load the
     API started returning **422 Unprocessable Entity** — the status that means "YOUR input is
     malformed" — for narrations that had enriched fine minutes earlier.
   - **Task:** a 422 tells the client to fix their request; retrying is wrong by contract. But
     nothing about these inputs was wrong — find why a healthy request was being blamed.
   - **Action:** traced the exception path instead of trusting the status. Instructor wraps
     EVERY terminal failure — validation errors AND exhausted provider retries — in one
     `InstructorRetryException`, and the handler mapped that type to 422. The actual terminal
     error underneath was a **503 from the provider** that had exhausted its retry budget. Fix:
     the handler inspects `exc.__cause__` and classifies on the UNDERLYING exception — provider
     exhaustion → 503 + Retry-After (retryable, the truth), schema validation → 422 (caller's
     problem, also the truth). Added a regression test pinning both mappings.
   - **Result:** clients stopped "fixing" requests that were never broken; the breaker and
     retry policies got honest inputs (a 503-counted-as-422 would also have corrupted
     breaker-trip accounting later). **The transferable lesson, said as one line:** *"a wrapper
     that homogenizes failures destroys the status-code contract — classify on the cause chain,
     not the wrapper type."* It's the same lesson as `counts_as_provider_down` on the breaker
     and the worker's transient whitelist: every retry/trip/status decision keys on the REAL
     error class, so unwrapping is load-bearing everywhere.
2. **`.env`-at-import broke a fresh clone** — 12 test files died collecting; `conftest` placeholder fix. (portability)
   **Full STAR (walk 89):**
   - **Situation:** the suite had been green for weeks — on the author's machine. A cloud session
     cloned the repo fresh and `pytest` couldn't even COLLECT: 12 of 17 test files died with a
     pydantic `ValidationError` before a single test ran. The README claimed "no API key required
     to run the tests" — false on any machine but ours.
   - **Task:** make the claim true, and understand why weeks of green CI-less local runs never
     caught it.
   - **Action:** traced the import chain instead of adding a key. `db.py` called `get_settings()`
     **at import time**, and `Settings.gemini_api_key` was a REQUIRED field — so merely importing
     any module that touched the DB demanded a `.env`. The author's machine always had one
     (gitignored), which is exactly why the bug was invisible: **the secret file doubled as a
     silent test fixture.** Fix at the right layer: `tests/conftest.py` sets a placeholder
     `GEMINI_API_KEY` via `os.environ.setdefault` — honest because the suite's LLM/embedding
     boundaries are all mocked, so the value is never sent anywhere. Verified the claim the hard
     way: `env -u GEMINI_API_KEY uv run pytest` → full suite green. (Same audit found its twin:
     a stale committed `uv.lock` missing boto3/moto — the fresh-clone bug CLASS, not one bug.)
   - **Result:** "clone → sync → test" works on a machine with zero secrets — which later became
     the P8 CI design's spine (**zero-repository-secrets CI**: a workflow that can't leak a key
     never holds one), and it's why the first CI run ever was green. **The transferable lesson,
     one line:** *"import-time config reads turn every secret into an invisible test dependency —
     read config lazily, and prove portability on a machine that has nothing."* Corollary beat:
     walk 29's `.env` strike-back — adding `ANTHROPIC_API_KEY` for the course killed boot because
     `Settings` had `extra="forbid"`; a SHARED config surface needs `extra="ignore"` or every new
     tenant of the file is a boot risk.
3. **`Logger.addFilter` vs `Handler.addFilter`** — correlation ID silently absent. (P1-W4)
   **Full STAR (walk 99):**
   - **Situation:** P1 week 4, correlation IDs had just shipped — a `contextvars.ContextVar` set
     per request, injected into every log line by a logging Filter, echoed as `X-Correlation-Id`.
     The response header worked; **the log lines silently didn't** — `%(correlation_id)s` rendered
     for some lines and was missing for others. No exception, no warning, nothing red: the worst
     failure shape, because the feature DEMOS fine and fails exactly when you need it (tracing a
     real incident across lines).
   - **Task:** make every log line from every module carry the id — and explain why only SOME did.
   - **Action:** read the stdlib's filter semantics instead of shuffling code until it worked.
     `logger.addFilter()` attaches to that one Logger OBJECT and runs only for records created on
     it — records from child/module loggers (`narration_enrichment.service`, etc.) propagate UP to
     the root HANDLER without ever passing through the root LOGGER's filters. Propagation walks
     handler chains, not logger filters. The fix is one line in the right place:
     `handler.addFilter(...)` — the HANDLER sees every record it emits regardless of which logger
     minted it. Verified by asserting the id on a record logged from a different module.
   - **Result:** every line now carries the id (the RUNBOOK's "one id = one request's whole story"
     triage stands on this), and the lesson transferred immediately to the Java twin — ticketing's
     MDC-across-scheduled-boundary bug is the same CLASS (context attached at the wrong layer of a
     propagation chain). **The transferable one-liner:** *"in any layered pipeline, attach
     cross-cutting metadata at the layer every record is GUARANTEED to pass through — and prove it
     with a test that logs from somewhere else."* Silent-absence bugs don't announce themselves;
     the regression test is the only alarm they'll ever have.
4. **mention-vs-call in the AST human-gate test** — assert on AST semantics, not source strings. (P6 D4)
   **Full STAR (walk 104):**
   - **Situation:** P6 Day 4, the dispute agent's human gate. Two layers were behavioral (the
     schema's `Literal` can't construct an approve action; an invented approve-tool runs as an
     audited noop) — but behavioral tests only prove the paths you thought to test. I wanted a
     STRUCTURAL third layer: a test that fails if anyone ever WRITES a code path from the agent
     loop to `mark_approved`/`mark_rejected`, including future-me in a refactor.
   - **Task:** write a tripwire over the loop's SOURCE — and the first version was wrong in a way
     worth keeping: a plain `"mark_approved" not in source` string check.
   - **Action:** the string check failed immediately — the source legitimately MENTIONS the names
     (an error message naming the human's routes, a comment explaining the gate). Mention is not
     invocation. Rewrote the tripwire on the **AST**: parse the loop's module, walk `ast.Call`
     nodes, assert no call target resolves to the gate functions. Now a comment, a docstring, a
     log line can say the names freely; only an actual CALL trips it. (Also the moment to say:
     an AST check is still not a semantic guarantee — `getattr(db, "mark_" + x)` dodges it — so
     it's a tripwire layered OVER the structural schema gate, not a substitute. Defense in depth
     ordered by what each layer can actually prove.)
   - **Result:** the gate now has three layers with three different failure modes, and the test
     suite catches the dangerous refactor the day it's written, not in review. **The transferable
     one-liner:** *"assert on the SEMANTICS you care about, not the text that correlates with
     them — string-matching source code confuses mention with invocation, the same way
     keyword-matching prompts confuses topic with intent."* That last clause makes it a GenAI
     answer: it's exactly why prompt-injection filters built on keyword blocklists fail, and why
     the platform's real defenses are structural (schemas, one tool door, data-framing) instead.

5. **The search provider that "succeeded" with nothing** — DDG challenge page = 0 hits, zero errors. (lead-enrichment, walk 155)
   **Full STAR (walk 191):**
   - **Situation:** lead-enrichment's free search stack, first live drill. The pipeline ran
     end-to-end, every status was 200, every test was green — and every lead came back with
     **zero search hits**. No exception, no non-2xx, nothing to retry on.
   - **Task:** figure out why a "working" provider returns nothing, without a single error to
     start from — the worst debugging entry point: success-shaped failure.
   - **Action:** fetched the raw response instead of trusting the parse. `html.duckduckgo.com`
     was serving a **bot-challenge page** — valid HTML, HTTP 200, just no results in it. The
     parser correctly found zero result nodes in a page that contained none. Fix at two layers:
     (1) default to the `lite` endpoint (plainer HTML, not challenge-gated that day), and
     (2) restructure the providers as a **ladder that walks down on empty OR error** — an empty
     result set is now a degrade trigger exactly like an exception, falling through to Google
     News RSS. The row's `sources` column makes which rung answered observable.
   - **Result:** live drill went from silently-empty to PROVIDERS GREEN with real hits, and the
     ladder pattern got copied into deep-research and mcp-hub as the house web stack. **The
     transferable one-liner:** *"a provider that fails silently is worse than one that throws —
     treat EMPTY as a first-class failure signal, and make which fallback answered observable."*
     GenAI clause: RAG retrieval has the same shape — zero retrieved chunks is a verdict
     (`retrieval_confidence: empty`), never just an empty list the model papers over.
6. **Windows' lazy certificate store broke stdlib TLS** — and the wrong fix was one flag away. (lead-enrichment, walk 155)
   **Full STAR (walk 191):**
   - **Situation:** same live drill, second catch: every `urllib` fetch died with
     `CERTIFICATE_VERIFY_FAILED` — on a machine where the same URLs opened fine in a browser.
     The tempting "fix" was one flag away: disable verification.
   - **Task:** make TLS work WITHOUT weakening it — and explain why the browser worked while
     stdlib didn't, because "works in Chrome" was the misleading clue.
   - **Action:** the root cause is Windows-specific: the OS populates its certificate store
     **lazily** — browsers fetch missing intermediate certificates on demand and backfill the
     store; a fresh Python process using the system store gets whatever happens to be cached.
     So TLS worked exactly on the sites someone had browsed recently — a heisenbug by
     construction. Fix: a **certifi-backed `SSLContext`** passed to every fetch (one helper, used
     by all providers) — a pinned, complete, OS-independent trust bundle. Verification stayed ON
     everywhere; the helper exists so nobody ever has a reason to flip it off "temporarily".
   - **Result:** fetches green on this machine and portable to any other; the helper was copied
     with the ladder into deep-research and mcp-hub. **The transferable one-liner:** *"when TLS
     breaks, the lazy fix is `verify=False` and the right fix is a pinned trust store — security
     posture is not a debugging variable."* Bonus beat: the browser-works-stdlib-fails shape is
     worth naming in interviews — the ambient state a browser maintains is a hidden dependency.
7. **The SDK renamed its entry class within one walk of adoption** — and the core never felt it. (mcp-hub, walk 163)
   **Full STAR (walk 191):**
   - **Situation:** mcp-hub P1. Frozen design decision #1 was "governed core stays SDK-free;
     the official `mcp` SDK is a thin transport layer on top." Days after adopting it, `mcp` 2.x
     **renamed `FastMCP` to `MCPServer`** — a breaking rename in the package's main entry class,
     landing between one walk and the next.
   - **Task:** absorb a breaking upstream change without destabilizing a freshly shipped
     project — and decide: pin the old version or track the new one?
   - **Action:** the blast radius told the story: the rename touched exactly ONE file
     (`server.py`, the transport shim) because the registry/db/bucket/framing core never imports
     the SDK — tools, auth, budgets, audit all run and test without it. Updated the one import,
     tracked v2 instead of pinning (the MCP spec revs on a published Mar/Sep cadence — the
     protocol is a moving target by POLICY, so pinning just defers the same work with interest).
     The zero-network test suite needed zero changes.
   - **Result:** the layering decision proved itself on day one, cheaply — and it became the
     rehearsable evidence for WHY the core is SDK-free, better than any argument from principle.
     **The transferable one-liner:** *"a moving-target dependency earns an anti-corruption
     layer — let the SDK touch one file, and the domain never learns its names."* GenAI clause:
     provider SDKs (Gemini/Anthropic/OpenAI) get the same treatment — the model router and
     telemetry own the seam, so a provider rename is a one-file event, not a migration.

**→ The bank now holds 7 bugs, 7 rehearsable STARs.** Rotation habit stays: any future
live-caught bug gets a bank entry the walk it happens (walk-29's three catches and walk-47's
@property miss are candidates if more STARs are ever wanted).

## "We have evals" — WHICH of the four? (walk 206; the 2026 field-guide taxonomy, mapped to shipped code)

**The 2026 practitioner consensus** (field guide + the arXiv "Minimum Viable Evaluation
Suite" paper): "evals" is four DIFFERENT disciplines, and a team that can't say which one
it means doesn't really have evals. The interview move: when the word comes up, split it —
then show you've shipped all four tiers.

| Tier | What it is | Shipped here |
|---|---|---|
| **1. Offline benchmarks** | Golden sets, versioned, gating releases fail-closed | EvalOps (P-IV): checksum-versioned datasets, `evalops gate` exit-1, **4 dogfood customers** in CI; candidate mining closes the loop (prod failure → human promotes → new golden version) |
| **2. Online evals** (sampled prod traces) | Judge REAL traffic, not a curated set | Shadow mode (w121: candidate model on sampled real requests, users structurally unaffected, `/ops/shadow` agreement); structural verdicts persisted per chat turn (w134/138: `retrieval_confidence` → `/ops/gaps` weak-rate); PSI drift (w123) = the zero-label always-on rung |
| **3. Runtime guardrails** | Per-request checks that change THIS response | Earned citations (overwrite from ground truth), merchant-evidence lie-detector (fake quote dropped + confidence capped), sufficiency gate (instruct-to-abstain), reranker/rewrite validation — model proposes, code decides |
| **4. Judge calibration** | Prove the judge agrees with humans BEFORE it gates | `evalops judge calibrate` (κ, <30 labels or <0.85 agreement → CANNOT GATE, fail-closed, zero spend — the task never runs); faithfulness runner is deliberately a CALIBRATION run |

**The beats that separate seniors:**
- **The tiers have different economics and different blind spots.** Offline is cheap and
  biased toward what you thought to collect; online is unbiased but unlabeled (which is why
  tier-2 here is STRUCTURAL verdicts and agreement rates, not model-graded scores); runtime
  guardrails are the only tier that saves THIS user; calibration is what keeps tier-1/2
  model-judges from being vibes with a dashboard.
- **The arrows between tiers are the system.** Tier-2 findings feed tier-1 (gap feed = corpus
  backlog, mining = candidate goldens); tier-4 licenses judges to operate in tiers 1–2;
  tier-3 events (divergence logs, capped confidences) are tier-2 signals for free.
- **Trap-Q:** *"just add an LLM-judge to score every prod response?"* — that's tier-2 run with
  an uncalibrated tier-4 at tier-3's latency and N× the bill: three category errors in one
  sentence. Sample it, calibrate it, and keep per-request checks structural.

**One-liner:** *"Ask which of the four they mean: golden gates, sampled prod judging, runtime
guards, or judge calibration — we shipped all four, and the arrows between them."*

## Open GenAI angles to build (backlog)
- ~~**RAGAS / faithfulness metrics**~~ ✅ **SHIPPED, both halves** — retrieval (code-graded recall@k/MRR, Walk 7, card above) + **faithfulness judge** (model-graded, Walk 10: `faithfulness.py`). Interview beats for the judge half: the judge DECOMPOSES (claims + verbatim unsupported quotes), the CODE computes the score (supported/total — never delegate arithmetic to a model); checkable outputs get checked (count clamp, phantom-quote drop → `judge_divergence` logs — a judge wrong on checkable facts earns suspicion on uncheckable ones); judged material is data-framed (injection in the ANSWER can't instruct the judge); rubric versioned; fail-closed gate **with a per-case floor** (one hallucinated answer can't hide in a good mean); and the runner is a judge-CALIBRATION run on labeled cases — calibrate the judge before it gates unlabeled prod answers. The code-graded-vs-model-graded split in one sentence: *rank math needs no judge; "did the answer stick to the context" does.*
- ~~Semantic caching~~ ✅ **SHIPPED, invalidation included** (`narration-enrichment/semantic_cache.py` + `/ops/cache`): cosine ≥ 0.985 vs past enrichments → skip the LLM, limiter, breaker; reuses the RAG embedding (no new table); degrade-not-fail. **Walk 25 closed "invalidation = the hard part" with the two cheapest-correct guards:** (1) TTL — answers older than `SEMANTIC_CACHE_TTL_HOURS` (168) never reused (drift bound); (2) **policy-version bust** — an answer stored BEFORE the newest policy ingest is ineligible (`created_at < max(policy_docs.ingested_at)` — a timestamp compare, zero schema; every ingest busts the whole cache implicitly, which is exactly what "the ground truth changed" should do). `stale_skips` counter on `/ops/cache` separates freshness-misses from novel-text-misses. **Interview beats:** exact-vs-semantic cache, the false-hit risk, pipeline position, and now the invalidation ladder — TTL (time) → version key (corpus state) → per-entry dependency tracking (the expensive end nobody needs at this scale). Full note: `narration-enrichment/SEMANTIC_CACHE_DESIGN.md`. **The layer BELOW this one — PROVIDER prompt caching (Claude `cache_control` vs Gemini context caching) — is course lesson 25** (`anthropic-course/concepts/25_prompt_caching.md`, walk 201): semantic cache dodges the CALL, prompt cache discounts the call's input-prefix; they compose, and `prompt_registry`'s sha bump busts both at once. Fleet beats live there: deploy write-stampede (single-flight/pre-warm), model-scoped namespaces (the fallback path runs COLD — cost rises during the outage), break-even math (2 req @5-min TTL), and the silent-regression standing test (`cache_read_input_tokens > 0` on a second identical request).
- ~~**Streaming (SSE)** responses~~ ✅ **SHIPPED** (walk 42: `POST /chat/{id}/stream`). **The interview
  beat is the DISTINCTION:** token streaming vs **progress streaming** — this surface deliberately
  streams progress events (`retrieval` → `thinking` → `tool` → `final`), NOT tokens, because the
  final answer is one Instructor-validated structured object whose citations/tool-trail are
  overwritten from ground truth AFTER generation; token-streaming it would ship unvalidated,
  un-earned text and then contradict it. On an agentic surface the honest latency win is showing
  the WORK. Second beat: **the SSE status-code trap** — the code ships with the first byte, so
  401/404 are refused BEFORE the stream opens and mid-flight failures become a terminal `error`
  EVENT on a 200. Third: the progress channel carries tool NAME + ok only, never payloads — a
  progress feed must not become a second data channel the earned-citations rules would have to
  police. (`chat_service.on_event` sink: optional, swallowed-on-failure — plumbing can't break the chat.)
- ~~A crisp **"embeddings: why 256-dim, why cosine, why task_type asymmetry"** card~~ ✅ **drafted
  (walk 46)** — the three Qs this repo's choices answer:
  **Why 256-dim** (full 3072 available): storage/compare cost scales linearly with dims while
  retrieval quality falls off slowly (MRL-trained models front-load information into early
  dimensions — truncation is designed-for, not a hack); at "my own past enrichments" corpus size,
  256 is indistinguishable in recall and 12× cheaper per row. The honest caveat: re-truncating an
  already-stored vector ≠ re-embedding at a target dim unless the model was trained for it — this
  one was.
  **Why cosine** (not dot/Euclidean): narrations differ wildly in LENGTH; cosine normalizes
  magnitude away so "long narration" ≠ "more similar to everything". Dot product rewards magnitude
  (fine when the model normalizes outputs — then they're identical); Euclidean mixes angle and
  magnitude. One sentence: *"cosine compares direction — what it's ABOUT — not loudness."*
  **Why task_type asymmetry** (`RETRIEVAL_QUERY` vs `RETRIEVAL_DOCUMENT`): queries and documents
  are DIFFERENT text populations (short/interrogative vs long/declarative); dual-encoder training
  learns two projections into one shared space, so tagging both sides correctly is free recall —
  and tagging them the SAME is a silent quality bug no test catches (the live-proved UBER case,
  P1-W3). Anchor: `rag.embed_text(task_type=...)`. Course twin (+ the Voyage two-vendor beat and
  the MRL not-unit-norm gotcha): [`20_embeddings.md`](../anthropic-course/concepts/20_embeddings.md).

## Contextual retrieval — give the chunk back its document (walk 132; shipped, the free half)

**The failure it fixes (say this first):** chunking RIPS context away — "refunds must be
requested within 30 days" is a different rule in *Corporate Card Policy* than in *UPI Dispute
Policy*, and the chunk text alone cannot say which it is. No reranker can recover at query time
what indexing threw away.

**The ladder (Anthropic's technique, 2024–25, our implementation of the free rung):**
1. **Structural context — SHIPPED (walk 132):** prepend `[<doc title> · part i/n]` to the text
   that gets EMBEDDED and to the text BM25 INDEXES, while the stored `content` stays raw
   (citations and prompts never carry index plumbing). Zero LLM calls — the title already
   exists. Test-pinned: a query naming the document reaches a chunk whose body never says it.
2. **LLM-written context — named, not built (§3-7):** a small model writes 50–100 tokens
   situating each chunk ("this chunk is from the section on corporate card refunds…"),
   prepended the same way. Anthropic's measured numbers: contextual embeddings cut top-20
   retrieval failures **35%** (5.7%→3.7%), + contextual BM25 **49%** (→2.9%), + reranking
   **67%** (→1.9%); one-time cost ~$1.02 per million document tokens (prompt-caching-dependent).
   The honest caveat from the critics: that metric is "golden chunk in top-k", not end-answer
   quality. Our trigger: when the policy corpus is big/heterogeneous enough that structural
   headers stop disambiguating — a quota-spending ingest step is an operator decision (the
   walk-128 lever model, applied at ingest).
3. **Reranking — named:** retrieve generously (30–50), rescore with a cross-encoder; the
   walk-51 eval-gated-adoption rule applies before any of it ships ON.

**Design rules that carried it (interview beats):** index-text ≠ serve-text (the embedding and
BM25 see header+content, the citation sees raw content — one row, two views); NULL header =
pre-132 row behaves exactly as before, healed by re-ingest, never by a fake default; the
header is STRUCTURAL (title, position) so it's deterministic, idempotent-by-checksum friendly,
and free. Anchors: `policy_ingest.ingest` (header build + embed), `rag.hybrid_retrieve_policy_chunks`
(BM25 over header+content), `db.PolicyChunk.context_header` (`_ensure_column` #3).

## Embedding quantization — the memory ladder, with the dial the blogs gloss over (walk 131)

**The question:** "your vector corpus outgrew RAM — what now?" The ladder, each rung MEASURED by
`eval/run_bench_quantization.py` (free, seeded, reproducible — `quantization.py` is the pure-Python
implementation):

1. **float32** — 4 bytes/dim (256-dim = 1 KiB/vector; 1M vectors ≈ 1 GiB just for the corpus).
2. **int8** — 4× smaller, and for COSINE ranking it's nearly free: the per-vector scale factor
   **cancels out of cosine entirely** (cosine(s·a, t·b) = cosine(a,b)) — so int8 codes alone
   rank, no de-quantization. Measured on the bench: recall@10 = **0.972**. The interview beat:
   dot products would need the scales back; cosine does not — know WHY your metric licenses the
   shortcut.
3. **binary** — 1 bit/dim (sign), 32× smaller, similarity = XOR + popcount. Measured RAW:
   recall@10 = **0.306** — unusable alone, which is why production never serves stage 1.
4. **Two-stage** ("search on binary, rank on float" — what Qdrant/Vespa/Weaviate do internally):
   coarse-scan binary codes, keep k×OVERSAMPLE candidates, rescore just those with exact cosine.
   **The oversample dial is the design decision**, and it's corpus-dependent — our measured curve:
   4× → 0.660, 8× → 0.930, **16× → 1.000** (rescoring 8% of the corpus). Vendor blogs quote
   "95%+ recall at modest oversampling"; on a clustered synthetic corpus it took 16× — **measure
   on YOUR data before believing a number** (rule 3-6 as an architecture discipline; same lesson
   as course L22's uncalibrated-absolute-similarity catch).

**Honest scope said out loud:** NOT wired into `rag.py`/the cache — at hundreds of rows the float
scan is microseconds; the named trigger is ~100k+ vectors (the H23/H26 instinct: build the rung
when the symptom pulls it, measure before migrating). Quantization-aware embedding models (e.g.
Voyage's) hold recall better under aggressive schemes — the model choice and the compression
choice are coupled, not independent.

## Diversity vs relevance — MMR and the reranking-stage ladder (walk 137; shipped OFF, eval-gated)

**The failure cosine top-k can't see:** it scores each candidate against the query
INDEPENDENTLY, so a redundant corpus returns five near-identical rows — in this repo literally:
a recurring payee's history is dozens of "UPI/.../SWIGGY/..." narrations, and all three evidence
slots go to clones of one example while the differently-shaped case that would actually teach
the model something sits at rank 4. Context slots are a budget (walk 78); spending three on one
fact is paying triple for one token of signal.

**MMR (maximal marginal relevance), the classic fix (shipped — `rag.mmr_select`):** greedy
selection, `score(d) = λ·sim(q,d) − (1−λ)·max_{s∈selected} sim(d,s)` — relevance minus
similarity-to-what-you-already-picked. Two beats interviewers probe:
- **λ is not a decoration.** We caught λ=0.7 being toothless IN THE MATH before shipping: an
  exact duplicate of a picked item scores `0.7s − 0.3`, which beats a moderately-relevant novel
  candidate for any realistic s — a diversifier that never diversifies. λ=0.5 (the original
  paper's balanced setting) makes a true twin go NEGATIVE. Also the degenerate geometry: a query
  colinear with the top pick makes redundancy ≡ relevance and MMR collapses into plain top-k —
  both pinned in tests, not prose.
- **Ships OFF for a measured reason, not caution:** a 2026 controlled study found classical
  diversifiers LOWER relevance on already-clean pools — diversity is a property your corpus has
  to earn. The gate is runnable: `eval/run_eval_retrieval.py --channels all --mmr` measures
  hybrid vs hybrid_mmr on the golden set via the REAL production path (the walk-63 rule), and
  the runner itself prints "expect mmr to lose on a clean pool — that is the point."

**The stage ladder (where MMR sits):** retrieval (bi-encoder/BM25/hybrid, cheap, recall-oriented)
→ **MMR** (pure arithmetic over embeddings you already have — zero model calls, diversity)
→ cross-encoder/LLM reranker (precision — **SHIPPED walk 200** as ONE listwise LLM call,
`reranker.py`, flag OFF: earned-ranking validation in code — invented ids dropped, forgotten
candidates appended, never lost; breaker-gated both ways so an open circuit costs zero; gate
`--rerank`, and the flip decision weighs the LATENCY price recall@k can't see — real prod
rerankers are <100ms cross-encoders precisely because an interactive path can't absorb an
extra LLM round-trip). MMR is "a diversity-aware stage you get for free BEFORE paying for a reranker."
Edge honesty: a pool containing embedding-less rows (saved during an embed outage, resurrected
by BM25) disables MMR wholesale rather than silently dropping the unjudgeable row — outage
recovery is the worst moment to change ranking behavior.

**One-liner:** *"top-k asks 'how close is each doc to the query'; MMR asks 'what does each doc
add that I don't already have' — and whether your corpus needs the second question is an eval
result, not a default."*

## Multi-agent orchestration — when sub-agents earn their 15x (walks 151-160; P-II shipped end to end)

**The two numbers to say first (Anthropic's own multi-agent writeup + 2026 production surveys):**
multi-agent research systems beat single-agent by **~90%** on breadth-shaped tasks — and cost
**~15x the tokens**. Every design decision is downstream of holding both numbers at once: the
win is real, so build it; the cost is real, so budget it in CODE, not in prompt etiquette.

**The actual mechanism (most candidates get this wrong):** the win does NOT come from "agents
collaborating" — it comes from **separate context windows**. One context window doing 5 angles
interleaves and degrades them; 5 isolated windows each do one angle at full quality, and the
orchestrator composes results. Context isolation is simultaneously the QUALITY mechanism and
the SECURITY bulkhead: a prompt-injected searcher cannot instruct the synthesizer, because they
never share a context — the only road between them is code-validated rows (`deep-research/`:
sub-agent prompts are built per-task from the trail, never from each other).

**The production discipline ladder (what P-II ships, each rung anchored):**
1. **Budgets are CAS UPDATEs, not prompt requests** — `budgets.py`: reservation = one atomic
   UPDATE whose WHERE is the check, committed immediately. The reference failure: prompts that
   BEG "call the tool exactly once" (lead-enrichment's YT original did this literally).
2. **The trail is the memory** — every step checkpointed (action row BEFORE execution,
   observation after); the prompt is rebuilt from PERSISTED rows each iteration. Crash
   anywhere, resume re-reads; there is no in-memory conversation to lose.
3. **Checkpoints are necessary but NOT sufficient** (the Dec-2026 durable-execution consensus —
   Restate/Diagrid's criticism of framework checkpointers): you also need **(a) idempotent side
   effects** under re-execution (checksum-deduped sources), and **(b) single-writer resume** —
   two processes resuming one run is the duplicate-spend failure nobody's checkpointer stops.
   P-II: CAS-claimed `executor_token`, duplicate resumer refused at zero spend, takeover only
   via explicit `--steal` (an operator decision, deliberately not a time-lease — no clock skew,
   no "is the owner alive" guessing).
4. **Typed steps with a safe default** — `StepAction` defaults to `finish_task`: garbled LLM
   output can never become a tool call. Free-form ReAct drifts in production ("Measuring Agents
   in Production", 306 practitioners: deployed agents favor simplicity and control).
5. **Trust is earned per stage** — role-scoped tool menus (synthesizer/critic get ZERO tools);
   citations verified in code (verbatim quote + in-run source id, else dropped + flagged);
   conflicts surfaced under a "sources disagree" marker, never blended.

**When NOT to multi-agent (say this unprompted — it is the senior half of the answer):** a
fixed pipeline with no evidence-dependent branching (lead-enrichment: always search->fetch->
score) needs ZERO agents — 1 LLM call for judgment, everything else deterministic code. The
15x is only worth paying when the next step genuinely depends on what the last step found.
Interviewer probe "why not LangGraph/CrewAI?": frameworks give you the loop, but the four
things that failed audits in 2026 — duplicate resume, unbudgeted spend, cross-agent injection,
fabricated citations — live OUTSIDE the loop, in the storage and verification layers you still
have to design. Owning those is the job; the loop is the easy part.

**One-liner:** *"multi-agent is a buy-quality-with-tokens trade: isolation gives you the
quality, and unless budgets/resume/trust are enforced in code, the tokens spend themselves."*

## Context engineering — the window is a finite resource (walk 183; tool-result clearing shipped)

The 2026 framing (Anthropic): prompt engineering asked "what do I say"; context engineering
asks **"what is IN the window right now, and does each token still earn its place?"** The
physical fact underneath: **context rot** — as the window fills, the model's recall of what's
in it DEGRADES. A bigger window is not a bigger brain; it's a longer hallway with the same
flashlight.

**The three-rung ladder (know all three, say which you shipped):**

| Rung | What it does | When |
|---|---|---|
| **Tool-result clearing** | Old tool outputs leave the prompt; an excerpt + pointer stays | Agent loops where the NEXT decision only needs the LAST observation — the cheapest rung, shipped in deep-research walk 183 |
| **Compaction** | Near the limit, summarize the conversation and restart from the summary | Long chats/sessions; narration's rolling summary (walk 135) is this rung, eviction-triggered |
| **Memory (out-of-window)** | Facts persist OUTSIDE the context, retrieved when needed | Cross-session state; the trail tables / RAG corpus are this rung — "the DB is the memory, the window is the desk" |

**The shipped anchor (walk 183):** the deep-research executor rebuilds its prompt from
persisted steps — correct for crash-resume, but it meant 6 steps × 20k-char observations in
every call. Fix: only the NEWEST executed observation rides full; older ones clear to a
400-char head + an honest marker (`[observation cleared from prompt: N chars total; full
text persisted in the trail at step K]`). Two design lines interviewers probe:

1. **Clear the prompt, never the storage.** The trail is the resume/replay contract; the
   same test pins "not in the rendered prompt" AND "every byte still in the DB". Clearing
   what the model re-reads ≠ clearing what the system remembers.
2. **The marker is part of the contract.** Silent truncation teaches the model the world is
   smaller than it is; a marker with the size and the location says "this exists, go look
   via your tools if you need it."

**Trap-Q:** *"We have 1M-token context now — why bother?"* Context rot: recall degrades with
fill regardless of the ceiling, cost/latency grow monotonically with resent tokens, and an
agent that re-reads 120k chars of old fetches to decide its next search is paying rent on a
room it left. The ceiling moved; the economics and the attention physics didn't.

**One-liner:** *"I treat the context window like a cache, not a disk — small, hot, honest
about eviction — because the disk (the trail) already exists."*
