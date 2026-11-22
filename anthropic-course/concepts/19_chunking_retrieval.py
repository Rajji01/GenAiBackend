"""
Lesson 19 — chunking ka LIVE proof: "galat chunking = galat retrieval".
Explainer: 19_chunking.md §5. Zero-quota twin: 19_chunking.py.

Course ki motivating story ko real me chalata hai: report.md ko DO tarah
chunk karo (size-based 500/50 vs section-based), dono corpora ko Gemini
embeddings se embed karo, ek hi query pucho, aur dekho har strategy ka
top chunk kya lauta. Size-based ka top hit aksar do sections ka MILA HUA
text hota hai (straddler); section-based ka hit poora ek topic.

Anthropic side ka honest note (md §5): Anthropic ke paas embeddings
endpoint NAHI hai (docs Voyage AI recommend karte hain) — isliye is
lesson ki "Claude impl" pure-Python chunkers hi hain; retrieval demo
Gemini pe hai, wahi SDK jo narration project use karta hai.

Costs live Gemini quota (~45 embed inputs + 1 query) — run when YOU
choose (§3-6):
    python anthropic-course/concepts/19_chunking_retrieval.py
"""

import math
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve()
load_dotenv(HERE.parents[2] / "narration-enrichment" / ".env")

if not os.getenv("GEMINI_API_KEY"):
    sys.exit("GEMINI_API_KEY not set (narration-enrichment/.env me abhi "
             "commented hai) — key laga ke chalana; demo quota kharchta hai.")

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

client = genai.Client()
EMBED_MODEL = "gemini-embedding-001"
DIM = 256  # project ka hi choice (MRL truncation — GENAI.md embeddings card)

QUERY = "How many bugs did engineers fix this year?"


def chunk_by_char(text, chunk_size=500, chunk_overlap=50):
    chunks, start = [], 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append(text[start:end])
        start = end - chunk_overlap if end < len(text) else len(text)
    return chunks


def embed(texts: list[str], task_type: str) -> list[list[float]]:
    # task_type ASYMMETRY deliberately — docs vs query alag projections
    # (P2 ka live-proven lesson: same-tag = silent recall bug).
    res = client.models.embed_content(
        model=EMBED_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(task_type=task_type,
                                        output_dimensionality=DIM),
    )
    return [e.values for e in res.embeddings]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


if __name__ == "__main__":
    text = (HERE.parents[1] / "report.md").read_text(encoding="utf-8")
    corpora = {
        "size-based (500/50)": chunk_by_char(text),
        "section-based": re.split(r"\n## ", text),
    }
    [qvec] = embed([QUERY], "RETRIEVAL_QUERY")
    print(f"query: {QUERY!r}\n")

    for name, chunks in corpora.items():
        vecs = embed(chunks, "RETRIEVAL_DOCUMENT")
        ranked = sorted(zip(chunks, vecs), key=lambda cv: cosine(qvec, cv[1]),
                        reverse=True)
        print(f"=== {name}: {len(chunks)} chunks ===")
        for c, v in ranked[:2]:
            flag = "  <-- STRADDLER (two topics!)" if "\n## " in c else ""
            head = " ".join(c.split())[:110]
            print(f"  {cosine(qvec, v):.3f}  {head}...{flag}")
        print()

    print("Dekho: kya size-based ka top hit Section 2 (software) ka saaf text hai,\n"
          "ya kisi aur section se mila hua? Section-based hamesha ek topic lauta.")
