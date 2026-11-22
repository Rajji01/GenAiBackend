"""
Lesson 20 — Text embeddings — GEMINI port: gemini-embedding-001.
Explainer: 20_embeddings.md. Course-native (Voyage): 20_embeddings_voyage.py.

Gemini ke paas embeddings NATIVE hain — wahi model jo tera narration
project P1-W3 se chala raha hai (`rag.py`). Side-by-side mapping:

    Voyage                          Gemini
    client.embed([text], ...)       client.models.embed_content(contents=[...])
    model="voyage-3-large"          model="gemini-embedding-001"
    input_type="query"/"document"   task_type="RETRIEVAL_QUERY"/"RETRIEVAL_DOCUMENT"
    (1024-dim, unit-norm)           3072-dim unit-norm; output_dimensionality=256
                                    => MRL truncation, NOT unit-norm (renormalize!)

Costs live Gemini quota (6 embed calls) — run when YOU choose (§3-6):
    python anthropic-course/concepts/20_embeddings.py
"""

import math
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

if not os.getenv("GEMINI_API_KEY"):
    sys.exit("GEMINI_API_KEY not set (narration-enrichment/.env me abhi commented "
             "hai) — key laga ke chalana; demo quota kharchta hai.")

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

client = genai.Client()
MODEL = "gemini-embedding-001"


def generate_embedding(text, task_type="RETRIEVAL_QUERY", dims=None):
    cfg = types.EmbedContentConfig(task_type=task_type)
    if dims:
        cfg.output_dimensionality = dims
    res = client.models.embed_content(model=MODEL, contents=[text], config=cfg)
    return res.embeddings[0].values


def norm(v):
    return math.sqrt(sum(x * x for x in v))


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / (norm(a) * norm(b))


if __name__ == "__main__":
    text = "Software engineers fixed recurring memory allocation failures this year."

    # 1) Full 3072-dim: unit-norm — "-1..+1 per number" yahan bhi
    #    normalization ka artifact hai, law nahi (md §3).
    full = generate_embedding(text)
    print(f"full:      dims={len(full)}  norm={norm(full):.6f}")
    assert abs(norm(full) - 1.0) < 1e-3

    # 2) THE GOTCHA jo course cover nahi karta: truncated (MRL) vector
    #    unit-norm NAHI hota. Dot-product shortcut yahan chupchap galat
    #    ho jaata; explicit-norm cosine (tera rag.py) immune hai.
    small = generate_embedding(text, dims=256)
    print(f"truncated: dims={len(small)}  norm={norm(small):.6f}  <- NOT 1.0!")
    assert abs(norm(small) - 1.0) > 1e-3, "256-dim MRL slice is not unit-norm"
    renorm = [x / norm(small) for x in small]
    print(f"renormalized: norm={norm(renorm):.6f} (ab dot == cosine)")

    # 3) task_type ASYMMETRY — wahi text, do tags, do alag vectors
    #    (P1-W3 ka live-proven UBER lesson: same-tag = silent recall bug).
    q = generate_embedding(text, "RETRIEVAL_QUERY", dims=256)
    d = generate_embedding(text, "RETRIEVAL_DOCUMENT", dims=256)
    print(f"same text, query-vs-document tag: cosine={cosine(q, d):.4f} (<1)")
    assert cosine(q, d) < 0.9999

    # 4) Semantic-vs-keyword ek pair me: query ka right chunk se KOI
    #    common keyword nahi, phir bhi jeetna chahiye.
    query = generate_embedding("How many bugs did engineers fix this year?",
                               "RETRIEVAL_QUERY", dims=256)
    software = generate_embedding(
        "The deployment of a patch addressed the memory allocation error, "
        "resulting in a 40% reduction in critical failures.",
        "RETRIEVAL_DOCUMENT", dims=256)
    medical = generate_embedding(
        "Analysis of patient cohort data revealed a link between symptom "
        "severity and genetic marker expression levels.",
        "RETRIEVAL_DOCUMENT", dims=256)
    s1, s2 = cosine(query, software), cosine(query, medical)
    print(f"'bugs fixed?' vs software={s1:.4f}  vs medical={s2:.4f}")
    print("semantic search: meaning matched, keywords nahi —"
          f" {'SOFTWARE wins ✔' if s1 > s2 else 'unexpected! (report this)'}")
