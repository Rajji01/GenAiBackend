# Lesson 25 — Prompt caching: Claude vs Gemini (provider-level cost lever, FLEET lens)

> **Trigger:** Rajat 2027-01-02 — "dono tariko se claude or gemini free sab smj ache se net se
> chize dkh" + "tagde real time client plus high env mai kaise hoga ye sab, local ni…
> sare distributed system issues". To ye lesson deliberately **distributed-prod lens** pe
> likha hai — ek replica ka demo nahi, ek FLEET ka design.
> **Runnables:** [`25_prompt_caching.py`](25_prompt_caching.py) (Gemini explicit context
> caching) + [`25_prompt_caching_claude.py`](25_prompt_caching_claude.py) (Claude
> `cache_control` + usage-field proof). Dono LIVE quota maangte hain — Rajat ka leg.
> **Research receipts (2027-01-02):** arXiv eval ne cross-provider 41–80% savings maapi;
> ek measured test me **galat breakpoint placement caching se MEHNGA nikla**; aur Gemini ke
> Flash rates **1 Jan 2027 se double** ho rahe the — cost assumptions pe DATE likhna zaroori hai.

---

## 1. Ek hi invariant jisse sab nikalta hai

**Prompt cache = PREFIX match.** Rendered prompt ke exact BYTES, order: `tools → system →
messages`. Position N pe ek byte badla → N ke baad ka SAB invalid. Bas. Baaki pura lesson
isi ka consequence hai.

Isliye pehla kaam `cache_control` markers lagana NAHI hai — pehla kaam **prompt assembly ko
stability-order me sort karna** hai:

```
[ kabhi nahi badalta ]  → sabse aage   (frozen system rules, deterministic tool list)
[ per-session badalta ] → uske baad    (retrieved context, session facts)
[ per-turn badalta ]    → aakhir me    (conversation tail, user ka sawal)
[ per-REQUEST badalta ] → KHATAM karo  (timestamps, uuid, unsorted json = cache killers)
```

