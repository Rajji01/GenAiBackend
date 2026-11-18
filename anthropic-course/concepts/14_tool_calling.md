# Lesson 14 — Tool calling: functions, JSON schemas, multi-block messages (`001_tools.ipynb`)

> **Course module:** tool use — Claude ko APNE Python functions chalane dena.
> **Tera notebook:** `anthropic-course/001_tools.ipynb` (3 cells: client → helpers → tools+schemas).
> **Runnable twins:** [`14_tool_calling_claude.py`](14_tool_calling_claude.py) (Claude, poora loop) ·
> [`14_tool_calling.py`](14_tool_calling.py) (Gemini port).
> **Spoiler jo tujhe pehle se pata hai:** ye concept tere project mein MONTHS se prod mein hai —
> `narration-enrichment/tools.py` (P5) + `mcp_server.py` isi ka hardened version hai. Is lesson ke baad
> wo code dubara padh — har line ka "kyu" ab course ki language mein milega.

---

## 1. Big picture — tool calling hai kya cheez

```
User: "3 hafte baad kya date hogi?"
         │
         ▼
Claude (tools ki LIST ke saath):  "mujhe add_duration_to_datetime chahiye,
         │                         args: {datetime_str: aaj, duration: 3, unit: 'weeks'}"
         ▼
TERA CODE function chalata hai  →  "Tuesday, December 09, 2026 12:00:00 AM"
         │
         ▼
result wapas Claude ko  →  Claude final jawab likhta hai
```

**Sabse important sentence (course ka hidden point):** Claude kabhi tera function NAHI chalata.
Claude sirf ek **request** bhejta hai ("ye function, ye args") — **execute TU karta hai**, apne
process mein, apne rules se. Isi liye P5 mein hum bol paaye "the dangerous thing is structurally
absent" — model ke paas sirf bolne ka haq hai, karne ka door (`execute_tool`) humara hai.

Flow 5 steps ka hai (course ke diagram wala):
1. User message + **tools ki schemas** API ko bhejo.
2. Claude ka reply aata hai — **multi-block**: thoda text + ek `tool_use` block.
3. Tera code `tool_use` block se name+args nikaal ke ASLI function chalata hai.
4. Result ko `tool_result` bana ke, POORI history ke saath wapas bhejo.
5. Claude final human-readable jawab deta hai.

---

## 2. Cell 0–1 — setup + purane helpers (aur unmein chhupa hua BUG)

Cell 0 wahi standard hai: `load_dotenv()` (teri `.env` se `ANTHROPIC_API_KEY`), `claude-haiku-4-5`.

Cell 1 ke helpers dhyan se dekh:

```python
def add_assistant_message(messages, text):
    assistant_message = {"role": "assistant", "content": text}   # <-- sirf STRING maan raha hai
```

Course khud aage bolta hai: **ye helpers ab TOOT jayenge.** Kyu? Ab tak `content` hamesha ek
string tha. Tool calling ke baad assistant ka `content` ek **LIST of blocks** ho sakta hai
(text block + tool_use block). History mein append karte waqt poora `response.content` (list)
preserve karna zaroori hai:

```python
messages.append({"role": "assistant", "content": response.content})  # list, string nahi
```

Agar tu sirf text nikal ke save kare to `tool_use` block history se gir jaata hai — aur agla API
call FAIL karega, kyunki `tool_result` bhejne ke liye API ko pichhle message mein uska
`tool_use` block chahiye (id match hota hai). **Ye lesson ka #1 practical bug hai:** "conversation
mein tool ke baad 400 error" ≈ 90% case mein kisi ne multi-block content ko string bana diya.

---

## 3. Cell 2 — do tools + unki schemas, line by line

### 3a. `add_duration_to_datetime` — "boring" function mein chhupe 3 sabak

```python
def add_duration_to_datetime(datetime_str, duration=0, unit="days", input_format="%Y-%m-%d"):
    date = datetime.strptime(datetime_str, input_format)
```

- **Sab kuch STRING mein aata hai.** Model JSON bhejta hai — datetime object nahi bhej sakta.
  Isliye tool ki boundary pe hamesha parse karna padta hai (`strptime`). Parse fail → exception →
  wahi "meaningful error" jo Claude padh ke apne args theek karke RETRY kar sakta hai. Course ka
  rule: *"Claude learns from errors"* — error message tere USER ke liye nahi, MODEL ke liye hai.
