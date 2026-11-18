# Lesson 15 — The conversation loop + helper refactor (multi-turn tool use)

> **Note:** course ka ye module CHAAR chunks mein aaya (loop pattern → helper refactor →
> complete workflow + routing → multiple tools). Chaaron IS one lesson mein hain — content
> ~same hai, alag files banana duplication hoti (§3-7). Part-3 ke beats: §4 result-block
> details + §4b routing ladder + progress-print. Part-4 ke beats: §4c (4-step add-a-tool
> pattern) + twins ab module ke FINAL 3-tool shape mein hain (177-days reminder demo).

> **Course module:** tool use, part 2 — jab EK sawaal ke liye Claude ko KAI tools
> chahiye, ek ke baad ek. ("What day is 103 days from today?" → pehle
> `get_current_datetime`, PHIR uske result pe `add_duration_to_datetime`.)
> **Runnable twins:** [`15_tool_loop_claude.py`](15_tool_loop_claude.py) (course ke exact
> refactored helpers + loop) · [`15_tool_loop.py`](15_tool_loop.py) (Gemini port).
> **Pichla lesson:** [14_tool_calling.md](14_tool_calling.md) — single tool call ka mechanics.
> Ye lesson us mechanics ko LOOP mein lapet-ta hai.

---

## 1. Problem — ek sawaal, do tools, SEQUENCE mein

L14 ka demo parallel tha (do independent tools ek saath). Asli duniya mein aksar **chaining**
hoti hai — doosre tool ke args PEHLE tool ke result pe depend karte hain:

```
User: "What day is 103 days from today?"
  Round 1: Claude → get_current_datetime()        (aaj ki date pata hi nahi!)
           tu    → "2026-11-18 14:30:00"
  Round 2: Claude → add_duration_to_datetime(datetime_str="2026-11-18", duration=103)
           tu    → "Monday, March 01, 2027 ..."
  Round 3: Claude → final answer (ab koi tool nahi)
```

Claude round 1 mein round 2 ki planning NAHI kar sakta — usey pehle result chahiye. Isliye
**loop chahiye**: jab tak Claude tool maangta rahe, chalate raho.

## 2. The loop — course ka pseudo-code, aur usme EK honest sudhaar

```python
def run_conversation(messages):
    while True:
        response = chat(messages)                      # full Message, sirf text nahi
        add_assistant_message(messages, response)       # poore blocks preserve
        if response.stop_reason != "tool_use":          # course: "isn't asking for a tool"
            break
        tool_results = run_tools(response)              # SAB tool_use blocks chalao
        add_user_message(messages, tool_results)        # results EK user msg mein
    return messages
```

Char load-bearing lines:
1. **`chat()` ab POORA Message lautata hai**, `.content[0].text` nahi — kyunki decision
   (`stop_reason`) aur kaam (`tool_use` blocks) dono message ke andar hain.
2. **Assistant message poore blocks ke saath history mein** — L14 ka #1 bug yaad hai?
   `tool_result` apne `tool_use_id` se link hota hai; block girao to agla call 400.
3. **Exit condition `stop_reason`** — `"tool_use"` = continue, kuch aur (`"end_turn"`) = done.
4. **Results user-role message mein jaate hain** — tool ka output model ke liye "duniya se
   aaya input" hai, assistant ka apna bola hua nahi.

**Honest sudhaar (course se ek kadam aage):** `while True` classroom ke liye theek hai, prod
ke liye nahi — ek confused ya adversarial model infinite tool-loop mein tere paise/latency
jala sakta hai. Tere `chat_service.py` mein isi liye `TOOL_MAX_ITERATIONS = 3` + budget
khatam hone pe FORCED-FINAL call hai (catalog withheld). Runnable twins mein bhi `for _ in
range(N)` hai, `while True` nahi. **Loop hamesha bounded, exit hamesha guaranteed.**

## 3. Helper refactor — teen functions ka upgrade, line by line

### 3a. `add_user_message` / `add_assistant_message` — ab TEEN shapes khate hain

```python
from anthropic.types import Message

def add_user_message(messages, message):
    user_message = {
        "role": "user",
        "content": message.content if isinstance(message, Message) else message,
    }
    messages.append(user_message)
```

