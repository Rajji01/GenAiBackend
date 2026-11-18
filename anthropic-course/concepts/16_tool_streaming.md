# Lesson 16 — Tool streaming + fine-grained (eager) input streaming

> **Course module:** streaming (L05) × tools (L14/15) — jab Claude tool ke ARGUMENTS
> generate kar raha ho, wo bhi live stream hon.
> **Runnable twins:** [`16_tool_streaming_claude.py`](16_tool_streaming_claude.py) ·
> [`16_tool_streaming.py`](16_tool_streaming.py) (Gemini — honest difference, §5).
> **⚠️ API-drift alert (is lesson ka sabse kaam ka hissa):** course ka `fine_grained=True`
> unke apne helper ka parameter hai, aur jo beta header us waqt tha
> (`fine-grained-tool-streaming-2025-05-14`) **ab legacy hai**. 2026 ke API mein ye feature
> **beta nahi hai**: tool DEFINITION pe `eager_input_streaming: true` set karo, regular
> `client.messages.stream(...)` use karo, koi beta header nahi. Concept same, spelling nayi —
> details §4.

---

## 1. Kya stream hota hai jab tool call ban rahi ho

L05 mein text ke liye `ContentBlockDelta` dekha tha. Tool args ke liye SDK ka stream helper
ek naya event deta hai — **`input_json`** — do properties ke saath:

```python
with client.messages.stream(..., tools=[...]) as stream:
    for event in stream:
        if event.type == "input_json":
            event.partial_json   # abhi aaya hua JSON ka TUKDA
            event.snapshot       # ab tak ka CUMULATIVE JSON (sab tukde jod ke)
```

- `partial_json` = incremental chunk (append-print karne layak).
- `snapshot` = running total — "ab tak ke args kya hain" ek jagah. Progress-UI ke liye
  snapshot asaan hai; raw pipe ke liye partial.

Wire pe ye `content_block_delta` events hain jinke `delta.type == "input_json_delta"` hota
hai — SDK helper unhe is saaf `input_json` event mein lapet deta hai.

## 2. Default behavior — API BUFFER + VALIDATE karta hai (delay-then-burst)

Sabse non-obvious cheez: **streaming on hone ke bawajood API har chunk turant nahi bhejta.**
Wo chunks ko rok ke rakhta hai jab tak ek **poora top-level key-value pair** complete na ho
jaaye, use schema ke against validate karta hai, PHIR us key ke saare buffered chunks ek
saath chhod deta hai. Course ke example schema pe:

```json
{ "abstract": "...", "meta": { "word_count": 847, "review": "..." } }
```

1. `abstract` ki poori value complete hone ka intezaar → validate → **burst** mein saare
   chunks.
2. Phir `meta` OBJECT poora complete hone ka intezaar (word_count samet!) → validate → burst.

Isliye "streaming hai par ruk-ruk ke phat-ta kyu hai?" ka jawab: **validation buffer**.
Fayda: tumhe hamesha schema-valid, parse-able JSON milta hai; API galat values ko string
mein wrap tak kar deta hai. Nuksan: nested object ke ANDAR ki early value (`word_count`)
tumhe tab tak nahi milti jab tak poora object na ban jaaye.

## 3. Fine-grained / eager streaming — validation OFF, chunks turant

Jab delay unacceptable ho (live arg-progress dikhana, partial result pe processing shuru
karni) to buffering band kar sakte ho. **Trade saaf-saaf bol ke:** ab chunks waise hi aate
hain jaise model ne likhe — **API-side JSON validation GAYAB**. Matlab:

- `"word_count": undefined` jaisa INVALID JSON aa sakta hai (undefined JSON mein hota hi nahi),
- `max_tokens` pe katne se TRUNCATED (incomplete) JSON aa sakta hai,
- isliye **har parse guard karo**:

```python
try:
    args = json.loads(snapshot)
except json.JSONDecodeError:
    ...  # abhi incomplete/invalid — agle snapshot pe phir try, ya final pe error-handle
```

Aur tool chalane se pehle `stop_reason` check karo (`max_tokens` pe ruka ho to input
aadha hai — chalana hi galat). Ye wahi L14 discipline hai — "validation API ne nahi ki to
TUMHARI boundary karegi" — tere `tools.py` mein Pydantic args-gate exactly isi liye
EXECUTOR ke paas hai, transport ke bharose nahi.

## 4. Course ka `fine_grained=True` vs AAJ ka API (drift table)

| | Course (us waqt) | 2026 API (current) |
|---|---|---|
| Naam | "fine-grained tool calling" | **eager input streaming** |
| Kaise on | unke helper ka `fine_grained=True` → beta header `fine-grained-tool-streaming-2025-05-14` | **tool definition pe `eager_input_streaming: true`** |
| Beta header | chahiye tha | **nahi** — regular `client.messages.stream(...)`, no `client.beta.*` |
| Scope | poore request pe | **per tool** — jis tool ke args stream karne hain sirf usi pe |
| Validation | off | off (same) — guard the parse, check stop_reason |

Lesson ka meta-sabak: **API drift real hai** — course ka pattern record karo, par likhte
waqt current docs se verify karo (ye repo yahi karta hai: §3-13 ka claude-api check).
Kab use karna: live arg-progress UX, partial-result processing, buffering ki delay-burst
feel unacceptable ho — AUR tum robust JSON-error handling likhne ko tayar ho. Zyadaatar
apps ke liye **default (buffered+validated) hi sahi hai.**

## 5. Gemini side — honest difference

Gemini streaming (`generate_content_stream`) mein TEXT to chunks mein aata hai, par
**`function_call` part POORA ek chunk mein aata hai** — partial-args streaming ka koi
equivalent nahi hai. Matlab Gemini pe "tool args live dikhao" feature banta hi nahi;
jo banta hai wo twin file mein hai: text stream + complete function_call receive. Ye
difference khud interview-worthy hai: "args streaming Anthropic-specific granularity hai;
Gemini atomic function_call deta hai."

## 6. Tere project se rishta — DO alag streams ko confuse mat karna

Walk-42 ka SSE (`/chat/{id}/stream`) **progress events** stream karta hai (retrieval →
thinking → tool-naam → final) — tool ke ARGS nahi. Ye lesson ARGS-level streaming hai —
ek level neeche. Dono ka decision framework same hai ("kya dikhana user ke liye useful
hai"), par: progress events = sasta, provider-agnostic, contract-safe (walk 42 ka poora
argument); arg-streaming = Anthropic-specific, validation-trade wala, tab jab arguments
KHUD user-facing content hon (jaise save_article ka abstract live type hota dikhe).
P5/tere chat mein args chhote hain (count_transactions ka merchant) — wahan arg-streaming
ceremony hota (§3-7); save_article jaise "tool-as-document-writer" pattern mein hi iski
value hai.

## 7. Self-drill

1. Default mode mein `word_count` late kyu milta hai jabki model ne use pehle hi likh
   diya tha? Buffer kis granularity pe flush hota hai?
2. Eager mode mein `json.loads(snapshot)` har event pe fail ho sakta hai — kaunse DO
   alag reasons se, aur dono ka handling alag kyu hai?
3. Course ka `fine_grained=True` aaj ke SDK mein kahan chala gaya? Beta header ka kya hua?
4. Walk-42 ka SSE aur ye lesson — dono "streaming + tools" hain. Kya stream hota hai har
   ek mein, aur kis surface pe kaunsa justify hota hai?
5. Eager mode mein tool EXECUTE karne se pehle kaunse 2 checks zaroori hain jo default
   mode mein API tumhare liye karta tha?
