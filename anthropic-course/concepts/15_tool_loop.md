# Lesson 15 — The conversation loop + helper refactor (multi-turn tool use)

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