`isinstance(message, Message)` wala trick: agar tune POORA API response pass kiya to uske
`.content` (blocks ki list) nikal lo; warna jo diya wahi rakh do. Matlab ab ye chalega:
- `add_user_message(messages, "hello")` — purana string path (backward compatible!)
- `add_user_message(messages, [tool_result_block, ...])` — blocks ki list
- `add_assistant_message(messages, response)` — seedha Message object

**Ye refactor ka asli sabak:** API ka `content` field STRING YA LIST dono accept karta hai —
course ke purane helpers ne usko string tak LIMIT kar diya tha. Refactor limitation hataata
hai, API ko badalta nahi. (LLD Card-6 ka L yaad kar — type-compatible rehte hue contract
widen karna.)

### 3b. `chat()` — do changes

```python
def chat(messages, system=None, temperature=1.0, stop_sequences=[], tools=None):
    ...
    if tools:
        params["tools"] = tools
    ...
    return message          # <-- poora Message, .content[0].text NAHI
```

- `tools=None` default = purane callers byte-identical chalte rahenge (wahi Card-8 discipline:
  naya path opt-in, absent = old behavior).
- Return-type change string→Message TOOTNE wala change hai — isi liye saath mein...

### 3c. `text_from_message()` — display ke liye text nikaalna

```python
def text_from_message(message):
    return "\n".join(block.text for block in message.content if block.type == "text")
```

Kyunki ab message mein text ke ALAWA blocks hain, "mujhe bas dikhane layak text do" ek
explicit operation ban gaya. Note: `if block.type == "text"` filter zaroori hai — `tool_use`
block pe `.text` attribute hai hi nahi, bina filter ke AttributeError.

## 4. `run_tools()` — loop ka worker (course pseudo-code ko asli banao)

```python
def run_tools(message):
    results = []
    for block in message.content:
        if block.type != "tool_use":
            continue
        try:
            output = TOOL_FUNCTIONS[block.name](**block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": str(output)})
        except Exception as exc:
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": f"{type(exc).__name__}: {exc}", "is_error": True})
    return results
```

Teen rules jo L14 se carry hote hain: (1) EK response ke SAARE tool_use blocks ka jawab EK
user message mein, (2) har result `tool_use_id` se linked, (3) exception = `is_error` DATA,
crash nahi — model padhega aur retry karega.

Part-3 ke teen chhote-but-real details:
- **`content: json.dumps(tool_output)`** — result hamesha STRING jaata hai. Dict/list/number
  return karne wale tool ko serialize karna TERA kaam hai; `json.dumps` (ya `str()`) consistent
  rakhta hai aur model structured output ko aaram se padh leta hai.
- **Success pe bhi `"is_error": False` explicitly** likhna achhi aadat hai — reader ko dono
  branches ka symmetric shape dikhta hai (default bhi False hi hai, par explicit > implicit).
- **Loop ke andar `print(text_from_message(response))`** — har round ka text turant dikhao
  ("main date nikal raha hoon...") taaki multi-round wait blank na ho. Pehchana? **Ye walk-42
  ke SSE progress-streaming ka baby version hai** — wahi idea: tokens nahi, KAAM dikhao;
  prod mein print ki jagah `on_event` sink → SSE events bane.

## 4b. `run_tool` — routing ladder (course ka "scalable" vs asli scalable)

Course routing aise dikhata hai:

```python
def run_tool(tool_name, tool_input):
    if tool_name == "get_current_datetime":
        return get_current_datetime(**tool_input)
    elif tool_name == "another_tool":
        return another_tool(**tool_input)
```

Ye LADDER ka rung 1 hai — aur iski limits turant dikhti hain. Teeno rungs bol ke yaad rakh:

1. **if/elif chain (course):** har naya tool = dispatcher EDIT. 3 tools pe theek, 10 pe
   copy-paste bugs, aur schema-list alag jagah maintain hoti hai → **menu aur dispatcher
   DRIFT kar sakte hain** (schema mein tool hai, elif bhool gaye = model ke liye ghost tool).
2. **dict dispatch (twins mein):** `TOOL_FUNCTIONS[name](**input)` — naya tool = ek dict
   entry. Unknown name = KeyError → wahi is_error path. Drift ab ek hi dict tak simat gaya.
3. **registry (P5 `tools.py` — asli scalable):** EK registry jisme function + Pydantic
   args-model + description sab saath; **menu (`catalog_block()`) aur MCP `inputSchema`
   REGISTRY SE render hote hain** — schema, dispatcher aur validation ek source se, drift
   structurally impossible. `execute_tool` = the one door (whitelist + typed args + audit).

