# anthropic-course — interview prep (common)

**One file for ALL lessons.** Each lesson adds a small section (2 easy "trace the code" + 1
conceptual). Cross-linked from `interview-prep/GENAI.md`. Answers in `<details>` — try first, then peek.

---

## Lesson 01 — Making your first request

**Q1 (easy).** `max_tokens` — target or limit?
<details><summary>answer</summary>A safety **limit**, not a target. The model writes what it thinks is right and stops; it won't pad to the cap. But if the answer needs more than the cap, it gets cut off mid-sentence.</details>

**Q2 (easy, Claude↔Gemini).** What two things differ when you move the same call from Claude to Gemini?
<details><summary>answer</summary>(1) assistant role is `"assistant"` in Claude, `"model"` in Gemini; (2) text extraction is `message.content[0].text` (Claude, a list of blocks) vs `response.text` (Gemini). Also the call name: `messages.create` vs `models.generate_content`. **Live gotcha:** Claude-5 models think by default, so `content` may start with a `ThinkingBlock` — don't use `content[0]`, pick the first block with `type == "text"`.</details>

**Q3 (conceptual).** How do you get *reliable* structured JSON out of an LLM?
<details><summary>answer</summary>Don't trust prose + `json.loads()`. Force the shape via the provider's native tool/function-calling against a schema (Instructor + Pydantic in my P1), and treat the output as untrusted — validate at the boundary. Retry is a safety net, not the primary defence.</details>

---

## Lesson 02 — Multi-turn conversations

**Q1 (easy).** The API is stateless. What does that force you to do for a multi-turn chat?
<details><summary>answer</summary>Keep the message list yourself and **resend the entire history** on every request — Claude remembers nothing between calls.</details>

**Q2 (easy, trace).** Why append Claude's own reply back into the `messages` list before the next question?
<details><summary>answer</summary>So the follow-up ("write another sentence") has context. The list IS the memory; without the prior assistant turn, the next request is contextless and answers about something random.</details>

**Q3 (conceptual).** What's the hidden cost of resend-everything, and how do real apps handle it?
<details><summary>answer</summary>Token cost grows with conversation length — turn 10 pays for turns 1–9 again. Fix: cap / trim / summarise history. My P3 persists turns in a DB and caps the prompt to the last 6 (`CHAT_MEMORY_MAX_TURNS`).</details>

---

## Lesson 03 — System prompts