Pehchana? **Ye hamara apna prompt-order rule hai** (GENAI context-assembly card: "rules
first, untrusted data framed middle, question LAST") — humne wo injection-safety ke liye
banaya tha; provider caching ke liye wahi order ACCIDENTALLY perfect hai. Ek design, do
dividends.

## 2. Claude ka tarika — EXPLICIT, tu control karta hai

```python
system=[{"type": "text", "text": BIG_STABLE_RULES,
         "cache_control": {"type": "ephemeral"}}]        # 5-min TTL (default)
# ya: {"type": "ephemeral", "ttl": "1h"}                 # 1-hour TTL
```

- **Max 4 breakpoints** per request; har breakpoint apne se PEECHHE ka sab cache karta hai.
- **Minimum cacheable prefix model-dependent hai (512–4096 tokens)** — chhota prefix
  **SILENTLY cache nahi hota**: koi error nahi, bas `cache_creation_input_tokens: 0`.
  Naye models (Haiku 5.5 / Sonnet 5.6 / Opus 5.6) = 512; kuch purane (Opus 4.6, Haiku 4.5)
  = 4096. Non-monotonic hai — assume mat karo, usage field dekho.
- **Economics:** write = 1.25× (5-min) / 2× (1h); read ≈ 0.1× (naye models pe 0.05× tak).
  Break-even: 5-min TTL pe **2 requests** (1.25 + 0.1 < 2×), 1h pe **3+**.
- **Read entry ka timer FREE me refresh karta hai** — traffic jo 5 min se kam gap pe aata
  hai, 5-min cache ko hamesha zinda rakhta hai. 1h TTL sirf 5–60 min ke START-TO-START
  gaps ke liye kharidna (doubled write tabhi paisa banata hai).
- **Verify = `usage` fields, aur kuch nahi:** `cache_creation_input_tokens` (write, premium
  diya), `cache_read_input_tokens` (hit, discount mila), `input_tokens` (SIRF uncached
  remainder — total = teeno ka SUM, akela field mat padho).

## 3. Gemini ka tarika — do mode, philosophy alag

1. **Implicit caching** — khud-ba-khud, zero code. Common prefix repeat hua to Google
   discount de deta hai (usage me `cached_content_token_count` dikhta hai). **Koi guarantee
   nahi** — "maybe discount". Free lunch, par us pe SLA-level cost planning mat banana.
2. **Explicit context caching** — `client.caches.create(...)` se ek **named server-side
   object** banta hai (system instruction + bada content + TTL), phir har call
   `cached_content=cache.name` se usko REFERENCE karti hai:

```python
cache = client.caches.create(model=MODEL, config=types.CreateCachedContentConfig(
    system_instruction=RULES, contents=[BIG_DOC], ttl="300s"))
resp = client.models.generate_content(model=MODEL, contents=question,
    config=types.GenerateContentConfig(cached_content=cache.name))
```

   Discount guaranteed (~75% cached tokens pe), **PAR storage fee alag chalti hai —
   per-token-per-HOUR** jab tak cache zinda hai. Matlab Gemini ka explicit cache ek
   **RESOURCE hai jise tu LEASE karta hai** (create/list/update-TTL/delete lifecycle),
   jabki Claude ka breakpoint ek **request ka HINT hai** (koi handle nahi, koi delete
   nahi — TTL khud sambhalta hai).

**Design-philosophy ka farq hi interview beat hai:** Claude = stateless request-side
markers (operator ke haath me placement, galti bhi operator ki); Gemini = stateful
server-side object (lifecycle manage karo, storage ka meter chalta hai) + implicit free
layer upar se. Concept ek hai — "stable prefix ka dobara hisaab mat karo" — lever ka
OWNERSHIP alag jagah baitha hai.

> **Rate-card honesty (walk-131 ka "measure before believing"):** hamari research me hi
> Gemini explicit-caching ke discount-vs-storage descriptions SOURCES ke beech conflict
> kar rahe the, aur Flash ke rates 2027-01-01 se double ho rahe the. Number yahan likhke
> freeze karna galat hoga — **formula yaad rakho (write premium + read discount + storage
> meter), exact rate hamesha aaj ke pricing page se.**

## 4. FLEET lens — "high env" me ye kahan tootta hai (Rajat ka ask)

Ye sab ek laptop pe demo karna aasan hai. Ab 40 replicas, 3 services, ek gateway socho:

1. **Cache kiske paas hai? PROVIDER ke paas, workspace-scoped.** Tere replicas ke beech
   shared hai (achha: replica-2 wahi prefix bhejta hai to replica-1 ka likha cache HIT
   hota hai) — par **workspaces/orgs ke PAAR kabhi share nahi hota**. Staging aur prod
   alag workspace me hain? Dono apna-apna cache likhenge. Low hit-rate debug karne se
   PEHLE ye check karo — prompt ko blame karna dusra step hai.
2. **Thundering herd = cache-WRITE stampede.** Entry tabhi readable hoti hai jab pehla
   response STREAM hona shuru ho. Deploy ke baad 50 concurrent requests ek hi naye prefix
   pe = **50 full-price writes, 0 reads**. Ye hamara single-flight problem hai, provider
   edition (ticketing `AvailabilityCache` ka SETNX fill-lock yaad hai?). Fix bhi wahi
   shape ka: **1 request bhejo, PEHLA streamed token aane do, phir baaki N−1 chhodo** —
   ya boot/deploy pe `max_tokens: 0` pre-warm (Claude) jo prefill chala ke cache likh
   deta hai, output billed zero.
3. **Model routing/fallback = cache-namespace switch.** Cache MODEL-scoped hai. Hamara
   `model_router.py` ka `FALLBACK_MODEL` chain provider-down pe dusre model pe jaata
   hai — us moment har request **cold cache** pe hai: outage ke time hi input cost bhi
   1× → full ho jaati hai. Degrade path ka COST bhi degrade hota hai — FDE cost model me
   ye line honi chahiye. (Aur isi liye "cheap model cascade" me ek hidden tax hai: har
   model apna cache namespace = cascade cache reuse ko todta hai.)
4. **Ops/monitoring:** cache hit-rate ek SLI hai. Hamara `telemetry.py` har wire call ki
   row likhta hai — wahan `cache_read_tokens` column hota to `/ops/llm` pe hit-rate
   dashboard free milta (narration backlog me note). Sabse mehenga failure **silent
   regression** hai: koi naya dynamic field system prompt me ghusa, requests sab 200,
   bill chupchaap 3× — koi error NAHI aata. Standing check chahiye: "do identical
   requests, dusri me `cache_read_input_tokens > 0`" — ye ek integration test hai,
   ek baar aankh se dekhna nahi.
5. **Invalidation hierarchy (Claude):** sab kuch sab kuch nahi todta — tool-definition ya
   model change = FULL rebuild; system-content change = system+messages; message content =
   sirf messages. Isliye **mid-conversation operator instruction top-level `system` EDIT
   karke nahi, `messages[]` me `{"role":"system"}` append karke** bheji jaati hai — cached
   history prefix intact rehta hai. (Ye wahi "append-only trail" discipline hai jo
   deep-research me hai — yahan wo CACHE-preserving bhi nikli.)

## 5. Layering — app-level semantic cache vs provider prompt cache (confuse mat karna)

| | Hamara `semantic_cache.py` (walk 3/25/29/125) | Provider prompt cache (ye lesson) |
|---|---|---|
| Kya bachata hai | **POORI call** (0 tokens, 0 latency-to-provider) | Sirf INPUT-prefix ka recompute — call phir bhi hoti hai, output full price |
| Key | Meaning (cosine ≥ 0.985) | Exact BYTES ka prefix |
| Kahan baitha hai | Hamari process/DB me | Provider ke datacenter me |
| Invalidation | TTL + policy-ingest bust + prompt-version bust (humne CODE likha) | TTL + byte-drift (provider sambhalta hai) |

**Compose hote hain, compete nahi:** pehle semantic cache (call hi mat karo), miss hua to
prompt cache (call sasti karo). Aur dono ka invalidation story EK hi jagah se nikalta hai —
`prompt_registry.py` ka version bump (sha256 of template) hamare semantic cache ko bust
karta hai (walk 125) **aur** provider cache ko bhi automatically bust karega (bytes badle =
prefix naya). Versioned-artifact discipline dono layers pe ek saath fire karti hai.

## 6. Interview me bol

- *"Prompt caching is a prefix match — the design work is sorting the prompt by stability,
  not sprinkling markers."*
- *"Claude gives me a stateless request-side hint; Gemini gives me a stateful server-side
  lease with a storage meter — same concept, different ownership."*
- *"At fleet scale the three gotchas are the write-stampede on deploy (single-flight /
  pre-warm), model-scoped namespaces (your fallback path runs cold — outage pe cost bhi
  badhti hai), and silent regressions — the usage fields are the only ground truth, so pin
  them in a standing test."*
- Trap-Q: *"caching laga do, 90% save hoga?"* → Sirf input-prefix pe, sirf hit hone pe,
  sirf minimum-token floor ke upar, aur write premium ke baad — **break-even 2 requests
  (5-min) / 3+ (1h)**; aur galat placement pe ye NEGATIVE saving hai (pure write premium,
  zero reads — measured, sirf theory nahi).

## 7. Prod-architect pass (§ directive 2027-01-01)

- **Latency:** cache hit TTFT bhi girata hai (prefill skip) — cost lever hi latency lever hai.
- **Outage coupling:** koi nayi failure mode nahi — cache provider ke andar hai; miss =
  full price, kabhi error nahi. Degrade posture: free.
- **Client-requirement fit:** narration platform Gemini free-tier pe hai jahan billing hi
  nahi — isliye ye WIRED nahi, LESSON hai. Trigger likha hua: paid tier pe jaate hi enrich
  ka static rules-block (P2 policy preamble) pehla candidate hai, aur `telemetry.py` me
  cached-token column us din ka pehla PR hai.
- **3am story:** "bill spike, errors zero" → usage-fields diff adjacent requests ka; pehla
  divergent byte hi culprit hai (prompt-assembly ka naya timestamp/unsorted-dict).
