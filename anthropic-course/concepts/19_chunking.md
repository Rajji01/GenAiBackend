# Lesson 19 — Text chunking (RAG ka step 1, aur sabse underrated)

> **Course module:** chunking strategies (`001_chunking.ipynb` + `report.md` — dono is
> folder me). **Runnable twins:** [`19_chunking.py`](19_chunking.py) (ZERO quota — teeno
> chunkers + saare traps asserted, report.md pe hi) ·
> [`19_chunking_retrieval.py`](19_chunking_retrieval.py) (Gemini embeddings pe live
> "galat chunk = galat answer" — quota, tera run).
> **SDK note:** ye lesson ka code PURE PYTHON hai — chunking provider-agnostic hai,
> isliye yahan `_claude.py` twin nahi; provider jahan enter karta hai (embeddings) uska
> honest fark §5 me.

---

## 1. Chunking RAG ki quality kyu DECIDE karta hai

RAG pipeline: document → **chunks** → embeddings → retrieval → prompt → answer.
Pehla step galat to baaki sab garbage-in-garbage-out: retrieval hamesha CHUNKS lauta-ta
hai, documents nahi. Agar ek chunk me medical research aur software engineering ka text
MILA HUA hai, to "how many bugs did engineers fix?" query us mixed chunk ko kheench
sakti hai aur model confident galat jawab dega — **model ki galti nahi, chunker ki hai.**

Tere repo ka version yahi hai: *"if the right chunk never enters the prompt, nothing
downstream can recover it"* (GENAI.md) — earned citations sirf ye pakka karte hain ki
jo aaya usi ko cite karo; **kya aana chahiye tha, wo chunking tay karti hai.**

## 2. Chaar strategies — ek table me

| Strategy | Kaise | Jeet | Haar | Kab |
|---|---|---|---|---|
| **Size-based** (+overlap) | har N chars | har document pe chalta hai (code, PDF-dump, kuch bhi); simple | mid-word/mid-sentence cuts; **section straddle** (do topics ek chunk me) | production default / fallback — report.md pe 141 chunks me 17 straddlers nikle |
| **Sentence-based** | regex se sentences, M per chunk | poore sentences; middle ground | sentence boundaries ≠ topic boundaries; abbreviation traps ("Dr. Smith") | generic prose |
| **Structure-based** | headers/sections pe split | **cleanest topics** — zero straddle (asserted) | sirf guaranteed structure pe; section size UNBOUNDED (report.md ki longest = 2185 chars — embedding/token limit ka risk) | jab format TUM control karte ho (internal docs) |
| **Semantic** | consecutive sentences ki relatedness se groups | best relevance | har sentence pe NLP = mehenga + complex | jab eval PROVE kare ki sastey waley haar rahe hain |

**Overlap ka math** (asserted in the runnable): `next_start = end − overlap`, isliye har
agla chunk pichhle ke aakhri `overlap` chars se shuru hota hai — boundary pe kata rule
DONO chunks se retrievable. Yehi contract tere `chunker.py` me bhi hai (500/50).

## 3. Course-code ke teen traps (runnable me asserted)

1. **Validation missing = infinite loop.** `overlap >= chunk_size` par advance zero/negative
   — course ka `chunk_by_char` HANG karta. Tera P2 `chunker.py` wahi case **loudly
   ValueError** karta hai ("fail at the boundary, not with a hang") — prod lesson jo course
   skip karta hai.
2. **Dead guard.** Sentence chunker ka `if start_idx < 0: start_idx = 0` sane params pe
   kabhi nahi chalta; aur jis case me step ≤ 0 ho, ye guard bachata bhi nahi — 0 pe pin
   ho ke wahi infinite loop. Guard jo galat problem pe laga ho = jhootha safety net.
3. **`re.split` delimiter KHA jaata hai.** Section split ke baad `## ` marker gayab
   (header TEXT bachta hai) — agar downstream ko "ye heading hai" pata hona chahiye to
   capture-group ya `str.split` + re-attach chahiye. Plus section size unbounded — real
   systems structure-split ke UPAR size-cap lagate hain (recursive splitting).

