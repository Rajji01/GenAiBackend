"""
Lesson 22 — RAG implementation LIVE: batch embed -> VectorIndex -> top-k.
Explainer: 22_vector_index.md. Zero-quota twin: 22_vector_index.py.

Course ke paanch steps exact, report.md pe: section-chunk (L19) -> ONE
batch embed call (15 chunks ek request me — N round-trips nahi; rate
limits ka dost) -> VectorIndex me content ke saath store -> query embed
(QUERY tag) -> search(k=2) with DISTANCES.

Do cheezein dekhna output me:
  1. Tere distance numbers course ke 0.71/0.72 se ALAG honge (Gemini vs
     Voyage scale) — ranking wahi rehni chahiye. Absolute score
     uncalibrated hai; threshold per-model calibrate hota hai.
  2. Kya #2 hit Methodology/ToC jaisa GENERIC section hai? Sab-kuchh-
     chhoone wale sections har query se match karte hain — retrieval
     magnets. Course ka "doesn't perform as expected" teaser yahi hai.

Costs Gemini quota (16 embed inputs) — run when YOU choose (§3-6):
    python anthropic-course/concepts/22_vector_index_live.py
"""

import importlib.util
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve()
load_dotenv(HERE.parents[2] / "narration-enrichment" / ".env")

if not os.getenv("GEMINI_API_KEY"):
    sys.exit("GEMINI_API_KEY not set (narration-enrichment/.env me abhi commented "
             "hai) — key laga ke chalana; demo quota kharchta hai.")

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

# "22_..." digit se shuru hota hai — normal import nahi ho sakta; importlib se.
_spec = importlib.util.spec_from_file_location("vindex", HERE.parent / "22_vector_index.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
VectorIndex = _mod.VectorIndex

client = genai.Client()
MODEL = "gemini-embedding-001"
QUESTION = "What did the software engineering dept do last year?"


def embed(texts, task_type):
    # BATCH: ek hi request me poori list (course ka updated helper bhi
    # str|list dono leta hai) — 15 round-trips -> 1.
    res = client.models.embed_content(
        model=MODEL, contents=texts,
        config=types.EmbedContentConfig(task_type=task_type,
                                        output_dimensionality=256))
    return [e.values for e in res.embeddings]


if __name__ == "__main__":
    text = (HERE.parents[1] / "report.md").read_text(encoding="utf-8")
    chunks = re.split(r"\n## ", text)                       # step 1
    embeddings = embed(chunks, "RETRIEVAL_DOCUMENT")        # step 2 (one call)

    store = VectorIndex()                                   # step 3
    for emb, chunk in zip(embeddings, chunks):
        store.add_vector(emb, {"content": chunk})
    print(f"indexed {len(chunks)} chunks in one batch call")

    [user_embedding] = embed([QUESTION], "RETRIEVAL_QUERY")  # step 4

    print(f"\nquery: {QUESTION!r}\ntop-2 (cosine DISTANCE — chhota = closer):")
    for doc, distance in store.search(user_embedding, 2):   # step 5
        head = " ".join(doc["content"].split())[:100]
        print(f"  {distance:.3f}  {head}...")

    print("\nCompare with the course: Voyage pe 0.71/0.72 the — tere numbers alag,"
          "\nranking same honi chahiye. Aur agar #2 Methodology/ToC hai: wahi"
          "\ngeneric-section magnet jo agle modules fix karna sikhayenge.")