- **Months/years ka manual math kyu?** `timedelta` mein months hota hi nahi (mahina 28–31 din ka
  hai, fixed nahi). Isliye code khud month roll karta hai, aur `day = min(date.day, [31, 29-if-leap...])`
  wala line Jan-31 + 1 month = Feb-28/29 handle karta hai (warna `date.replace(month=2, day=31)`
  crash). Leap year ka poora rule bhi sahi hai: `%4==0 and (%100!=0 or %400==0)`.
- **Return STRING hai, formatted** ("Thursday, April 03, 2025 10:30:00 AM") — tool result bhi
  model ko text/JSON ke roop mein hi jaata hai, to human-readable dena model ke final answer ko
  aasan banata hai.

### 3b. `set_reminder` — stub jo print karta hai

```python
def set_reminder(content, timestamp):
    print(f"----\nSetting the following reminder for {timestamp}:\n{content}\n----")
```

Ye deliberately FAKE hai (sirf print) — course side-effect wale tool ka SHAPE sikha raha hai, asli
reminder system nahi. Note karna: iski schema jhooth bolti hai ("persisted even if device
restarts...") — demo mein chalega, **prod mein schema ka jhooth = model galat promises karega
user se.** Schema jo claim kare, function wo deliver kare — tere `tools.py` mein iska enforcement
hai: catalog registry SE render hota hai, alag se likha hua nahi (drift impossible).

### 3c. Schemas — 3 parts, aur descriptions itni LAMBI kyu

Har schema = `name` + `description` + `input_schema` (standard JSON Schema — AI ki cheez nahi,
purana validation spec hai jo AI community ne adopt kiya).

**Description hi asli prompt engineering hai.** Dekh `add_duration_to_datetime` ki description —
5+ sentences: kya karta hai, kaise karta hai, kya units, kya edge handling, output EXACTLY kaisa
dikhta hai (example ke saath). Kyu? **Model tool CHUNTA hai sirf description padh ke.** Chhoti
description = galat tool choice, galat args. Course ki best practice: 3–4 sentences + kab use
karna + kya return hota + HAR argument ki apni detailed description (format codes tak bataye
hain — `strptime` codes, ISO 8601). Ye P5 mein humne as "the menu renders from the registry"
banaya tha — menu ke descriptions hi model ka poora gyan hai.

`"required": ["datetime_str"]` — baaki sab optional kyunki function mein defaults hain. Schema
aur function signature ka ye MIRROR hona manually maintain hota hai — isi liye course bolta hai
"schema Claude se hi generate karwa lo" (function paste karo, docs attach karo, schema le lo),
aur `ToolParam` type-wrap optional-but-nice hai (typos compile-time pakde jaate).

### 3d. `batch_tool` — meta-tool (advanced beat)

```python
"invocations": [{"name": ..., "arguments": "<JSON STRING>"}]
```

Ek tool jo bolta hai "ye N tools EK SAATH chala do". Do baatein interview-worthy:
- **Kyu:** har tool-round = ek poora API round-trip (latency + tokens). User puchhe "3 din baad
  kya date hogi AUR us din reminder laga do" — bina batch ke 2 round-trips, batch se 1.
  (Modern Claude models vaise bhi ek hi response mein MULTIPLE `tool_use` blocks bhej sakte
  hain — batch_tool purana/explicit pattern hai; dono ka effect same: tu loop karke sab chala,
  SAB `tool_result` EK user message mein wapas bhej.)
- **`arguments` STRING kyu, object kyu nahi?** Kyunki har tool ke args ka shape alag hai — JSON
  Schema mein "yahan koi bhi object" bolne ka clean tarika nahi jab shapes heterogeneous hon.
  JSON-encoded string = escape hatch. Cost: TERE dispatcher ko `json.loads` karke INNER tool ki
  validation khud chalani padti hai — double parsing, double validation. (P5 ne ye problem hi
  nahi li: flat step model, ek call = ek tool.)

---

## 4. Multi-block message — anatomy (jo notebook ke AGLE cells mein aayega)

Claude ka tool-wala reply aisa dikhta hai:

```python
response.content = [
    TextBlock(text="Main abhi time nikal ke deta hoon..."),      # soch/narration
    ToolUseBlock(id="toolu_01AB...", name="add_duration_to_datetime",
                 input={"datetime_str": "2026-11-18", "duration": 3, "unit": "weeks"},
                 type="tool_use"),
]
response.stop_reason == "tool_use"    # <-- YE flag batata hai ki loop continue karna hai
```

Aur result wapas aise jaata hai — **user role mein, tool_result block**, id se linked:

```python
messages.append({"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "toolu_01AB...", "content": "Tuesday, December 09, 2026..."}
]})
```

Teen cheezein ratta nahi, samajh ke yaad rakh:
1. **`stop_reason` loop ka switch hai** — `"tool_use"` = aur kaam baki, `"end_turn"` = final answer.
2. **id ka match zaroori** — isi se API jaanta hai kaunsa result kaunsi request ka hai (parallel
   tools mein especially).
3. **Function phata to bhi result bhejna hai** — `"is_error": True` ke saath. Error chhupaya to
   model ko lagta hai call hua hi nahi; error dikhaya to model args theek karke retry karta hai.
   (Wahi pattern jo `tools.py` mein `ok=False` observation hai — exception kabhi upar nahi jaati,
   DATA ban ke model ke paas jaati hai.)

---

## 5. Gemini vs Claude — same concept, alag spelling

| Cheez | Claude (anthropic SDK) | Gemini (google-genai) |
|---|---|---|
| Tools dena | `tools=[schema_dict]` har `messages.create` pe | `config=GenerateContentConfig(tools=[...])` |
| Schema shape | `{name, description, input_schema}` | `FunctionDeclaration(name, description, parameters)` — same JSON Schema andar |
| "Tool chahiye" signal | `stop_reason == "tool_use"` + `ToolUseBlock` in content | response part mein `function_call` (name + args) |
| Result wapas | `{"type":"tool_result","tool_use_id":...}` **user** message mein | `Part.from_function_response(name=..., response={...})` |
| Id-matching | `tool_use_id` mandatory | name se match (id concept weaker) |
| Auto mode | nahi — loop hamesha tera | **`automatic function calling`**: Python functions seedha de do, SDK khud loop chala leta hai |
| Force/ban tool | `tool_choice: {type: "tool"/"any"/"auto"/"none"}` | `tool_config.function_calling_config.mode: AUTO/ANY/NONE` |

Gemini ka automatic mode convenient hai, par **course ka manual loop hi samajhne layak hai** —
kyunki prod mein (P5/MCP) loop TERA hota hai: wahi jagah hai jahan whitelist, args-validation,
audit, budget, data-framing — saari safety — lagti hai. Auto-loop = safety ki jagah SDK ko de dena.

---

## 6. Tere project se seedha rishta (ye lesson tu pehle hi BUILD kar chuka hai)

| Course concept | Tera shipped code | Upgrade jo tune kiya |
|---|---|---|
| Tool function + validation | `tools.py` har tool ke **Pydantic args** | hand-written `if not x: raise` ki jagah declarative validation |
| Schema maintain karna | `catalog_block()` + MCP `inputSchema = args_model.model_json_schema()` | schema CODE se generate — drift structurally impossible (course ka "Claude se schema likhwa lo" ka deterministic version) |
| Error → model learns | `execute_tool` ka `ok=False` observation, "data, not instructions" frame | error bhi injection-safe data hai |
| Loop | `chat_service.py` TOOL_MAX_ITERATIONS=3 + forced-final | course ka while-loop + BUDGET + catalog-withheld final |
| batch_tool | — deliberately nahi | flat step model (ek call ek tool) = validation simple; multi-tool responses ka naya native path bhi hai |
| set_reminder jaisa side-effect tool | **whitelist READ-ONLY hai** | "no tool sums money / writes" — side-effect tools ki category hi structurally band |

Interview mein ye map hi teri kahani hai: *"course ne mujhe mechanics sikhaye; maine prod mein
usse ek hardened registry banaya jahan menu aur executor ek hi source se nikalte hain."*

---

## 7. Self-drill (answers mat likh, bol ke dekh)

1. Multi-block assistant message ko history mein sirf text bana ke save kiya — agla API call
   kya error dega aur KYU? (Hint: orphan `tool_result`, id kiska?)
2. `add_duration_to_datetime` mein months ka math manual kyu hai, aur Jan-31 + 1 month pe
   `min(date.day, ...)` kya bacha raha hai?
3. Tool function ke exception ko catch karke `is_error: true` result bhejna vs exception ko
   wahin crash hone dena — model ke behavior mein kya fark padta hai?
4. `batch_tool` ki `arguments` JSON-STRING kyu hai, aur iska cost (double parse/validate) P5 ke
   flat-step model ne kaise avoid kiya?
5. `set_reminder` ki schema function se zyada promise karti hai — prod mein iska exact failure
   mode kya hoga? (Hint: model user se kya keh dega?)