## 4. "Best strategy" nahi hota — DOCUMENT GUARANTEES hote hain

Course ki asli line yahi hai: choice tumhare documents ki guarantees se aati hai.
Internal markdown reports → structure. Generic prose → sentence. Kuch bhi ho sakta hai
(code, scans, logs) → size+overlap, kyunki wo kabhi TOOT-ta nahi. Isliye production ka
go-to size-based hai — "perfect nahi, par pipeline kabhi nahi todega."

Tere P2 design ne yahi call KI THI aur LIKHA THA: fixed-size+overlap, *"deliberately
boring… if the eval golden dataset later shows the boring chunker losing accuracy, we'd
upgrade with numbers in hand"* — **upgrade trigger = eval, blog nahi** (wahi walk-110
adaptation-ladder discipline, chunking pe).

## 5. Provider angle — is lesson ka asli Claude-vs-Gemini fark

- **Chunking me SDK hai hi nahi** — pure Python. Provider enter hota hai agle step pe:
  embeddings.
- **Anthropic ke paas embeddings endpoint NAHI hai** — unke docs third-party (Voyage AI)
  recommend karte hain. **Gemini ke paas hai** (`gemini-embedding-001` — wahi jo tera
  project 256-dim MRL pe use karta hai). Isliye retrieval-demo Gemini pe hai; Claude
  stack me wahi demo = Voyage/OpenAI embeddings + Claude generation (do vendors).
- **Anthropic ka chunking power-up = contextual retrieval** (unki engineering-blog
  technique): har chunk ko embed karne se PEHLE ek LLM se us chunk ka document-context
  ("ye chunk Q3 financial section se hai…") prepend karwao — straddle/lost-context
  problem ko paisa kharch ke attack karta hai (har chunk pe ek LLM call, prompt-caching
  se sasta). Named, not built (§3-7) — tera eval pehle bole ki boring chunker haar
  raha hai.

## 6. Tere project se rishta

- **P2 `chunker.py` = strategy 1, production-grade:** pure function (no I/O — ingest
  apne DB transaction ke andar safely call karta hai), loud validation, frozen dataclass
  + stable `chunk_index` (citations ka anchor). LLD Card 16 ka beat: *"chunker =
  versioned pure function — 'which chunking produced this?' is the first retrieval
  post-mortem question."*
- **Overlap × idempotent ingest:** chunk params badle to wahi doc NAYE chunks deta hai —
  isliye ingest checksum-idempotent hai aur chunks doc ke saath re-derived hote hain,
  patch nahi kiye jaate (S9 ka re-run-the-dump-safely enabler).
- **Straddle ka tera counter sirf chunking nahi hai:** P7 hybrid (BM25+RRF) exact-token
  queries ko dense ke blind spot se bacha leta hai, aur earned citations galat chunk ko
  "authoritative" dikhne se rokte hain. Defense-in-depth — par pehla pehra chunker hi hai.

## 7. Self-drill

1. Overlap formula likho aur batao `overlap >= chunk_size` par exactly kya hota hai —
   aur tera `chunker.py` is case me kya karta hai jo course code nahi karta?
2. report.md pe size-based 141 chunks me 17 straddlers the. Straddler chunk retrieval
   me kaunsi class ka bug banata hai, aur wo bug model-side fix (better prompt) se kyu
   NAHI sudhrega?
3. `re.split(r"\n## ", text)` ke do silent side-effects kya hain (marker + size)?
4. "Production me size-based go-to kyu hai jabki section-based cleanest chunks deta
   hai?" — document-guarantees wali line me jawab do.
5. Anthropic stack me embeddings kahan se aate hain, aur contextual retrieval kis
   problem ko kaise attack karta hai? Tum use kab adopt karoge (trigger kya hai)?
