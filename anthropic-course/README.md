# anthropic-course/ — concepts from Anthropic, implemented in BOTH Claude & Gemini

**Owner:** Rajat Agrawal · **Started:** 2026-10-25 · **Tutor:** Jarvis

Rajat is taking **Anthropic's course** (Anthropic Academy / Claude courses). The deal:

> "mai anthropic ka course kr rha hu — usme jo sikhaye vo mje sare concepts smjha dio **with
> implementation** ok jarvis." → then (2026-10-25): "**ab gemini or claude dono use krenge**
> anthropic course k lie… **dono se padhenge ache se.**"

So: **Anthropic teaches a concept → Jarvis explains it (the *why*, deeply, Hinglish) and gives
runnable implementations in BOTH Claude (the native API the course teaches) AND free Gemini (the
port).** Seeing the same concept two ways is itself the lesson — the concept is provider-agnostic,
only the SDK call changes.

> **This track is REACTIVE / trigger-only.** It runs ONLY when Rajat names a specific course
> concept or pastes a module — never proactively, and it is **not** part of the autonomous
> `AGENTS.md` §3-12 self-walk rotation. The self-walk (harden-as-prod + interview-prep) keeps
> running on its own; this folder waits for Rajat's course signal.

---

## The rule (how every lesson works)

1. **Concept source = Anthropic.** Rajat names the concept (or pastes the course module). Jarvis
   does not invent a syllabus — it follows what the course actually teaches.
2. **Implementation = BOTH Claude and Gemini.** Each lesson ships two runnable scripts:
   - **Claude** — `anthropic` SDK (`from anthropic import Anthropic`) + `ANTHROPIC_API_KEY`. This is
     the course's native path.
   - **Gemini** — `google-genai` SDK (`from google import genai`) + `GEMINI_API_KEY`. The free port.
   - **Both keys live in `narration-enrichment/.env` — GITIGNORED, NEVER commit.** (The Anthropic
     key was pasted in chat 2026-10-25; Rajat said use it as-is.)
3. **Explain, then implement (both), then connect.** Each lesson = (a) the concept + the *why*,
   (b) the Claude script **and** the Gemini script, side-by-side mapping, (c) where it shows up (or
   could) in the narration project — so the course reinforces the real build.
4. **Anthropic-specific features** (prompt caching, extended thinking, MCP, exact tool-use block
   shapes): show the **real Claude** version + the **closest Gemini equivalent**, and flag where
   they differ (that contrast is interview-useful). Use the `claude-api` skill for Anthropic-API
   accuracy (model ids, params).
