# Lesson 18 — The web search tool (server tools)

> **Course module:** built-in tools, part 2 — web search. **Setup note (course bhi bolta
> hai):** org settings mein Web Search ENABLE karna padta hai
> (console.anthropic.com → settings → privacy), warna request error degi.
> **Runnable twins:** [`18_web_search_claude.py`](18_web_search_claude.py) ·
> [`18_web_search.py`](18_web_search.py) (Gemini ka direct equivalent: google_search
> grounding).
> **Version note:** course ka `web_search_20250305` tere `claude-haiku-4-5` ke liye AAJ BHI
> sahi hai (basic variant). Naye models (Opus/Sonnet 4.6+ aur 5.x family) pe newer
> `web_search_20260209` variant hai (dynamic filtering) — model badle to type badhti hai,
> wahi L17 wala version-per-model pattern.

---

## 1. Tool taxonomy COMPLETE — teen tiers, ek line mein yaad rakh

| Tier | Schema kiski | EXECUTION kiski | Lesson |
|---|---|---|---|
| Custom tool | teri | **teri** (handler + loop) | L14–15 |
| Anthropic-defined | unki (stub bhejo) | **teri** (text editor ka handler tune likha) | L17 |
| **Server tool** | unki (stub bhejo) | **UNKI — Anthropic ke infra pe** | **L18** |

Web search = server tool: **koi handler nahi, koi tool_result wapas bhejna nahi, L15 ka
loop bhi nahi.** Claude search karta hai, results padhta hai, follow-up searches khud
decide karta hai — sab EK HI response ke andar (server-side mini agent-loop). Tere paas
sirf multi-block response aata hai jise parse/render karna hai.

## 2. Schema — teen fields, teeno ka matlab

```python
{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}
```

- **`max_uses` = COST guard, suggestion nahi.** Har search billed hai, aur Claude initial
  results dekh ke follow-up searches khud karta hai — bina cap ke ek sawaal 10 searches
  kha sakta hai. Ye tere walk-8 token-bucket / TOOL_MAX_ITERATIONS ka server-side cousin
  hai: **agentic loop jahan bhi ho, budget wahan ho.**
- **`allowed_domains`** — searches ko authoritative sources tak limit karo (course ka
  example: medical sawaal → `["nih.gov"]` → evidence-based results, random blogs nahi).
  Ulta `blocked_domains` bhi hai — **dono ek saath NAHI** (API reject karta hai).
  Product-sense beat: domain-restriction = "grounding quality" ka sabse sasta lever.

## 3. Response ka block-zoo — kaun kya hai

Ek web-search response mein 4–5 TARAH ke blocks aa sakte hain, order mein:

1. **`text`** — Claude ka narration ("let me search for...").
2. **`server_tool_use`** — EXACT query jo Claude ne bheji (`input.query`). Transparency:
   user ko dikha sakte ho "ye search hua".
3. **`web_search_tool_result`** — results container. **⚠️ PITFALL jo course nahi batata:**
   success pe iska `.content` ek **LIST** hai (web_search_result blocks — title, url),
   par ERROR pe (`max_uses_exceeded` waghaira) `.content` ek **OBJECT** hai
   (`{error_code: ...}`) — **HTTP 200 ke saath, koi exception nahi raised!** Index karne
   se pehle type-branch karo, warna error-case pe tera renderer phat-ta hai.
4. Phir **`text` blocks WITH `citations`** — final answer ke jin hisson ko sources support
   karte hain unke saath citation objects: `cited_text` (exact quoted text), `url`,
   `title`. Render: inline citation + source list upar.

## 4. Citations — "earned citations" ka server-side version

Citation objects ANTHROPIC generate karta hai — model se alag ek grounding layer jo batati
hai kaunsa text kis source se aaya. Pehchana? **Ye tere P2/P3 ke earned-citations rule ka
server-side twin hai:** tune code mein LLM ki self-reported citations ko ground truth se
OVERWRITE kiya tha ("the model chooses the answer; the service chooses the citations");
yahan Anthropic wahi kaam apne search-results ke against karta hai. Dono ka principle ek:
**citation woh hai jo SYSTEM verify kare, jo model bole woh nahi.** Interview mein ye
parallel bolna = instant senior signal.

## 5. Gemini side — direct equivalent EXISTS (L17 se ulta)

Text editor ka Gemini equivalent nahi tha; web search ka HAI: **google_search grounding** —
`types.Tool(google_search=types.GoogleSearch())`. Wahan bhi search server-side hota hai,
aur response ke saath `grounding_metadata` aata hai: `web_search_queries` (kya search hua)
+ `grounding_chunks` (sources: uri, title) + `grounding_supports` (answer ke kaunse
segments kis chunk se supported — citations ka Gemini naam). Fark: Gemini mein `max_uses`
jaisa cap ya allowed_domains filter nahi — budget/domain-control Anthropic-side richer hai.

## 6. Tere project se rishta

- **Narration ka RAG = "web search over YOUR corpus".** Wahi shape: retrieve → ground →
  cite. Fark sources ka hai (web vs apne enrichments/policies) aur citations kaun earn
  karta hai (Anthropic server-side vs tera `_enrich_and_persist` code-side).
- **max_uses = har agentic budget ka ek aur chehra** — TOOL_MAX_ITERATIONS (P5),
  token bucket (walk 8), task budgets — "model loop chala sakta hai to cap lagao" ek hi
  rule ke 4 avatar.
- **Jab web search use karna ho apne stack mein:** chat ke "mujhe training ke baad ki
  info chahiye" class ke sawaalon ke liye ye tool P5 registry ka ek entry ban sakta hai —
  par cost note ke saath (per-search billing) aur §3-7 ke saath (abhi koi use-case demand
  nahi karta — concept note hai, build nahi).

## 7. Self-drill

1. Teen-tier taxonomy recite kar — har tier mein schema/execution kiski, aur har tier ka
   ek example.
2. `max_uses` kyu zaroori hai jab search "ek hi" lagta hai? Iska tere repo ke kaunse 3
   budgets se rishta hai?
3. `web_search_tool_result.content` ko seedha index karna kyu kabhi-kabhi crash karega?
   Error kis shakal mein aata hai (HTTP code? exception?)?
4. Anthropic ki citations aur tere earned-citations rule mein common principle kya hai,
   aur dono mein "citation kaun earn karta hai"?
5. `allowed_domains: ["nih.gov"]` kis problem ko solve karta hai jo prompt mein "sirf
   reliable sources use karo" likhne se solve NAHI hoti?
