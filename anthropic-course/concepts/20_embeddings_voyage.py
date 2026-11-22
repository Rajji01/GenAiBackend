"""
Lesson 20 — Text embeddings — COURSE-NATIVE side: VoyageAI.
Explainer: 20_embeddings.md. Gemini port: 20_embeddings.py.

Anthropic ke paas embeddings endpoint NAHI hai (L19 §5 me flag kiya tha;
ab course khud confirm karta hai) — unka recommended provider VoyageAI.
Ye "Claude stack = TWO vendors" ki ops reality hai: alag account, alag
key, alag rate limits, alag outage (md §5).

Setup (course ke steps):
    pip install voyageai            # requirements.txt me add hai
    VOYAGE_API_KEY narration-enrichment/.env me   (gitignored — kabhi commit nahi)

Costs Voyage quota (free tier se shuru) — run when YOU choose (§3-6):
    python anthropic-course/concepts/20_embeddings_voyage.py
"""

import math
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

if not os.getenv("VOYAGE_API_KEY"):
    sys.exit("VOYAGE_API_KEY not set — voyageai.com pe free signup karke key "
             "narration-enrichment/.env me daal (gitignored). Tab tak Gemini "
             "port chala: 20_embeddings.py")

try:
    import voyageai
except ImportError:
    sys.exit("pip install voyageai  (requirements.txt me hai — install karke dobara)")

client = voyageai.Client()


# Course ka exact helper — input_type DEFAULT "query" rakha hai course ne;
# md §4 batata hai ye default documents pe use karna hi SILENT recall bug hai.
def generate_embedding(text, model="voyage-3-large", input_type="query"):
    result = client.embed([text], model=model, input_type=input_type)
    return result.embeddings[0]


def norm(v):
    return math.sqrt(sum(x * x for x in v))


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / (norm(a) * norm(b))


if __name__ == "__main__":
    text = "Software engineers fixed recurring memory allocation failures this year."

    # 1) Shape: lambi list of floats; "har number -1..+1" course kehta hai —
    #    wo UNIT NORM ka artifact hai (voyage normalize karke deta hai),
    #    embeddings ka koi universal law nahi (md §3).
    e = generate_embedding(text)
    print(f"dims={len(e)}  min={min(e):+.4f}  max={max(e):+.4f}  norm={norm(e):.6f}")
    assert abs(norm(e) - 1.0) < 1e-3, "voyage-3-large outputs unit-norm vectors"

    # 2) input_type ASYMMETRY — wahi text, do tags, do ALAG vectors.
    #    Voyage ka input_type="query"/"document" == Gemini ka
    #    RETRIEVAL_QUERY/RETRIEVAL_DOCUMENT (tera P1-W3 UBER-case lesson).
    q = generate_embedding(text, input_type="query")
    d = generate_embedding(text, input_type="document")
    sim = cosine(q, d)
    print(f"same text, query-vs-document tag: cosine={sim:.4f} (<1 => two projections)")
    assert sim < 0.9999, "different input_type must give a different vector"

    # 3) Semantic search ka point ek pair me: query sharing ZERO keywords
    #    with the right chunk, phir bhi wahi jeetna chahiye.
    query = generate_embedding("How many bugs did engineers fix this year?",
                               input_type="query")
    software = generate_embedding(
        "The deployment of a patch addressed the memory allocation error, "
        "resulting in a 40% reduction in critical failures.", input_type="document")
    medical = generate_embedding(
        "Analysis of patient cohort data revealed a link between symptom "
        "severity and genetic marker expression levels.", input_type="document")
    s1, s2 = cosine(query, software), cosine(query, medical)
    print(f"'bugs fixed?' vs software-chunk={s1:.4f}  vs medical-chunk={s2:.4f}")
    print("semantic search: meaning matched, keywords nahi —"
          f" {'SOFTWARE wins ✔' if s1 > s2 else 'unexpected! (report this)'}")
