# Lesson 07 — Prompt evaluation

**Anthropic course concept** → Claude ([`07_prompt_eval_claude.py`](07_prompt_eval_claude.py)) +
Gemini ([`07_prompt_eval.py`](07_prompt_eval.py)). Interview Qs: [`../INTERVIEW.md`](../INTERVIEW.md) "Lesson 07".

---

## The concept

Two different things:
- **Prompt engineering** = *how to write* a good prompt (multishot/few-shot examples, XML-tag
  structure, clear instructions, system prompts…).
- **Prompt evaluation** = *measuring how well* a prompt works, with **automated tests** — test
  against expected answers, compare prompt versions, catch errors.

**Three paths after you write a prompt:**
1. Test once, ship → breaks in prod on unexpected inputs. ❌
2. Test a few times + tweak a corner case → better, but users still surprise you. ⚠️
3. **Run it through an eval pipeline → score it → iterate on objective metrics.** ✅ More work, far
   more reliable. **This is evaluation-first.**

Why 1 & 2 are traps: everyone underestimates how weird real user inputs get. Eval catches problems
in *development* instead of after users hit them.

## The mini-pipeline (what the code does = Option 3)
```
golden dataset (input + expected)  →  run the prompt on each  →  grade  →  score X/N
                                   →  tweak the prompt, re-run, compare scores objectively
```
The demo classifies sentiment against 5 labelled cases and prints a pass-rate. Code-graded (exact
match) because the output is a fixed label; open-ended outputs need an **LLM-as-judge** instead.

## Where this lives in my project — this is the CROWN JEWEL 👑

My narration project is a full **Option-3** implementation, not a toy:
- **Golden dataset** — `eval/golden_dataset.json` (17 cases) + `eval/golden_disputes.json` (8, incl.
  a required prompt-injection case). → exactly the "input + expected" above, at scale.
- **`eval/run_eval.py`** — runs the real pipeline, scores per-field.
- **Accuracy vs reliability split** — a timeout/quota failure is a *reliability* finding, not a
  *correctness* one (most tutorials conflate them).
- **Eval-as-a-system** — results persist to `eval_runs` + `eval_results`; `GET /eval/history`
  surfaces per-case pass-rate over time (drift tracking).
- **LLM-as-judge** (P6 `dispute_judge.py`) — grades open-ended proposals on a rubric; the objective
  field is cross-checked by `==` and the judge's opinion overridden on divergence (the judge's judge).
- **Fail-closed threshold gate** — `run_eval_disputes.py` exits non-zero if class-accuracy < 80% or
  grounded-mean < 1.5 → a deploy is *gated* on eval pass-rate. That's Option 3 taken to CI.

So the course taught *why* eval matters; I built the whole pipeline. In an interview, "how do you
know your prompt/LLM app is good?" → walk this. It's the demo-vs-production separator.

## The step-by-step DATA TRACE — har step pe input kya tha, output kya bana (live run 2026-11-09, real values)

Ek case ko poore pipe se guzarte hue dekho: **`"Worst purchase ever, totally broke on day one."`**
(claude file `07_prompt_eval_claude.py`; Gemini twin mein sirf step 3-4 ka SDK shape badlega).

```text
STEP 0 · dataset se case utha
  input  : CASES[1]
  output : {"text": "Worst purchase ever, totally broke on day one.", "expected": "negative"}
           └── "expected" abhi SIRF grader ke liye hai — model ise KABHI nahi dekhta.

STEP 1 · classify(text) → messages list banti hai
  input  : "Worst purchase ever, totally broke on day one."
  output : messages = [
             {"role": "user", "content": "Worst purchase ever, totally broke on day one."}
           ]
           └── sirf user turn; system yahan NAHI hai (Anthropic mein system top-level jata hai).

STEP 2 · chat(messages, system=SYSTEM) → API params assemble
  input  : messages (upar wala) + SYSTEM string
  output : params = {
             "model": "claude-haiku-5-5",
             "max_tokens": 1000,                    ← required param; ceiling hai, target nahi
             "messages": [ {role:user, content:"Worst purchase ever..."} ],
             "system": "Classify the sentiment. Respond with EXACTLY one word: ..."
           }

STEP 3 · client.messages.create(**params) → WIRE pe jata hai, Message object wapas
  input  : params (upar)
  output : Message(
             content=[ TextBlock(type="text", text="negative") ],   ← Claude-5 mein yahan
             stop_reason="end_turn", ...                              thinking block BHI aa
           )                                                          sakta hai text se pehle!

STEP 4 · text_of(message) → content list me se PEHLA type=="text" block
  input  : message.content = [TextBlock(type="text", text="negative")]
  output : "negative"
           └── naive content[0].text yahan isliye nahi — thinking block pehla ho to crash.

STEP 5 · .strip().lower().rstrip(".") → NORMALIZE
  input  : "negative"            (is run me clean tha; "Negative." bhi aa sakta tha)
  output : "negative"
           └── formatting forgive, MEANING strict — warna "Positive." false-FAIL hota.

STEP 6 · grade: got == expected → GRADE
  input  : got="negative", expected="negative"  (STEP 0 ka chhupa hua label ab khulta hai)
  output : ok = True → passed += 1

STEP 7 · saare 5 cases ke baad → SCORE (the number)
  output : passed=5, total=5 → 5/5 = 100%
```

**Poore run ka REAL output (2026-11-09, claude-haiku-5-5, 5 calls):**

```text
[PASS] expected=positive got=positive     | This product is amazing, I love it!
[PASS] expected=negative got=negative     | Worst purchase ever, totally broke on day
[PASS] expected=neutral  got=neutral      | It arrived on Tuesday.
[PASS] expected=neutral  got=neutral      | meh, it's fine I guess
[PASS] expected=positive got=positive     | Absolutely fantastic, exceeded expectation

Score: 5/5 = 100%
```

Haiku ne tricky "meh, it's fine I guess" bhi neutral hi bola — 100% honest result, cherry-pick nahi
(§3-6). Ab Option-3 ka khel: `SYSTEM` se `"No other text."` hata ke dobara chalao — model baat
karna shuru karega, STEP 5 ka normalize usse bacha nahi payega (woh sirf case/punctuation forgive
karta hai, extra WORDS nahi), STEP 6 ka `==` fail hoga, score girega. Wapas daalo → recover.
**Prompt ka har change ab is number se naapa jata hai — yahi prompt evaluation hai.**

Yaad rakhne wala map: STEP 0 = golden dataset · STEP 2 ka SYSTEM = prompt-under-test ·
STEP 5 = grader-forgiveness · STEP 6 = code-grading (`==`) · STEP 7 = the objective score.
Mere project me yahi 7 steps `eval/run_eval.py` + `eval/golden_dataset.json` + `/eval/history`
ban jate hain — scale + persistence ke saath.
