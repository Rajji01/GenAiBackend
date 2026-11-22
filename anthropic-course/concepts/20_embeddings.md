# Lesson 20 — Text embeddings (chunks ke baad: "kaunsa chunk relevant hai?")

> **Course module:** text embeddings + VoyageAI setup. **Runnable twins:**
> [`20_embeddings_voyage.py`](20_embeddings_voyage.py) (course-native — VoyageAI; free
> signup + `VOYAGE_API_KEY` in `narration-enrichment/.env`, gitignored) ·
> [`20_embeddings.py`](20_embeddings.py) (Gemini — wahi `gemini-embedding-001` jo tera
> project P1-W3 se chala raha hai). Dono quota-gated — tera run (§3-6); is machine pe
> abhi dono keys absent, gates clean message ke saath exit karte hain.

---

## 1. Pipeline me jagah

L19 ne document ko chunks banaya. Ab RAG ka agla sawaal: **user ke question ke liye
kaunse chunks relevant hain?** Ye search problem hai — aur keyword match se nahi,
MEANING se khojna hai (semantic search). Uska tool = embedding.

**Embedding = text ke MEANING ka numerical representation** — ek lambi list of floats.
Pass hui cheez: "kis baare me hai". Kho gayi cheez: exact wording. Isi trade se semantic
search milti hai — aur isi trade se uska blind spot bhi (§6).

## 2. "Har number kisi quality ka score hai" — par kaunsi, KOI NAHI JAANTA

Course ki sabse important caveat: dimension #217 = "happiness" type ki kahaniyan sirf
intuition-builders hain. Dimensions model ne training me SEEKHE hain, labeled nahi hain —
individually uninterpretable. Interview me ye precision hi senior signal hai: *"embeddings
are learned features, not designed features — tum unhe sirf COMPARE kar sakte ho, READ
nahi."* (Isi liye saari downstream machinery — cosine, thresholds, recall evals — geometry
pe hai, meaning-of-dims pe nahi.)

## 3. "-1 se +1" — law nahi, NORMALIZATION ka artifact (+ the MRL gotcha)

Course kehta hai har number -1..+1 hota hai. Sach ye hai: **unit-norm vector** ke
components hi -1..+1 me bound hote hain, aur voyage-3-large / Gemini ka full 3072-dim
output normalize karke aata hai — isliye dikhta hai. Ye model ka property hai, embeddings
ka universal law nahi.

Aur yahi wo gotcha kholta hai jo course cover nahi karta (runnable me asserted):
**`output_dimensionality=256` (MRL truncation) ke baad vector unit-norm NAHI rehta.**
Matlab: dot-product ko "cosine ka sasta shortcut" maan ke use kiya to truncated vectors
pe chupchap galat ranking milegi. Do fixes: renormalize after truncation, ya explicit-norm
cosine — **tera `rag.py` doosra karta hai, isliye immune hai.** (MRL = model front-loads
information into early dims — truncation designed-for hai, hack nahi; GENAI.md walk-46
card.)

## 4. `input_type` / `task_type` — ek hi concept, do SDK naam

| | Voyage | Gemini |
|---|---|---|
| query side | `input_type="query"` | `task_type="RETRIEVAL_QUERY"` |
| document side | `input_type="document"` | `task_type="RETRIEVAL_DOCUMENT"` |

Kyu: queries aur documents DO ALAG text populations hain (chhoti/interrogative vs
lambi/declarative). Dual-encoder training do projections seekhta hai ek shared space me —
sahi tag = free recall. **Dono runnables assert karte hain: wahi text, do tags → do alag
vectors (cosine < 1).** Course ka helper `input_type="query"` DEFAULT rakhta hai — documents
ko bhi default se embed karna = wahi silent recall bug jo tere project ne live pakda tha
(UBER case, P1-W3). Default se nahi, SIDE se tag karo.

## 5. Provider angle — "Claude stack = two vendors" ki ops reality

- **Anthropic embeddings nahi deta** → Voyage = alag account, alag key, alag bill, **alag
  rate limits, alag OUTAGE.** Tere repo ne ye reality pehle hi design me li hai: embed
  failures generative breaker ko trip NAHI karte (alag upstream = alag fate), aur
  embedding-down par BM25 rows ko resurrect karta hai (P7). Claude-stack me wahi
  discipline Voyage ke liye chahiye hogi.
- **Gemini native deta hai** — ek vendor, ek key; tera project isi pe hai (256-dim MRL,
  12× cheaper per row, recall indistinguishable at corpus size — walk-46 card).
- `VOYAGE_API_KEY` bhi `narration-enrichment/.env` me hi jaayegi — gitignored, kabhi
  commit nahi (house rule, §3-13).

## 6. Tere project se rishta

- **`rag.py` IS this lesson, production-grade:** `embed_text(task_type=...)` (asymmetry),
  explicit-norm cosine (direction, not loudness — aur §3 ke MRL gotcha se immune),
  SQLite over vector DB (§3-7: "smallest infrastructure").
- **Ek embed, kai kaam:** enrich path ek hi query-embedding se semantic-cache lookup +
  retrieval dono karta hai (walk 3) — embeddings mehenge nahi hain, par free bhi nahi;
  reuse design ka hissa hai.
- **Semantic search ka blind spot = exact tokens** (`ERR_MEM_ALLOC_FAIL_0x8007000E` jaise
  identifiers meaning-space me dhundhle ho jaate hain) — isi liye P7 hybrid BM25+RRF
  exist karta hai. Next course module (comparing embeddings) jahan khatam hoga, tera
  repo wahan se do rungs aage already hai.

## 7. Self-drill

1. "Embedding ka dimension #1024 kya represent karta hai?" — sahi jawab kya hai, aur wo
   jawab kyu matter karta hai (downstream kya allowed hai, kya nahi)?
2. `output_dimensionality=256` ke baad dot-product ranking chupchap galat kyu ho sakti
   hai, aur tera `rag.py` kis wajah se immune hai? Do fixes bolo.
3. Voyage `input_type` aur Gemini `task_type` — common concept kya hai, aur dono sides
   ko SAME tag dena kaunsa bug deta hai (tere repo ka live case naam lo)?
4. Claude-stack me embeddings ke liye second vendor aane se kaunsi TEEN ops cheezein
   double ho jaati hain, aur tera repo embed-vs-generative fate-split kahan karta hai?
5. Semantic search kis class ke queries pe haarti hai, aur tera P7 uska kya counter hai?