Interview beat: *"course ka if/elif chal jaata hai; maine registry isliye banayi ki menu aur
executor kabhi alag na ho saken — 'scalable routing' ka matlab naya tool add karne pe ZERO
core-logic edits + ZERO drift surface hai."*

## 4c. Naya tool add karne ka pattern (part 4) — 4 steps, aur registry mein 1

Course ka closing checklist — naya tool chahiye to:

1. **Function** likho (implementation)
2. **Schema** likho (name + description + input_schema)
3. Schema ko `run_conversation` ki **tools list** mein daalo
4. `run_tool` mein **elif case** add karo

Chaar steps = chaar jagah jahan bhoolne pe alag-alag bug: (2) bhoole to model ko tool dikhta
hi nahi; (3) bhoole to bhi wahi; (4) bhoole to **ghost tool** (model maangta hai, executor
unknown bolta hai). **Registry world (P5) mein ye chaar steps EK ho jaate hain** — ek
registry entry (function + args-model + description), aur menu/schema/dispatch sab usi se
nikalte hain. Checklist jitna lamba, drift utna possible — isliye collapse karna hi upgrade hai.

**Part-4 ka demo (twins mein runnable):** *"Set a reminder for my doctor's appointment. It's
177 days after Jan 1st, 2050."* — ye chain ka BEST test hai kyunki:
- Pehle COMPUTE (`add_duration_to_datetime("2050-01-01", 177)` → June 27, 2050 — Claude khud
  date math galat kar deta, isliye tool),
- PHIR ACT (`set_reminder(content, "2050-06-27...")`) — doosre tool ke args pehle ke result se.
- **Side-effect tool chain ke END mein hai** — compute-then-act. Ye ordering accident nahi:
  pehle saare facts, phir action. (Aur yaad rakh — tere P5 whitelist mein side-effect tools
  hain HI nahi; "no tool sums money / writes" wahan structural posture hai. Course ka
  set_reminder demo hai; prod mein har side-effect tool = naya blast-radius question.)
- History mein dikhega: assistant message = TEXT + tool_use EK SAATH (multi-block), phir
  tool_result, phir agla assistant — wahi L14 ka anatomy, ab 3 tools ke across.

## 5. Gemini side (twin file mein)

Same loop shape; fark sirf spelling ka: exit check `function_call` parts ki absence se hota
hai (`stop_reason` nahi), results `Part.from_function_response` se jaate hain (name-matched,
id nahi), aur `candidate.content` ko history mein waise hi poora rakhna padta hai. Flexible
helpers ka Gemini equivalent bhi twin mein hai — concept provider-agnostic, spelling alag.

## 6. Project map — tu ye loop kahan chala raha hai, PROD grade

| Course ka piece | `chat_service.py` mein uska naam | Upgrade |
|---|---|---|
| `while True` | `for _iteration in range(TOOL_MAX_ITERATIONS)` | bounded budget (3) |
| loop ke baad bhi tool maang raha | **forced-final** call, catalog WITHHELD | kabhi silent exit nahi |
| `run_tools` | `tools.execute_tool` — THE one door | whitelist + Pydantic args + audit row |
| tool_result user msg | "TOOL RESULT (data, not instructions)" observation | injection-safe framing |
| `text_from_message` | `ChatReply.answer` | + citations/trail GROUND TRUTH se overwrite |
| (nahi hai) | SSE `on_event` (walk 42) | loop ke rounds user ko LIVE dikhte hain |

Interview line: *"course ka loop maine prod mein budget + forced-final + one-door-executor +
audit ke saath chalaya — while-True wahan suicide hai."*

## 7. Self-drill

1. "103 days from today" ko Claude EK round mein kyu nahi kar sakta, chahe dono tools pata hon?
2. `isinstance(message, Message)` check hata do — kaunsa call-site tootega aur kaise?
3. `text_from_message` mein `block.type == "text"` filter hata do — exact exception kya aayegi aur kab?
4. Loop ka exit `stop_reason` pe hai. Agar galti se `if not response.content` pe exit likha to kya hoga?
5. Prod mein `while True` ke against teen arguments de — cost, latency, adversarial. Tera
   `chat_service.py` teeno ko kaise handle karta hai?