5. **Interview-linked — ONE common file.** Each lesson adds a small section (2 easy "trace" + 1
   conceptual) to the single [`INTERVIEW.md`](INTERVIEW.md) in this folder — **not** per-lesson
   interview files. Also cross-link it from `interview-prep/GENAI.md` (link, don't duplicate).
6. **Reuse the course's helper methods.** Once a helper is introduced (Lesson 02:
   `add_user_message` / `add_assistant_message`, `chat()`), reuse it in every later lesson — don't
   inline raw message dicts. (Rajat's correction, 2026-10-27.) Claude-5 extraction uses a
   `text_of()` helper (first `type=="text"` block), not `content[0].text`.

---

## How to run a lesson's code

Each script loads the API keys from `narration-enrichment/.env` **automatically** (via an absolute
path), so you can run it from **any folder** — VS Code's run button works too.

**Option A — plain Python (VS Code / system interpreter).** Install the deps once into *that*
interpreter, then run any lesson:
```bash
# one-time (use the SAME python VS Code runs with):
python -m pip install -r anthropic-course/requirements.txt
# then run a lesson directly:
python anthropic-course/concepts/02_multi_turn_claude.py
```
> If VS Code shows `ModuleNotFoundError: No module named 'dotenv'`, the deps went into a *different*
> Python than the one running the file. Install with the exact interpreter VS Code uses, e.g.
> `C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe -m pip install -r anthropic-course/requirements.txt`.

**Option B — the narration uv env:**
```bash
cd narration-enrichment && uv add anthropic
uv run python ../anthropic-course/concepts/02_multi_turn_claude.py
```

Model ids (check latest via the `claude-api` skill): Claude e.g. `claude-sonnet-4-0`; Gemini free
e.g. `gemini-2.5-flash` / `gemini-flash-latest`.

---

## Lessons index (grows as the course goes)

| # | Anthropic concept | Claude impl | Gemini impl | Project tie-in | Status |
|---|---|---|---|---|---|
| 01 | Making your first request (client, messages, max_tokens, extract) | [`01_first_request_claude.py`](concepts/01_first_request_claude.py) | [`01_first_request.py`](concepts/01_first_request.py) · [explainer](concepts/01_first_request.md) | P1 `service.py` core | ✅ 2026-10-25 |
| 02 | Multi-turn conversations (stateless API, maintain history, 3 helpers) | [`02_multi_turn_claude.py`](concepts/02_multi_turn_claude.py) | [`02_multi_turn.py`](concepts/02_multi_turn.py) · [explainer](concepts/02_multi_turn.md) | P3 chat (`chat_sessions`/`chat_turns` + memory-cap N=6) | ✅ 2026-10-27 |
| 03 | System prompts (role/tone; math-tutor; flexible `chat(system=None)`) | [`03_system_prompts_claude.py`](concepts/03_system_prompts_claude.py) | [`03_system_prompts.py`](concepts/03_system_prompts.py) · [explainer](concepts/03_system_prompts.md) | P1/P3/P5/P6 prompt layers | ✅ 2026-10-27 |
| 04 | Temperature (sampling dial; **Claude-5 removed it → 400**, Gemini keeps it) | [`04_temperature_claude.py`](concepts/04_temperature_claude.py) (honest 400) | [`04_temperature.py`](concepts/04_temperature.py) (live demo) · [explainer](concepts/04_temperature.md) | LLM-internals card; P1 low-temp; H3 idempotency | ✅ 2026-10-27 |
| 05 | Streaming (chunk-by-chunk; events; `text_stream` + `get_final_message`) | [`05_streaming_claude.py`](concepts/05_streaming_claude.py) | [`05_streaming.py`](concepts/05_streaming.py) · [explainer](concepts/05_streaming.md) | P3 `/chat` SSE (GENAI backlog) | ✅ 2026-10-28 |
| 06 | Prefill + stop → clean JSON (**Claude removed prefill → 400**; use structured output) | [`06_prefill_stop_claude.py`](concepts/06_prefill_stop_claude.py) | [`06_prefill_stop.py`](concepts/06_prefill_stop.py) (JSON mode) · [explainer](concepts/06_prefill_stop.md) | **P1 Instructor+Pydantic** (the production version) | ✅ 2026-10-30 |
| 07 | Prompt evaluation (engineering vs eval; 3 paths; eval-first pipeline) | [`07_prompt_eval_claude.py`](concepts/07_prompt_eval_claude.py) | [`07_prompt_eval.py`](concepts/07_prompt_eval.py) · [explainer](concepts/07_prompt_eval.md) | **eval-as-a-system** (golden dataset, `/eval/history`, P6 LLM-as-judge + threshold gate) | ✅ 2026-11-01 |
| 08 | Eval workflow — 5 steps + **LLM grader (1–10)** + A/B compare | [`08_eval_workflow_claude.py`](concepts/08_eval_workflow_claude.py) | [`08_eval_workflow.py`](concepts/08_eval_workflow.py) · [explainer](concepts/08_eval_workflow.md) | **P6 `dispute_judge.py`** (LLM-as-judge + rubric + ==-crosscheck) | ✅ 2026-11-01 |
| 09 | Generating test datasets (LLM-generated eval data; fast model; save JSON) | [`09_generate_dataset_claude.py`](concepts/09_generate_dataset_claude.py) | [`09_generate_dataset.py`](concepts/09_generate_dataset.py) · [explainer](concepts/09_generate_dataset.md) | `eval/golden_*.json` (hand-labelled; synthetic = scale coverage) | ✅ 2026-11-01 |
| 10 | Running the eval (`run_prompt`/`run_test_case`/`run_eval`; placeholder grade) | [`10_run_eval_claude.py`](concepts/10_run_eval_claude.py) | [`10_run_eval.py`](concepts/10_run_eval.py) · [explainer](concepts/10_run_eval.md) | **`eval/run_eval.py` shape** (loop + grade + persist) | ✅ 2026-11-01 |
| 11 | Model-based grading (code/model/human; structured verdict; reason-before-score) | [`11_model_grading_claude.py`](concepts/11_model_grading_claude.py) | [`11_model_grading.py`](concepts/11_model_grading.py) · [explainer](concepts/11_model_grading.md) | **P6 `dispute_judge.py`** (rubric + `==`-crosscheck, both grader types) | ✅ 2026-11-01 |
| 12 | Code-based grading (JSON/Python/regex validators; combine code+model) | [`12_code_grading_claude.py`](concepts/12_code_grading_claude.py) | [`12_code_grading.py`](concepts/12_code_grading.py) · [explainer](concepts/12_code_grading.md) | P1 Pydantic = runtime code-grader; P6 `==` + rubric | ✅ 2026-11-01 |
| 13 | **The grader notebook** — L09+L10+L11 as ONE pipeline (Rajat's run: avg 7.33) | [`001_prompt_evals_grader.ipynb`](001_prompt_evals_grader.ipynb) (the notebook itself) | compose 09+10+11 gemini files · [explainer](concepts/13_grader_notebook.md) | P6 `dispute_judge.py`; `faithfulness.py`; missing-`format` → Pydantic validation | ✅ 2026-11-09 |
| 14 | **Tool calling** — tool functions + JSON schemas + multi-block messages + the 5-step loop (+ batch_tool) | [`14_tool_calling_claude.py`](concepts/14_tool_calling_claude.py) + [`001_tools.ipynb`](001_tools.ipynb) | [`14_tool_calling.py`](concepts/14_tool_calling.py) (manual loop + automatic mode) · [explainer](concepts/14_tool_calling.md) | **P5 `tools.py`** (registry = the hardened version), `chat_service` loop, MCP `inputSchema` from code | ✅ 2026-11-18 |
| 15 | **The conversation loop** (module parts 2–4) — multi-turn chaining + helper refactor + routing ladder + the 4-step add-a-tool pattern (3-tool reminder demo: compute → act) | [`15_tool_loop_claude.py`](concepts/15_tool_loop_claude.py) (course's exact refactored helpers, final 3-tool shape) | [`15_tool_loop.py`](concepts/15_tool_loop.py) · [explainer](concepts/15_tool_loop.md) | `chat_service.py` TOOL_MAX_ITERATIONS + forced-final; P5 registry collapses the 4 steps to 1; walk-42 SSE shows the rounds live | ✅ 2026-11-18 |
| 16 | **Tool streaming + eager (fine-grained) input streaming** — input_json events (partial/snapshot), the buffer-and-validate delay-burst, validation-off trade + **the API-drift catch** (course's `fine_grained=True`/beta header → today's per-tool `eager_input_streaming: true`, no beta) | [`16_tool_streaming_claude.py`](concepts/16_tool_streaming_claude.py) (buffered vs eager, guarded parses) | [`16_tool_streaming.py`](concepts/16_tool_streaming.py) (honest difference: function_call arrives WHOLE — no arg streaming on Gemini) · [explainer](concepts/16_tool_streaming.md) | walk-42 SSE = progress-stream (don't confuse the two streams); `tools.py` Pydantic gate = validation at YOUR boundary | ✅ 2026-11-18 |
| 17 | **The text editor tool** (Anthropic-defined: schema THEIRS, handler YOURS) — stub schema, the 5-command handler contract (numbered view, str_replace-must-be-unique, undo stack), **path confinement** (the security beat the course skips) + the version-drift table (course's 3.5/3.7 strings → today's `text_editor_20250728` / `str_replace_based_edit_tool`) | [`17_text_editor_claude.py`](concepts/17_text_editor_claude.py) (sandboxed handler, handler self-verified zero-quota) | [`17_text_editor.py`](concepts/17_text_editor.py) (no built-in on Gemini — same handler behind custom declarations) · [explainer](concepts/17_text_editor.md) | This is literally how Claude Code's Read/Edit/Write work; P5's read-only whitelist = the opposite posture, chosen deliberately | ✅ 2026-11-18 |
| 18 | **The web search tool** (SERVER tool — taxonomy complete: custom → Anthropic-defined → server) — no handler/no loop, `max_uses` = the cost guard, `allowed_domains` = the grounding lever, the block zoo (server_tool_use / web_search_tool_result / citations) + **the list-vs-error-object pitfall** (errors come HTTP-200, content shape changes) | [`18_web_search_claude.py`](concepts/18_web_search_claude.py) (block-zoo renderer, shape-branched; needs the org console toggle) | [`18_web_search.py`](concepts/18_web_search.py) (google_search grounding = the direct twin; grounding_metadata walked) · [explainer](concepts/18_web_search.md) | Anthropic citations = the server-side twin of P2/P3's earned-citations rule; max_uses = TOOL_MAX_ITERATIONS/token-bucket's 4th avatar | ✅ 2026-11-18 |
| 19 | **Text chunking** (RAG step 1) — size/sentence/structure/semantic + overlap math, "document guarantees pick the strategy", course-code ke 3 traps asserted (infinite-loop arithmetic, dead guard, eaten delimiter + unbounded sections) | pure Python — no SDK (**Anthropic has NO embeddings endpoint** → Voyage; **contextual retrieval** = unka chunking power-up, named-not-built) · [`001_chunking.ipynb`](001_chunking.ipynb) + [`report.md`](report.md) | [`19_chunking.py`](concepts/19_chunking.py) (ZERO quota, all asserts green on report.md) + [`19_chunking_retrieval.py`](concepts/19_chunking_retrieval.py) (gemini-embedding-001 live straddle demo — quota, Rajat's run) · [explainer](concepts/19_chunking.md) | **P2 `chunker.py`** (strategy 1 + the loud validation the course skips; eval-gated upgrade), LLD Card 16 versioned-pure-function, P7 hybrid as the straddle counter | ✅ 2026-11-22 |
| 20 | **Text embeddings** (semantic search ka tool) — meaning→vector, dims = learned-not-labeled (uninterpretable), "-1..+1" = unit-norm artifact + **the MRL gotcha** (truncated 256-dim NOT unit-norm → renormalize ya explicit-norm cosine), input_type/task_type asymmetry | **VoyageAI** = course-native (Anthropic has no embeddings endpoint — two-vendor ops reality: separate key/limits/outage) · [`20_embeddings_voyage.py`](concepts/20_embeddings_voyage.py) (quota-gated, needs free VOYAGE_API_KEY — signup steps: [`VoyageAI_API_Key_Directions.pdf`](VoyageAI_API_Key_Directions.pdf)) · [`002_embeddings.ipynb`](002_embeddings.ipynb) | [`20_embeddings.py`](concepts/20_embeddings.py) (gemini-embedding-001 — the project's own; norm asserts + asymmetry + semantic-beats-keyword pair; quota = Rajat) · [explainer](concepts/20_embeddings.md) | **P1-W3 `rag.py`** (task_type asymmetry live-proven UBER case, explicit-norm cosine = MRL-immune, 256-dim walk-46 card), embed-vs-generative breaker fate-split, P7 BM25 = the exact-token counter | ✅ 2026-11-22 |
| 21 | **The complete RAG pipeline** (6 steps + cosine) — ingest-time vs query-time split ("we pause"), unit-circle geometry, cosine anchors + distance = 1−sim, unit-norm ⇒ dot==cosine, "vector DB = optimization not requirement" (ANN named-not-built), **closest ≠ sufficient** (retrieved chunk carries no bug count → permission-to-refuse + faithfulness) | [`21_rag_pipeline_claude.py`](concepts/21_rag_pipeline_claude.py) — LIVE E2E, two vendors in one script: report.md → Gemini embed → cosine → XML prompt → **Claude** answer (both keys, Rajat's run) | [`21_rag_pipeline.py`](concepts/21_rag_pipeline.py) (ZERO quota — course toy numbers re-derived + asserted; **course slip caught: medical sim = 0.434, not their 0.398**) · [explainer](concepts/21_rag_pipeline.md) | P2 ingest = steps 1–3, enrich/chat retrieval = steps 4–6; `rag.py` explicit-norm cosine; P7 hybrid = cosine's exact-token counter; walk-78 context assembly + earned citations = step 6 hardened | ✅ 2026-11-22 |
| 22 | **RAG implementation: VectorIndex** — batch embedding (N calls → 1), store-the-original-text (embeddings are one-way), search → (doc, DISTANCE) ascending; **absolute score uncalibrated** (course winner = sim 0.29! — thresholds re-validate per model, the 0.985 cache bar beat) + **generic-section magnets** (Methodology at #2 — the "doesn't perform as expected" teaser) | VectorIndex reimplemented + all contracts asserted · [`22_vector_index.py`](concepts/22_vector_index.py) (ZERO quota, ALL GREEN — incl. raw-vs-normalized identical distances: cosine ignores magnitude) | [`22_vector_index_live.py`](concepts/22_vector_index_live.py) (report.md batch embed → top-2 with distances, Gemini — quota, Rajat's run) · [explainer](concepts/22_vector_index.md) | `rag.py` search == VectorIndex over SQLite rows (embedding = a COLUMN of the row — same decision, DB-shaped) + task_type/auth-scope/degrade layers the course lacks; P7 hybrid + walk-51 rewrite = the magnet counters | ✅ 2026-11-23 |
| 23 | **BM25 lexical search** — the exact-token blind spot (INC-2023-Q4-011) + hybrid teaser; idf rarity weighting (classic-idf negative bug + the "+1" floor), k1 TF-saturation, b length-norm, **tokenizer = retrieval decision** (whole-token vs alnum-split trade); score ≠ distance → why next lesson needs RRF not score-mixing | pure Python — zero API (**the lexical channel runs/evals for FREE** — walk-7's default) · [`004_bm25.ipynb`](004_bm25.ipynb) | [`23_bm25.py`](concepts/23_bm25.py) (ZERO quota, ALL GREEN — course case reproduced: top-2 = Software + Cybersecurity, both carry the ID; saturation 0.18→0.40 not 10×; **cross-checked against production `bm25.py` — same winner**) · [explainer](concepts/23_bm25.md) | **IS P7 Day 2** — `bm25.py` Okapi + `rrf_fuse` already shipped; P7_DESIGN §2 = the course's problem statement, months earlier; embed-outage BM25 resurrection = the availability half | ✅ 2026-11-23 |
| 24 | **Multi-index Retriever + RRF** — rank fusion over score-mixing (`Σ 1/(k+rank)`; k=60 flattens the head ~600× vs k=1), absent = no-contribution, k*5 over-fetch = candidate-pool dial, SearchIndex Protocol = the interface seam; **notebook catches: id(doc) dedup = object-identity coupling (self-caught in my own first draft — copies silently never merged), docs embedded with `input_type="query"` (L20's bug live in the course code), cosmetic `exp(-0.1·score)` pseudo-distance** | [`005_hybrid.ipynb`](005_hybrid.ipynb) (the Retriever source — course native) | [`24_retriever_rrf.py`](concepts/24_retriever_rrf.py) (ZERO quota, ALL GREEN — worked example hand == **production `rrf_fuse` exact**; real BM25 + recorded dense on report.md: S10 = 1/61+1/62 > S2 = 1/61+1/63, both MERGED sums; id-trap asserted) · [explainer](concepts/24_retriever_rrf.md) | **IS P7's `rag.hybrid_*`** — `rrf_fuse` fuses stable row-id KEYS (the catch-1 fix, shipped); EventBus/JobQueue seam discipline in retrieval shape; walk-7's hybrid 1.0 pinned number | ✅ 2026-11-23 |
| 25 | **Prompt caching** (provider cost lever, FLEET lens — Rajat's "dono providers + high env" ask) — prefix-match invariant (stability-order = hamara injection-safe prompt order, accidental dividend), Claude stateless request-side `cache_control` (write 1.25×/2×, read ~0.1×, **break-even 2 req @5-min / 3+ @1h**, min 512–4096 tok SILENT floor) vs Gemini stateful server-side lease (implicit bonus + explicit `caches.create` with a per-hour STORAGE meter); **fleet gotchas: deploy write-stampede (single-flight/pre-warm), model-scoped namespaces (fallback path runs COLD — outage pe cost bhi badhti hai), silent regression (errors 0, bill 3× — usage fields = only ground truth, standing test)**; layering vs `semantic_cache.py` (call dodge vs call discount; `prompt_registry` sha bump busts BOTH) | [`25_prompt_caching_claude.py`](concepts/25_prompt_caching_claude.py) (LIVE, 3-call proof: cold write → warm read → **poisoned-prefix 100% miss asserted** — quota, Rajat's run) | [`25_prompt_caching.py`](concepts/25_prompt_caching.py) (LIVE — explicit cache lease→use→DELETE lifecycle, `cached_content_token_count` asserted — quota, Rajat's run) · [explainer](concepts/25_prompt_caching.md) | `semantic_cache.py` (walk 3/25/29/125) = the layer ABOVE; `model_router.py` fallback = cold-namespace tax; `telemetry.py` cached-token column = the named backlog; GENAI semantic-cache card | ✅ 2027-01-02 |

Interview Qs for all lessons: **[`INTERVIEW.md`](INTERVIEW.md)** (one common file).
Issues hit while running lessons (what broke · why · fix): **[`JOURNAL.md`](JOURNAL.md)** (one common file).
Practice tasks — **you build, Jarvis verifies**: **[`PRACTICE.md`](PRACTICE.md)**. **Section 1 (Lessons 01–06) ✅ complete** — 7 practice tasks + capstone.

Each lesson ships as: `concepts/<NN>_<concept>.md` (explainer) + `_claude.py` + `_gemini.py`
(the Gemini file for lesson 01 is named `01_first_request.py` for back-compat) **+ a section in the
common [`INTERVIEW.md`](INTERVIEW.md)**. Add a row when a lesson lands.
