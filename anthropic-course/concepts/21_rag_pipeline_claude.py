"""
Lesson 21 — The complete RAG pipeline — LIVE end-to-end.
Explainer: 21_rag_pipeline.md. Zero-quota toy: 21_rag_pipeline.py.

Course ka poora loop real pe: report.md ko section-chunk (L19) → Gemini
embeddings (L20) → cosine top-1 (L21 toy) → XML prompt → CLAUDE se answer.
Do vendors EK script me — course-native stack ka exact shape (unka
Voyage + Claude; apna Gemini + Claude, embeddings-side swap, L20 §5).

Faithfulness watch: query "how many bugs did engineers fix?" ka COUNT
report me hai hi nahi (Section 2 "40% reduction" bolta hai, number nahi
deta) — dekho Claude "report doesn't give a count" bolta hai ya number
bana deta hai. Yehi walk-10 faithfulness ka live mini-case hai.

Costs BOTH quotas (15 embeds + 1 Claude call) — run when YOU choose (§3-6):
    python anthropic-course/concepts/21_rag_pipeline_claude.py
Keys: GEMINI_API_KEY + ANTHROPIC_API_KEY, narration-enrichment/.env (gitignored).
"""

import math
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve()
load_dotenv(HERE.parents[2] / "narration-enrichment" / ".env")

missing = [k for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY") if not os.getenv(k)]
if missing:
    sys.exit(f"{' + '.join(missing)} not set — dono chahiye (embed Gemini se, "
             "answer Claude se). .env me laga ke chalana; quota kharchta hai.")

from anthropic import Anthropic  # noqa: E402
from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

gem = genai.Client()
claude = Anthropic()
EMBED_MODEL, CHAT_MODEL = "gemini-embedding-001", "claude-haiku-4-5"

QUESTION = "How many bugs did engineers fix this year?"


def embed(texts, task_type):
    res = gem.models.embed_content(
        model=EMBED_MODEL, contents=texts,
        config=types.EmbedContentConfig(task_type=task_type,
                                        output_dimensionality=256))
    return [e.values for e in res.embeddings]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def text_of(message):
    return next(b.text for b in message.content if b.type == "text")


if __name__ == "__main__":
    # Steps 1-3: chunk + embed + "store" (preprocessing — real systems me
    # ye ingest-time hota hai, query aane se pehle; tera P2 ingest yahi hai).
    text = (HERE.parents[1] / "report.md").read_text(encoding="utf-8")
    chunks = re.split(r"\n## ", text)
    vector_db = list(zip(chunks, embed(chunks, "RETRIEVAL_DOCUMENT")))
    print(f"indexed {len(vector_db)} section chunks")

    # Steps 4-5: query embed (QUERY tag — L20 asymmetry) + cosine top-1.
    [qvec] = embed([QUESTION], "RETRIEVAL_QUERY")
    best, sim = max(((c, cosine(qvec, v)) for c, v in vector_db),
                    key=lambda cs: cs[1])
    print(f"top chunk (cosine={sim:.3f}): {' '.join(best.split())[:90]}...")

    # Step 6: prompt assembly (course ka XML-tag shape — untrusted report
    # text TAGS ke andar framed, question alag) + Claude generation.
    prompt = ("Answer the user's question using ONLY the report excerpt. "
              "If the excerpt does not contain the answer, say so plainly.\n\n"
              f"<user_question>\n{QUESTION}\n</user_question>\n\n"
              f"<report>\n{best}\n</report>")
    reply = claude.messages.create(model=CHAT_MODEL, max_tokens=300,
                                   messages=[{"role": "user", "content": prompt}])
    print("\n=== Claude ka answer ===")
    print(text_of(reply))
    print("\nFaithfulness check (manual): report COUNT nahi deta — kya answer ne "
          "ye kaha, ya number invent hua?")