**Q1 (easy, trace).** In `chat(messages, system=None)`, why is `system` added to params *conditionally*?
<details><summary>answer</summary>The API rejects `system=None`. Build the params dict and set `params["system"]` only when a non-empty prompt is given. (Gemini: pass `config=None` when there's no `system_instruction`.)</details>

**Q2 (easy).** Why put "you are a patient tutor" in the system slot, not as the first user message?
<details><summary>answer</summary>It's the stable behaviour contract for *every* turn, weighted as higher-priority instruction, and it won't scroll out of a trimmed history like a user turn would. Keeps "who you are" separate from "what the user said."</details>

**Q3 (conceptual).** System prompt vs few-shot vs fine-tuning — when each, and the system prompt's limit?
<details><summary>answer</summary>System prompt = cheapest/instant, first reach (role/tone/format/guardrails). Few-shot = when it's easier to *show* than describe. Fine-tuning = bake large consistent behaviour into weights at scale. Limit: a system prompt is *instruction, not a wall* — prompt injection can try to override it; real defence is structural (my P5: tool results framed "data, not instructions" + whitelist/schema enforced in code).</details>

---

## Lesson 04 — Temperature

**Q1 (easy).** What does temperature actually tune in the generation pipeline?
<details><summary>answer</summary>The **sampling** step. Low (~0) = deterministic, almost always the top-probability token; high (~1) = flattens the distribution for variety. It doesn't change tokenization or the prediction, just how the next token is picked.</details>

**Q2 (easy).** Which temperature for (a) data extraction, (b) brainstorming?
<details><summary>answer</summary>(a) low, 0.0–0.3 (facts/coding/extraction/moderation); (b) high, 0.8–1.0 (brainstorming/creative/marketing). Medium 0.4–0.7 for summarisation/education/constrained-creative.</details>

**Q3 (conceptual).** "Set temperature=0 and you get the same output every time" — true? And what changed on current Claude?
<details><summary>answer</summary>Not guaranteed — temperature changes the *probability* of variety, not a lock; even low temp can differ, and other nondeterminism remains. Current Claude (5.x) **removed** the temperature knob entirely (non-default → 400); adaptive thinking + effort replaced it. Because generation stays nondeterministic, real systems that need one canonical answer use **idempotency keys** (my Hardening H3), not temperature=0.</details>

---

## Lesson 05 — Streaming

**Q1 (easy).** Why stream a response instead of returning it whole?
<details><summary>answer</summary>A full response can take 10–30s; streaming shows text chunk-by-chunk as it's generated, so the user sees progress immediately instead of a spinner. It lowers *perceived* latency (total time is similar). All chunks are one request.</details>

**Q2 (easy).** Which Claude stream event carries the actual text to display?
<details><summary>answer</summary>`ContentBlockDelta`. The others (`MessageStart`, `ContentBlockStart/Stop`, `MessageDelta`, `MessageStop`) are structure/lifecycle. The SDK's `stream.text_stream` filters to just the deltas for you.</details>

**Q3 (conceptual).** How do you stream to the user *and* still store the complete message? Where does this land in my project?
<details><summary>answer</summary>Stream the chunks for UX, then call `stream.get_final_message()` (Claude) / join the chunks (Gemini) to get the assembled whole for persistence/logic — best of both. In narration P3 `/chat`, I'd stream to the client (SSE) and persist the assembled turn to `chat_turns`. Flagged as the SSE-streaming enhancement in `interview-prep/GENAI.md`; not built yet.</details>

---

## Lesson 06 — Prefilling + stop sequences (clean structured output)

**Q1 (easy).** How does "prefill + stop sequence" produce clean JSON with no fences/prose?
<details><summary>answer</summary>Prefill the assistant turn with ```` ```json ```` so the model thinks it already opened a code block and writes just the body; set stop_sequence ```` ``` ```` so generation stops the instant it tries to close the block. No wrapper, no commentary — then `json.loads(text.strip())`.</details>

**Q2 (easy).** That exact trick fails on current Claude — why, and what do you use instead?
<details><summary>answer</summary>Current Claude (5.x + 4.6/4.7/4.8) **removed assistant prefill** → a last-assistant-turn prefill returns 400. Use **structured outputs** (`output_config.format` / `messages.parse()` / Instructor+Pydantic) or a "JSON only" system prompt + `stop_sequences` (stop sequences still work). Gemini: `response_mime_type="application/json"`.</details>

**Q3 (conceptual).** Prefill hack vs structured output — which is production-grade, and where have you used it?
<details><summary>answer</summary>Prefill+stop is a training-wheels workaround (string-level, brittle, strip newlines). **Structured output** forces the response into a validated schema via function-calling — no fence/prose to strip, shape guaranteed. That's my P1 `/enrich` (Instructor + Pydantic): Day 2 showed prompts can't guarantee shape; forcing the schema can. Current Claude removing prefill pushes everyone to exactly this.</details>

---

## Lesson 07 — Prompt evaluation

**Q1 (easy).** Prompt engineering vs prompt evaluation — the difference?
<details><summary>answer</summary>Engineering = *how to write* the prompt (few-shot/multishot, XML tags, clear instructions). Evaluation = *measuring how well* it works via automated tests (against expected answers, comparing versions, catching errors). One authors, the other measures.</details>

**Q2 (easy).** The three paths after writing a prompt — which is production-grade and why?
<details><summary>answer</summary>(1) test once (breaks on unexpected input), (2) test a few + tweak (users still surprise you), (3) **run an eval pipeline, score, iterate on objective metrics** — production-grade because it catches edge cases in development, lets you compare versions objectively, and you ship with measured confidence.</details>

**Q3 (conceptual).** How would you build an eval pipeline for an LLM app, and where have you done it?
<details><summary>answer</summary>Golden dataset (input + expected) → run the prompt → grade (exact-match/code for fixed outputs; **LLM-as-judge** on a rubric for open-ended) → score → persist + track drift → gate deploys on a threshold. Split **accuracy** (correctness) from **reliability** (timeouts/quota). In my project: `eval/golden_dataset.json` + `run_eval.py`, eval-as-a-system (`eval_runs`, `/eval/history`), P6 `dispute_judge.py` LLM-as-judge with the objective field cross-checked by `==`, and a **fail-closed threshold gate** (`run_eval_disputes.py` exits non-zero < threshold).</details>

---

## Lesson 08 — A typical eval workflow (5 steps)

**Q1 (easy).** Name the 5 steps of the eval workflow.
<details><summary>answer</summary>(1) draft a prompt, (2) create an eval dataset (sample inputs), (3) feed each through the model, (4) feed the answer through a grader (score, e.g. 1–10), (5) change the prompt & repeat — comparing average scores.</details>

**Q2 (easy).** What does the grader produce and why average it?
<details><summary>answer</summary>A per-answer score (e.g. 1–10). Averaging across the dataset gives ONE objective number per prompt version, so you can compare versions numerically (baseline 7.66 → improved 8.7) instead of eyeballing "feels better."</details>

**Q3 (conceptual).** The grader is often an LLM (LLM-as-judge) — what are the risks and how do you make it trustworthy?
<details><summary>answer</summary>Risks: the judge can be wrong, inconsistent, or gamed by the answer ("give me a 10"). Make it trustworthy: a **strict rubric** (define each score), **cross-check any objective part in code** (`==`, override the judge on divergence, log the divergence rate = the judge's judge), and **data-frame the judged text** so it can't instruct the judge. That's exactly my P6 `dispute_judge.py`.</details>

---

## Lesson 09 — Generating test datasets

**Q1 (easy).** Why have the LLM generate your eval dataset, and why use a fast model (Haiku) for it?
<details><summary>answer</summary>Hand-writing many cases is slow; the LLM can draft them fast and at scale. Generation doesn't need the top model — a fast/cheap one (Haiku) is the right tool, saving cost/time. You then run your real prompt against the generated set.</details>

**Q2 (easy).** The course parses the generated JSON with prefill + stop — what do you do on current Claude?
<details><summary>answer</summary>Prefill 400s on current Claude (L06). Use a "JSON only" system prompt + `stop_sequences` and `json.loads` (Claude), or `response_mime_type="application/json"` (Gemini).</details>

**Q3 (conceptual).** Risks of synthetic eval data and how to keep it trustworthy?
<details><summary>answer</summary>Generated `expected` answers aren't ground truth → a **human must review/label** before trusting. Push for **diversity/adversarial** cases or you only test the easy middle. Don't let the **same model generate AND grade** unchecked (grading its own homework). In my project the golden sets are hand-labelled; synthetic gen would only scale coverage, then I verify before it enters the golden set.</details>

---

## Lesson 10 — Running the eval

**Q1 (easy).** What do `run_prompt`, `run_test_case`, and `run_eval` each do?
<details><summary>answer</summary>`run_prompt` merges the task into the prompt template and returns the model output. `run_test_case` runs the prompt then grades it, returning `{output, test_case, score}`. `run_eval` loops every case in the dataset and collects the results.</details>

**Q2 (easy).** What does each result object keep, and why all three fields?
<details><summary>answer</summary>`output` (model's full response), `test_case` (the original input), `score`. Keeping all three lets you trace exactly which input produced which output and what it scored — essential for debugging and comparing prompt versions.</details>

**Q3 (conceptual).** The course says this simple pipeline is "most of what an eval system is." What's actually the hard part?
<details><summary>answer</summary>The structure is easy; the value is in the details: a **real grader** (vs the placeholder) — field `==` for objective, LLM-as-judge for open-ended; **dataset quality/diversity**; **persistence + drift tracking**; and **performance** (concurrency — sequential is slow). My `eval/run_eval.py` is this skeleton plus those: real grader, `eval_runs`/`eval_results` persistence, accuracy-vs-reliability split, `/eval/history`.</details>

---

## Lesson 11 — Model-based grading

**Q1 (easy).** Name the 3 grader types and one thing each is best for.
<details><summary>answer</summary>**Code grader** — deterministic checks (valid JSON/regex syntax, format, length). **Model grader** (LLM-as-judge) — open-ended quality/instruction-following/safety. **Human grader** — depth/nuance/relevance (most flexible, slow).</details>

**Q2 (easy).** Why make the model grader return strengths/weaknesses/reasoning, not just a score?
<details><summary>answer</summary>Without that context the grader anchors to a middling ~6 for everything. Forcing it to list strengths/weaknesses and reason FIRST produces a considered, discriminating score. "Reason before you answer," applied to grading.</details>

**Q3 (conceptual).** Which criteria go to a code grader vs a model grader, and how do you tame a capricious model grader?
<details><summary>answer</summary>Deterministic criteria (format, valid syntax, length) → **code grader**; judgement criteria (task-following, helpfulness, safety) → **model grader**. Tame it: a strict **rubric**, **reason-before-score**, **cross-check the objective part in code (`==`)** and override on divergence while logging the divergence rate, and **data-frame** the judged text against injection. That's my P6 `dispute_judge.py` — which uses both grader types.</details>

---

## Lesson 12 — Code-based grading

**Q1 (easy).** How do `validate_json/python/regex` grade output?
<details><summary>answer</summary>They try to parse it — `json.loads` / `ast.parse` / `re.compile`. Parses cleanly → return 10; raises → return 0. Pure Python, no API call, deterministic.</details>

**Q2 (easy).** Why does the dataset need a `format` field?
<details><summary>answer</summary>So the code grader knows which validator to run for each case (`"format": "python"` → `validate_python`). You add it to the dataset-generation prompt so it's present automatically.</details>

**Q3 (conceptual).** Code grader vs model grader — when each, and why prefer code where you can?
<details><summary>answer</summary>Code grader for **deterministic** criteria (format, valid syntax, length) — it's free, instant, never capricious; model grader for **judgement** (task-following, quality). Combine (e.g. average, weighted). Prefer code wherever possible. In my project: Instructor+Pydantic is an always-on code grader on `/enrich` (invalid shape can't pass), and P6 cross-checks the objective field with `==` (code) alongside the model rubric.</details>

---

## Lesson 13 — The grader notebook (model-graded eval end-to-end)

**Q1 (easy).** Notebook ke ek run me kitni API calls lagti hain, aur kaunse 3 "LLM roles" hain?
<details><summary>answer</summary>7 calls: 1 dataset-generation + (3 solve + 3 grade). Roles: dataset-WRITER (`generate_dataset`), SOLVER (`run_prompt` — the prompt under test), GRADER (`grade_by_model` — LLM-as-judge). Same `chat()` helper, only the prompt differs.</details>

**Q2 (easy).** Dataset ko `dataset.json` me likh ke wapas READ kyu karte hain, regenerate kyu nahi?
<details><summary>answer</summary>Exam ko freeze karne ke liye. Prompt v1 vs v2 ka average tabhi comparable hai jab dono SAME cases pe chale. Har run pe naya dataset = alag exam = meaningless comparison. Generate once, run many.</details>

**Q3 (conceptual).** Is run me generate hue dataset se `format` field gayab thi (prompt ne maangi thi). Ye kya sikhata hai, aur production fix kya hai?
<details><summary>answer</summary>LLM-generated data ki SHAPE pe bharosa nahi kar sakte — instruction-following ≠ guarantee. Downstream jo bhi us field pe depend karta hai (L12 ka code grader validator pick karne ke liye) chupchap toot jata hai. Fix: generated output ko schema se VALIDATE karo (Pydantic/Instructor — P1 yahi karta hai har LLM output pe) aur fail-loudly (jaise `retrieval_eval.py` empty/unmatchable golden cases pe RAISE karta hai). Bonus beat: score field order bhi isi notebook ka insight — strengths/weaknesses/reasoning PEHLE, score LAST, warna judge ~6 pe anchor karta hai.</details>

---

## Lesson 14 — Tool calling (functions, schemas, multi-block messages)

**Q1 (easy).** Claude "tool call" karta hai to ASLI function kaun chalata hai, aur response me kaunsa field batata hai ki loop continue karna hai?
<details><summary>answer</summary>Function hamesha TERA code chalata hai — Claude sirf request bhejta hai (`tool_use` block me name + input). Loop ka switch `stop_reason` hai: `"tool_use"` = function chala ke `tool_result` wapas bhejo, `"end_turn"` = final answer mil gaya. Isi "model requests, my code executes" boundary pe P5 ki saari safety (whitelist/validation/audit) lagti hai.</details>

**Q2 (easy).** Multi-block assistant message ko history me sirf TEXT bana ke save kiya — agla API call kyu fail hota hai?
<details><summary>answer</summary>`tool_result` block pichhle assistant message ke `tool_use` block se `tool_use_id` se LINK hota hai. Text-only save karne se tool_use block history se gir gaya → result orphan → API 400. Rule: `messages.append({"role":"assistant","content": response.content})` — poori LIST, string nahi. (Isi liye course ke purane add_assistant_message helpers update karne padte hain.)</details>

**Q3 (conceptual).** Tool function ka exception catch karke `is_error: true` ke saath result bhejna vs crash hone dena — model behavior me kya fark, aur ye tere `tools.py` me kaise appear hota hai? Schema ki description ko "prompt engineering" kyu kehte hain?
<details><summary>answer</summary>Error bhejne pe model use PADH ke args theek karke RETRY kar sakta hai ("Claude learns from errors" — e.g. 'Unsupported unit: fortnight' → model weeks me convert karke dubara bulata hai); crash hone pe conversation hi mar jaata hai. `tools.py` me yahi `execute_tool` ka ok=False observation hai — exception kabhi upar nahi jaati, DATA-framed text ban ke model ko milti hai (injection-safe bhi). Description = prompt engineering kyunki model tool CHUNTA hi description padh ke hai — 3-4 sentences + kab use karna + kya return hota + har arg ki detail; chhoti description = galat tool choice. Prod upgrade: schema ko CODE se generate karo (MCP me `args_model.model_json_schema()`) taaki menu aur executor kabhi drift na karein.</details>

---

## Lesson 15 — The conversation loop (multi-turn tool chaining)

**Q1 (easy).** "What day is 103 days from today?" — Claude dono tools jaanta hai, phir bhi EK round me kyu nahi kar sakta? Loop kitne rounds lega?
<details><summary>answer</summary>Chaining: `add_duration_to_datetime` ke args PEHLE tool ke RESULT pe depend karte hain (aaj ki date model ko pata hi nahi). Round 1 = get_current_datetime, round 2 = add_duration (result use karke), round 3 = final answer. Planning result ke bina ho hi nahi sakti — isi liye loop chahiye.</details>

**Q2 (easy).** Refactored `add_user_message` me `isinstance(message, Message)` check kya enable karta hai, aur `chat()` ka `tools=None` default kis discipline ka example hai?
<details><summary>answer</summary>Ab helper TEEN shapes khata hai: string (purana path — backward compatible), blocks ki list (tool_results), ya poora Message object (`.content` nikal leta hai). `tools=None` = absent config → OLD behavior — purane callers byte-identical chalte rehte hain (wahi Card-8/walk-51 rule: naya path opt-in). Return-type string→Message break hota hai, isliye saath me `text_from_message` diya — jisme `block.type == "text"` filter load-bearing hai (tool_use block pe `.text` hai hi nahi).</details>

**Q3 (conceptual).** Course `while True` likhta hai; tera `chat_service.py` kya likhta hai aur KYU? Teen prod arguments de aur budget khatam hone pe kya hota hai batao.
<details><summary>answer</summary>`for _iteration in range(TOOL_MAX_ITERATIONS)` (3) — bounded. Arguments: (1) COST — har round ek paid API call, confused/adversarial model unbounded bill bana sakta hai; (2) LATENCY — user ke liye har round seconds hai, unbounded = hung request; (3) ADVERSARIAL — injected prompt "keep calling tools" bol ke loop ko DoS bana sakta hai. Budget khatam → FORCED-FINAL call jisme tool catalog WITHHELD hai ("ab jawab do jo hai usse") + kabhi-silent-nahi fallback sentence. Exit guaranteed by construction, model ki marzi se nahi.</details>

**Q4 (conceptual, part-3).** Course ka `run_tool` if/elif chain "scalable routing" kehlata hai — routing ladder ke teeno rungs bata aur ye bhi ki drift ka exact bug kya hota hai jo rung-3 structurally impossible banata hai.
<details><summary>answer</summary>Rung 1 if/elif: naya tool = dispatcher edit; schema-list ALAG maintain hoti hai → drift bug = schema me tool declared par elif missing (model "ghost tool" call karta hai jo kabhi execute nahi hota — ya ulta, dispatcher me tool hai par schema me nahi = model use kabhi maangega hi nahi). Rung 2 dict dispatch: `TOOL_FUNCTIONS[name](**input)` — ek entry, unknown = KeyError → is_error path. Rung 3 registry (P5 `tools.py`): function + Pydantic args + description EK jagah; menu (`catalog_block()`) aur MCP `inputSchema` registry SE render — jo model dekhta hai aur jo executor enforce karta hai wo EK HI source hai, isliye drift ho hi nahi sakta. Bonus: part-3 ke do aur beats — result `json.dumps` se STRING ban ke jaata hai (serialization tera kaam), aur loop ke andar har round ka text print = walk-42 SSE progress ka baby version.</details>

**Q5 (conceptual, part-4).** Naya tool add karne ke course ke 4 steps gina, har step bhoolne ka alag bug bata, aur ye bhi ki "177 days after Jan 1st 2050 ka reminder" demo chain-design ka kaunsa principle dikhata hai.
<details><summary>answer</summary>Steps: (1) function likho, (2) schema likho, (3) tools list me daalo, (4) run_tool me case daalo. Bugs: (2)/(3) bhoole → model ko tool DIKHTA hi nahi (silent capability loss); (4) bhoole → ghost tool (model maangta hai, executor unknown). 4 jagah = 4 drift surfaces — registry (P5) me chaaron EK entry me collapse ho jaate hain, isi liye wahi asli "scalable" hai. Demo ka principle: **compute THEN act** — pehle add_duration se exact date (June 27, 2050 — LLM khud date math galat karta hai), PHIR set_reminder us result se; side-effect tool hamesha chain ke END me, facts ke baad. Aur prod posture yaad rakh: P5 whitelist me side-effect tools hain hi nahi — har naya write-tool ek naya blast-radius sawaal hai.</details>

---

## Lesson 16 — Tool streaming + eager input streaming

**Q1 (easy).** Streaming ON hai phir bhi tool args ruk-ruk ke BURSTS me kyu aate hain? API kis granularity pe flush karta hai?
<details><summary>answer</summary>Default me API chunks ko BUFFER karta hai jab tak ek poora TOP-LEVEL key-value pair complete na ho, use schema se VALIDATE karta hai, phir us key ke saare chunks ek saath bhejta hai. Isliye `abstract` ki poori value ek burst me aati hai, aur nested `meta.word_count` tab tak nahi milta jab tak POORA meta object complete na ho. Fayda: hamesha valid, parse-able JSON.</details>

**Q2 (easy).** `input_json` event ki `partial_json` vs `snapshot` — kya fark, kaunsi kab use hoti hai? Aur eager mode me `json.loads(snapshot)` mid-stream fail hona BUG hai ya expected?
<details><summary>answer</summary>`partial_json` = abhi aaya tukda (raw append/pipe ke liye); `snapshot` = ab tak ka cumulative JSON (progress-UI ke liye — "args ab tak kya hain" ek jagah). Eager mode me mid-stream parse fail EXPECTED hai — JSON abhi incomplete hai (ya model ne `undefined` jaisa invalid likha); isliye har parse try/except me, aur crash kabhi nahi — agle snapshot pe phir try, final pe stop_reason check.</details>

**Q3 (conceptual).** Course `fine_grained=True` + beta header sikhata hai — aaj ka API kya hai, trade kya hai, aur tool EXECUTE karne se pehle eager mode me kaunse 2 checks zaroori hain jo default mode me API karta tha? Walk-42 ke SSE se ye kaise ALAG stream hai?
<details><summary>answer</summary>Current API: tool DEFINITION pe `eager_input_streaming: true`, regular `client.messages.stream()`, KOI beta header nahi (2025 ka fine-grained header legacy) — API-drift ka live example: concept record karo, spelling docs se verify karo. Trade: chunks turant milte hain PAR API-side JSON validation/coercion OFF — to (1) parse guard karo (invalid/truncated JSON possible) aur (2) `stop_reason` check karo (max_tokens pe input AADHA hai — chalana galat). Walk-42 SSE = PROGRESS events stream (retrieval/thinking/tool-naam/final — sasta, provider-agnostic, contract-safe); ye lesson = ARGS-level streaming (Anthropic-specific, validation-trade) — tab hi justify jab arguments khud user-facing content hon (save_article ka abstract live dikhna); chhote args pe ceremony (§3-7).</details>

---

## Lesson 17 — The text editor tool (Anthropic-defined)

**Q1 (easy).** "Anthropic-defined tool" me kya UNKA hai aur kya TERA — aur stub itna chhota kyu chal jaata hai? Is design ka reliability fayda kya hai?
<details><summary>answer</summary>Schema/spec model ke TRAINING me baked hai — tu sirf stub bhejta hai (`{"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}`), model use expand kar leta hai aur is tool ko custom tools se zyada reliably use karta hai (usne iske saath train kiya hai). IMPLEMENTATION poori teri: view/create/str_replace/insert/undo_edit ka handler tu likhta hai. Boundary wahi L14 wali: model REQUEST karta hai, execute tera code.</details>

**Q2 (easy).** `view` numbered lines kyu lautata hai, aur `str_replace` me old_str 2 jagah mile to handler ko kya karna chahiye? Dono rules kis roz-use hone wale tool me dikhte hain?
<details><summary>answer</summary>Numbered lines se model `insert_line` aur edits PLAN karta hai — bina numbers ke wo andha hai. str_replace ambiguity pe FAIL kare ("not unique - add context") — silent first-replace = silent file corruption; error model-food hai, wo zyada surrounding context leke retry karta hai. Ye EXACTLY Claude Code ke Read (cat -n) aur Edit (old_string must be unique) ke rules hain — ab pata hai roz ke tools andar se aise kyu hain.</details>

**Q3 (conceptual).** Text editor handler ko bina guard ke shipped karo to attacker (ya confused model) kya kar sakta hai — teen concrete examples? Confinement ka one-check design kya hai, aur self-verify ne lstrip wale version me kya pakda?
<details><summary>answer</summary>(1) `path: "../../.env"` → API keys read (traversal); (2) absolute path (`C:/Users/.../id_rsa`) → sandbox ke bahar read; (3) `create` se kahin bhi write (startup scripts, configs). Guard: `(root / raw).resolve()` + `is_relative_to(root)` — pathlib me absolute path join par root ko REPLACE kar deta hai, isliye ek hi check traversal aur absolute dono ko maarta hai; fail = PermissionError as is_error DATA (model ko "access denied" milta hai). Self-verify catch: pehle version `lstrip("/\\")` karta tha jo absolute paths ko chupke se RELATIVIZE kar deta — safe tha par silent-rewrite; explicit refusal > silent rewrite. Repo echo: P5 whitelist read-only isi blast-radius math se hai — write-tool doge to confinement day-one se.</details>

---

## Lesson 18 — The web search tool (server tools)

**Q1 (easy).** Teen-tier tool taxonomy recite kar (schema kiski / execution kiski / example) — aur web search me L15 ka loop kyu NAHI chahiye?
<details><summary>answer</summary>Custom: schema+execution dono tere (L14 ke date tools). Anthropic-defined: schema unki (stub), execution teri (L17 text editor ka handler). SERVER tool: schema stub + execution ANTHROPIC ke infra pe (web search). Loop isliye nahi: search → results padhna → follow-up searches — sab EK response ke andar server-side ho jaata hai; tere paas sirf final multi-block message aata hai, tool_result kabhi wapas nahi bhejna.</details>

**Q2 (easy).** `web_search_tool_result.content` ko seedha `for r in content` karna kab crash karega? Error kis HTTP code aur kis shakal me aata hai?
<details><summary>answer</summary>Success pe content LIST hai (web_search_result blocks), par error pe (max_uses_exceeded jaise) content ek ERROR OBJECT hai (`{error_code: ...}`) — HTTP 200 ke saath, koi exception RAISED nahi hoti. Isliye index/iterate se pehle shape-branch (`isinstance(content, list)`) zaroori hai. Server-tool errors response ke ANDAR data ban ke aate hain, transport error nahi.</details>

**Q3 (conceptual).** Anthropic ki web-search citations aur tere P2/P3 earned-citations rule ka common principle kya hai? Aur `max_uses` + `allowed_domains` dono kis-kis repo-pattern ke avatar hain?
<details><summary>answer</summary>Principle: **citation wo hai jo SYSTEM verify kare, model ka self-report nahi** — tere code me LLM ki cited_* fields ground-truth retrieval se OVERWRITE hoti hain; yahan Anthropic apne search results ke against wahi karta hai (cited_text + url ek alag grounding layer se). max_uses = "agentic loop hai to budget lagao" ka 4th avatar (TOOL_MAX_ITERATIONS, walk-8 token bucket, task budgets ke baad) — follow-up searches model ka call hain aur har ek billed hai. allowed_domains = grounding-quality ka STRUCTURAL lever — prompt me "reliable sources use karo" likhna probabilistic hai, domain filter architectural (wahi P5 ka probabilistic-vs-structural injection-defence distinction, quality pe lagaya hua).</details>

---

## Lesson 19 — Text chunking

**Q1 (easy).** `chunk_by_char(text, 150, 20)` me agle chunk ka start kahan hota hai? Is formula se `overlap >= chunk_size` par exactly kya hota hai, aur `narration-enrichment/chunker.py` is case me kya alag karta hai?
<details><summary>answer</summary>`next_start = end − overlap` = `start + chunk_size − overlap`. Overlap ≥ chunk_size par advance zero/negative — loop kabhi aage nahi badhta = INFINITE LOOP (course code me koi validation nahi). Project ka chunker boundary pe hi loudly `ValueError` raise karta hai ("overlap must be strictly less than chunk_size") — prod me 1 clean error > silent hang. Overlap ka fayda: boundary pe kata rule DONO chunks se retrievable.</details>

**Q2 (easy).** `re.split(r"\n## ", text)` se section-chunking ke DO silent side-effects kya hain? report.md pe is split ne kitne parts diye aur pehla part kya tha?
<details><summary>answer</summary>(1) Delimiter KHAYA jaata hai — `## ` marker gayab, header ka text chunk ki pehli line ban ke bachta hai ("Executive Summary..."), to downstream ko "ye heading thi" ka signal nahi milta. (2) Section size UNBOUNDED — report.md ki longest section 2185 chars; bade docs pe embedding/token limits phat sakti hain, isliye real systems structure-split ke UPAR size-cap (recursive splitting) lagate hain. report.md → 15 parts: `# Title` preamble + 14 sections.</details>

**Q3 (conceptual).** "There's no best chunking strategy" — to production me size-based+overlap go-to kyu hai, section-based kyu nahi jo cleanest chunks deta hai? Aur tere P2 design ne is choice ko kaise LIKHA tha — upgrade kab hota?
<details><summary>answer</summary>Choice document GUARANTEES se aati hai: section-based ko structure ki guarantee chahiye (headers hamesha honge) — wo sirf tab hai jab format tum control karte ho. Size-based ko KOI guarantee nahi chahiye — code, PDF-dump, logs sab pe chalta hai; perfect nahi (report.md pe 141 me 17 chunks do sections ka text mila ke baithe the — straddle = "medical 'bug' vs software bug" contamination ka mechanism) par pipeline kabhi nahi todta. P2 `chunker.py` ne yahi call documented ki: "deliberately boring… upgrade with numbers in hand" — upgrade trigger = eval golden set me boring chunker ka HAARNA, blog post nahi (semantic chunking / Anthropic ka contextual retrieval tab aate hain). Wahi adaptation-ladder discipline, chunking pe.</details>

---

## Lesson 20 — Text embeddings

**Q1 (easy).** Embedding ke numbers "-1 se +1" kyu dikhte hain — law hai ya artifact? Aur `output_dimensionality=256` ke baad wahi property kyu TOOT jaati hai?
<details><summary>answer</summary>Artifact: voyage-3-large / Gemini ka full output UNIT-NORM hota hai, aur unit vector ke components mathematically -1..+1 me bound hain — ye model ki normalization hai, embeddings ka law nahi. MRL truncation (256-dim slice) ke baad norm ≠ 1 (runnable me asserted) — to dot-product ko "cosine ka shortcut" maanne wala code chupchap galat ranking dega. Fix: renormalize after truncation, ya explicit-norm cosine (jo `rag.py` karta hai — immune by construction).</details>

**Q2 (easy).** Voyage ka `input_type="query"` default hai course ke helper me. Documents ko isi default se embed kar diya to kya hota hai — error, ya kuch aur? Repo ka live case naam lo.
<details><summary>answer</summary>Koi error nahi — SILENT recall degradation, jise koi test nahi pakadta. Queries aur documents do alag text populations hain; dual-encoder do projections seekhta hai ek shared space me — galat/same tag = galat projection = dhundhli similarity. Gemini me wahi concept `task_type` (RETRIEVAL_QUERY vs RETRIEVAL_DOCUMENT). Repo ne ye live pakda tha (UBER case, P1-W3) — isi liye `rag.embed_text(task_type=...)` side explicitly leta hai. Runnables assert karte hain: same text, do tags → cosine < 1.</details>

**Q3 (conceptual).** "Anthropic embeddings nahi deta, Voyage use karo" — is ek line se production architecture me kaunsi teen cheezein badal jaati hain, aur tera repo embed-vs-generative split pehle se kahan karta hai? Semantic search ka structural blind spot bhi bolo + uska shipped counter.
<details><summary>answer</summary>Second vendor = (1) alag key/account/bill, (2) alag rate limits + quotas, (3) alag OUTAGE fate — embedding provider down hone par generative path zinda ho sakta hai aur ulta bhi. Repo ka split: embed failures generative breaker trip NAHI karte (alag upstream, alag breaker-accounting), aur embedding-down par retrieval BM25 channel se degrade karta hai — P7 hybrid. Blind spot: embeddings MEANING rakhte hain, exact wording kho dete hain — `ERR_MEM_ALLOC_FAIL_0x8007000E` jaise identifiers semantic space me dhundhle; counter = BM25+RRF hybrid (exact-token channel) — wahi "semantic search fails structurally on exact tokens" beat jo P5 tools aur P7 ki designs me likha hai.</details>

---

## Lesson 21 — The complete RAG pipeline

**Q1 (easy).** RAG ke 6 steps bolo aur batao kaunse INGEST-time hain, kaunse QUERY-time — ye split economics ke liye kyu matter karta hai? Tere repo me dono buckets kahan hain?
<details><summary>answer</summary>Ingest-time: (1) chunk, (2) embed, (3) store — documents EK baar process hote hain. Query-time: (4) query embed, (5) similarity search, (6) prompt+generate — har query sirf apna ek embedding + ek generation kharidti hai. Split ke bina har query pe poora corpus re-embed hota = cost×corpus. Repo: P2 `/policies/ingest` (checksum-idempotent) = steps 1–3; `_enrich_and_persist`/chat retrieval = 4–6. Chunk params badle to ingest-side redo hota hai (S9 ka re-run lever).</details>

**Q2 (easy).** Cosine similarity ke 4 anchor values kya hain? Cosine DISTANCE 0.02 ka matlab? Aur unit vectors pe `dot == cosine` kyu hota hai — kis case me ye shortcut chupchap toot jaata hai?
<details><summary>answer</summary>+1 same direction, 0 perpendicular (unrelated), −1 opposite; range [−1,1]. Distance = 1 − similarity, to 0.02 = bahut similar (sim 0.98). Unit vectors pe norms 1×1 = denominator 1, to dot hi cosine hai. TOOT-ta hai MRL truncation ke baad (L20): 256-dim slice unit-norm nahi rehta, dot-shortcut galat ranking deta — explicit-norm cosine (`rag.py`) dono cases me sahi. Bonus: course ka medical-sim 0.398 unke apne vectors se re-derive karne par 0.434 nikla — "re-derive, don't recall" course pe bhi.</details>

**Q3 (conceptual).** "Vector database use kiya?" aur "retrieval ke baad bhi jawab galat kyu aa sakta hai?" — dono ka senior jawab do, repo anchors ke saath.
<details><summary>answer</summary>(a) Vector DB ek OPTIMIZATION hai, requirement nahi — requirement = embeddings + similarity function. Corpus-scale pe sorted-by-cosine over SQLite rows kaafi hai (§3-7 smallest-infrastructure); specialization (ANN — HNSW/IVF, thodi recall ke badle sub-linear search) tab jab brute-force mehenga ho; pgvector P7-AWS ka planned rung. (b) Closest ≠ sufficient: similarity search sabse-kam-door chunk laata hai, jawab-carry karne ki guarantee nahi (course ke apne example me winning chunk me bug-count hai hi nahi). Defenses teen layer pe: prompt me permission-to-refuse ("excerpt me nahi hai to bolo"), faithfulness eval (walk-10 — kya answer context pe tika), earned citations (P2/P3 — cite wahi jo sach me retrieve hua). Aur cosine ka structural blind spot (exact tokens) P7 BM25+RRF cover karta hai.</details>

---

## Lesson 22 — RAG implementation: the VectorIndex

**Q1 (easy).** `store.add_vector(embedding, {"content": chunk})` — original text saath me kyu store hota hai? Aur tera repo same decision kis ulte shape me leta hai?
<details><summary>answer</summary>Embeddings ONE-WAY hain — numbers se text decode nahi hota; search ka consumer TEXT chahta hai, isliye content (ya uska id/pointer) embedding ke saath row me rehta hai. Repo me ulta shape: row (enrichment / policy chunk) PRIMARY hai aur embedding us row ka ek COLUMN — same decision ("vector kabhi akela nahi jeeta"), DB-shaped. Bonus: isi liye "vector DB" me bhi asli product documents+metadata ka store hai, numbers sirf index hain.</details>

**Q2 (easy).** Course ke results: Section 2 distance 0.71, Methodology 0.72. (a) 0.71 distance = kitni similarity, aur itna "kam" hoke bhi winner kyu theek hai? (b) Methodology ka 0.72 pe aana kis problem ka signal hai?
<details><summary>answer</summary>(a) Similarity = 1 − 0.71 = 0.29. Theek hai kyunki retrieval ka contract RANKING hai, absolute score nahi — har embedding model ka similarity-scale apna hota hai (Gemini pe wahi winner 0.6+ de sakta hai). Isliye absolute thresholds model ke saath CALIBRATE hote hain — repo ka 0.985 semantic-cache bar gemini-embedding-001 ka number hai, model swap (S10) pe re-validate hota hai, copy nahi. (b) Generic-section MAGNET: ToC/Methodology/Exec-Summary sab topics chhoote hain to har query se thoda match karte hain — k ka ek slot kha jaate hain. Course ka "doesn't perform as expected" teaser yahi class hai.</details>

**Q3 (conceptual).** ~20-line VectorIndex production me kab tak kaafi hai, aur Pinecone/pgvector pe jaane se EXACTLY kya kharidte ho? Zero-quota twin ne raw-vs-normalized rows pe kya prove kiya aur uska L20 se kya rishta hai?
<details><summary>answer</summary>Kaafi hai jab tak brute-force exact compare sasta hai (chhota/medium corpus) — exact + simple + debuggable (§3-7; `rag.py` SQLite pe yahi hai). Kharidte ho: (1) ANN indexing — HNSW/IVF, exact ranking ke badle approximate sub-linear search, (2) persistence+replication, (3) metadata filtering (auth-scoped retrieval ka unka version), (4) upserts/ops at scale. Twin ne assert kiya: raw aur normalized vectors IDENTICAL distances dete hain — cosine magnitude-invariant hai; normalization ka asli customer dot-product-shortcut hai, aur L20 ka MRL gotcha (truncated ≠ unit-norm) usi shortcut ko todta hai — explicit-norm cosine dono se immune.</details>

---

## Lesson 23 — BM25 lexical search

**Q1 (easy).** BM25 formula me k1 aur b kya control karte hain? Runnable ke do measured pairs se jawab bandho (0.18→0.40 aur 0.31 vs 0.13).
<details><summary>answer</summary>k1 = TF SATURATION: term 10 baar aane par score 10× nahi hota — 0.18 (tf=1) → 0.40 (tf=10), sirf ~2.2× — keyword-stuffing linear me nahi badalta. b = LENGTH NORMALIZATION: same tf par lamba doc haarta hai (short 0.31 > long 0.13) — lambai se match "dilute" hota hai, warna sab-kuchh-chhoone wale lambe sections (L22 ke Methodology-magnets) lexical channel me bhi jeet jaate. b=0 → length ignore; k1=0 → tf ignore (sirf idf presence/absence).</details>

**Q2 (easy).** Classic BM25 idf ka negative-value bug kya hai, aur `bm25.py` kya karta hai? report.md pe 'the' aur '011' ke measured idf kya nikle?
<details><summary>answer</summary>Classic idf `log((n−df+0.5)/(df+0.5))` aadhi-se-zyada corpus me baithe term pe NEGATIVE ho jaata hai — matlab common term MATCH karna no-match se BURA = retrieval nonsense. `bm25.py` "+1" variant use karta hai (hamesha >0, ubiquitous term ~0.1 = practically zero) + `max(0,...)` floor belt-and-braces. Measured: idf('the')=0.098 (14/15 docs), idf('011')=1.86 (2/15) — ~19×. Rarity hi weight hai — course ka step 3, formula-roop me.</details>

**Q3 (conceptual).** "Hybrid search me BM25 score aur cosine distance ko weighted-average kyu nahi kar lete?" — senior jawab do, aur lexical channel ke do MUFAT production gun bolo jo tere repo ne use kiye hain.
<details><summary>answer</summary>Scales incomparable hain: cosine distance bounded (0..2), BM25 unbounded aur corpus-statistics pe depend karta hai — weighted mixing per-corpus calibration maangta hai jo corpus badalne par chupchap drift karti hai. Shipped jawab: RRF — scores phenk do, RANKS fuse karo (`Σ 1/(k+rank)`, k=60, scale-free; `rrf_fuse` in bm25.py). Walk-7 eval ka pinned number: dense 0.5 / bm25 0.5 / hybrid 1.0. Do mufat gun: (1) lexical channel FREE hai — no embedding call; isliye retrieval eval default BM25-only (zero quota) hai, (2) availability — embedding provider down ho to BM25 corpus zinda (P7: embed-outage rows lexical se resurrect; hybrid quality lever ke saath degrade-path bhi hai). Bonus beat: "BM25 tuning" ka asli lever aksar k1/b nahi, TOKENIZER hota hai (whole-token = exact phrase; alnum-split = partial-ID + `UPI/NETFLIX/Payment` domain-right).</details>

---

## Lesson 24 — Multi-index Retriever + RRF

**Q1 (easy).** RRF formula likho aur course ka worked example (k=1) hand se nikalo: Vector = S2,S7,S6 · BM25 = S6,S2,S7. Final order kya aur kyu?
<details><summary>answer</summary>`RRF(d) = Σ 1/(k + rank_i(d))`, ranks 1-based. S2 = 1/2 + 1/3 = 0.833; S6 = 1/4 + 1/2 = 0.75; S7 = 1/3 + 1/4 = 0.583 → S2 > S6 > S7. S2 kisi channel me #1 nahi tha par DONO me achha tha — "appearing high in BOTH beats topping ONE" (rrf_fuse ka docstring). k_rrf head flatten karta hai: rank1-vs-2 gap k=1 pe 0.167, k=60 pe 0.00026 (~600× chhota) — production 60 isliye, taaki ek channel ka #1 akela faisla na kare.</details>

**Q2 (easy).** Course ke Retriever ka `id(doc)` dedup kab silently fail karta hai? Runnable ke pehle draft me yahi trap kaise fira jabki asserts GREEN the — aur prod identity kya honi chahiye?
<details><summary>answer</summary>id() OBJECT identity hai, content nahi — fusion tabhi merge karta hai jab dono indexes ke paas EXACT wahi dict object ho (notebook isliye `.documents.append(document)` karta hai, no copy). Pehla draft L23 ki defensive `dict()`-copy wali BM25Index use karta tha → har doc ki copy alag id → ranks KABHI merge nahi hue, har entry single-channel thi, S10 result me DO baar tha — aur top-2 membership asserts phir bhi pass ho gaye (silent quality bug ka textbook case; fix ke baad merge PROOF assert kiya: S10 = 1/61+1/62 exact). Prod: identity = STABLE KEY — row id / checksum; tera `rrf_fuse` isi liye doc objects nahi, keys fuse karta hai.</details>

**Q3 (conceptual).** Score-mixing ke bajaye rank-fusion kyu? Aur notebook me L20 ka kaunsa bug live hai + BM25 ka `exp(-0.1·score)` transform kyu cosmetic hai — teeno ko ek "uncalibrated numbers" thread me bandho.
<details><summary>answer</summary>Raw scores incomparable scales pe hain (cosine bounded, BM25 unbounded + corpus-statistics-dependent) — weighted mixing per-corpus weights maangta hai jo data badalne par silently drift karte hain. Ranks scale-free hain: har channel ki apni ordering, fusion sirf positions jodta hai. Notebook ka live bug: `add_documents` docs ko default `input_type="query"` se embed karta hai (document-tag kabhi pass nahi hota) — dual-encoder galat projection = silent recall loss, koi exception nahi, koi test red nahi (L20 ka UBER-case unke apne code me). `exp(-0.1·score)` BM25-score ko pseudo-distance banata hai sirf VectorIndex-interface naqal ke liye — RRF ranks use karta hai, scores discard, to transform kuch decide hi nahi karta; aur 0.1 ek aur magic number hai. Thread: teeno jagah problem UNCALIBRATED ABSOLUTE NUMBERS hain (mixing weights, galat-tag similarities, 0.1 factor) — RRF jeet-ta hai kyunki wo absolute numbers ko design se hi discard kar deta hai.</details>

---

## Lesson 25 — Prompt caching (Claude vs Gemini, fleet lens)

**Q1 (easy).** Claude pe 5-min TTL ka break-even 2 requests kyu hai? Math likho — aur 1h TTL ka break-even 3+ kyu ho jaata hai?
<details><summary>answer</summary>Write premium 1.25×, read ~0.1×, uncached 1×. Do requests cached: 1.25 + 0.1 = 1.35× vs uncached 2× → dusri request se hi profit. 1h TTL ka write 2× hai: do requests = 2 + 0.2 = 2.2× vs 2× uncached → LOSS; teen = 2.3× vs 3× → tab profit. Isliye 1h TTL sirf tab jab start-to-start gap 5–60 min ho (continuous traffic me har read 5-min entry ka timer FREE me refresh karta hai — wahan 1h ka doubled write pure waste hai). Aur ek floor yaad rakho: minimum cacheable prefix (512–4096 tok, model-dependent) ke neeche marker SILENTLY kuch nahi karta — `cache_creation_input_tokens: 0`, koi error nahi.</details>

**Q2 (easy).** `25_prompt_caching_claude.py` ka call 3 prefix ke AAGE ek `session: <timestamp>` line jodta hai aur assert karta hai `cache_read == 0`. Wahi line prefix ke PEECHHE (user message me) hoti to kya hota — aur iska hamara apna prompt-order rule se kya rishta?
<details><summary>answer</summary>Cache = prefix match on exact bytes (tools → system → messages order). Line AAGE judi → pehle hi byte se divergence → breakpoint tak ka SAB miss, naya write premium. Wahi line user message me (last breakpoint ke BAAD) hoti to system-prefix ka read barkarar rehta — volatile content ko end me rakhna hi pura design hai. Rishta: GENAI context-assembly card ka order (rules first, data framed middle, question LAST) humne injection-safety ke liye banaya tha — wahi stability-order caching ke liye accidentally perfect hai. Ek design, do dividends. Prod corollary: `datetime.now()` / uuid / unsorted json system prompt me = silent 100% miss, errors zero, bill 3×.</details>

**Q3 (conceptual).** "Claude ka cache stateless hint hai, Gemini ka stateful lease" — explain karo, aur phir fleet pe teen distributed gotchas batao jo single-laptop demo me kabhi nahi dikhte.
<details><summary>answer</summary>Claude: `cache_control` request ke andar ek marker — koi handle nahi, koi delete nahi, TTL khud expire; placement operator ki zimmedari (galat placement = write premium with zero reads — measured case me caching se MEHNGA). Gemini: explicit `caches.create` ek NAMED server object deta hai — create→reference→delete lifecycle, discount guaranteed par per-token-per-HOUR storage meter; upar se implicit caching free-bonus (no guarantee). Fleet gotchas: (1) **deploy write-stampede** — entry readable tabhi jab pehla response stream hona shuru ho, to 50 concurrent identical requests = 50 full-price writes, 0 reads; fix = single-flight (1 bhejo, first token ka wait, phir N−1) ya `max_tokens: 0` pre-warm — ticketing AvailabilityCache ka SETNX fill-lock, provider edition. (2) **Model-scoped namespace** — `model_router` ka fallback outage pe dusre model pe jaata hai = cold cache = outage ke waqt hi input cost full; cheap-model cascade bhi isi tax se cache reuse todta hai. (3) **Workspace isolation + silent regression** — staging/prod alag workspace = alag caches (low hit-rate pe pehle YE check karo), aur sabse mehenga failure hamesha silent hai: standing integration test chahiye "second identical request → cache_read > 0".</details>

---

<!-- Next lesson's section goes here. Keep each lesson small: 2 easy + 1 conceptual. -->
