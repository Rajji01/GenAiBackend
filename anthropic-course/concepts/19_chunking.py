"""
Lesson 19 — Text chunking (RAG pipeline ka step 1) — ZERO-QUOTA runnable.
Explainer: 19_chunking.md. Live-retrieval twin: 19_chunking_retrieval.py.

Chunking PURE PYTHON hai — koi SDK nahi, isliye is lesson me Claude/Gemini
twin files ki jagah: ye file (course ke teeno chunkers + traps, asserted)
+ 19_chunking_retrieval.py (Gemini embeddings pe "galat chunk = galat
answer" LIVE; Anthropic ke paas embeddings endpoint hai hi nahi — md §5).

Run (no key, no network):
    python anthropic-course/concepts/19_chunking.py
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPORT = HERE.parents[1] / "report.md"

# The project's own shipped chunker (P2) — pure module, import is safe.
sys.path.insert(0, str(HERE.parents[2] / "narration-enrichment" / "src"))
from narration_enrichment.chunker import chunk as project_chunk  # noqa: E402


# --- course code, faithful ------------------------------------------------

def chunk_by_char(text, chunk_size=150, chunk_overlap=20):
    chunks = []
    start_idx = 0
    while start_idx < len(text):
        end_idx = min(start_idx + chunk_size, len(text))
        chunks.append(text[start_idx:end_idx])
        start_idx = end_idx - chunk_overlap if end_idx < len(text) else len(text)
    return chunks


def chunk_by_sentence(text, max_sentences_per_chunk=5, overlap_sentences=1):
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks = []
    start_idx = 0
    while start_idx < len(sentences):
        end_idx = min(start_idx + max_sentences_per_chunk, len(sentences))
        chunks.append(" ".join(sentences[start_idx:end_idx]))
        start_idx += max_sentences_per_chunk - overlap_sentences
        if start_idx < 0:  # dead guard — see trap 2 below
            start_idx = 0
    return chunks


def chunk_by_section(document_text):
    return re.split(r"\n## ", document_text)


# --- the demos ------------------------------------------------------------

if __name__ == "__main__":
    text = REPORT.read_text(encoding="utf-8")
    print(f"report.md: {len(text)} chars\n")

    # 1) SIZE-BASED: overlap ka contract — har agla chunk pichhle ke
    #    aakhri `overlap` chars se SHURU hota hai (continuity, boundary
    #    pe kata hua sentence dono chunks se retrievable).
    cc = chunk_by_char(text, 150, 20)
    for i in range(len(cc) - 1):
        assert cc[i + 1].startswith(cc[i][-20:]), f"overlap broken at {i}"
    print(f"[size]     {len(cc)} chunks of ~150 chars — overlap contract holds")

    #    Mid-word cut: koi chunk word ke beech me khatam hota hai.
    midword = next(c for c in cc[:-1] if c[-1].isalnum() and not c[-1].isdigit())
    print(f"[size]     mid-word cut example: ...{midword[-30:]!r}")

    #    THE STRADDLE: size-based chunks section boundaries ko ignore
    #    karte hain — kisi chunk ke andar agla "## " header baitha hai,
    #    yaani ek chunk me DO topics ka text mila hua hai. Yehi course ka
    #    "medical 'bug' vs software bug" wala contamination mechanism hai.
    straddlers = [c for c in cc if "\n## " in c]
    assert straddlers, "expected at least one section-straddling chunk"
    print(f"[size]     {len(straddlers)} chunks straddle a section boundary (two topics in one chunk)")

    # 2) SENTENCE-BASED: overlap = pichhle chunk ka aakhri sentence agle
    #    ka pehla sentence.
    sc = chunk_by_sentence(text, 5, 1)
    s_prev_last = re.split(r"(?<=[.!?])\s+", sc[0])[-1]
    assert sc[1].startswith(s_prev_last[:40]), "sentence overlap broken"
    print(f"[sentence] {len(sc)} chunks of <=5 sentences — 1-sentence overlap holds")

    # 3) STRUCTURE-BASED: har chunk = ek poora section (clean topics),
    #    PAR "\n## " delimiter re.split KHA jaata hai — header ka marker
    #    gaya (text bacha). Aur section ki size UNBOUNDED hai.
    sec = chunk_by_section(text)
    assert len(sec) == 15, f"expected 15 parts (title + 14 sections), got {len(sec)}"
    assert sec[1].startswith("Executive Summary"), "header text should survive, marker eaten"
    assert not any("\n## " in s for s in sec), "no section chunk mixes two topics"
    longest = max(len(s) for s in sec)
    print(f"[section]  {len(sec)} clean sections — zero straddle; but longest = {longest} chars (unbounded!)")

    # 4) TRAP 1 — course ke chunk_by_char me validation NAHI hai:
    #    overlap >= chunk_size => next_start <= start => INFINITE LOOP.
    #    (Hum chalate nahi — arithmetic se dikhate hain.)
    start, size, overlap = 0, 150, 150
    next_start = (start + size) - overlap
    assert next_start <= start, "advance would be zero/negative => infinite loop"
    print("[trap 1]   overlap >= chunk_size => zero advance (course code would hang)")

    #    Project ka chunker (narration-enrichment chunker.py) yahi case
    #    LOUDLY reject karta hai — prod me hang se better hai 1 ValueError.
    try:
        project_chunk("x" * 1000, chunk_size=150, overlap=150)
        raise AssertionError("project chunker should have raised")
    except ValueError as e:
        print(f"[trap 1]   project chunker raises instead: {e}")

    #    Aur same defaults pe project chunker ka overlap contract bhi:
    pc = project_chunk(text)  # 500/50 — P2 production defaults
    for i in range(len(pc) - 1):
        assert pc[i + 1].content.startswith(pc[i].content[-50:])
    print(f"[project]  chunker.py: {len(pc)} chunks @500/50 — same contract, validated")

    # 5) TRAP 2 — chunk_by_sentence ka `if start_idx < 0: start_idx = 0`
    #    guard DEAD code hai jab tak params sane hain; aur agar
    #    overlap >= max_sentences (step <= 0) ho to ye guard bachata
    #    NAHI — start_idx 0 pe pinned ho ke wahi infinite loop deta.
    step = 5 - 1
    assert step > 0, "sane params => guard never fires"
    print("[trap 2]   sentence chunker's <0 guard is dead code; step<=0 still hangs")

    print("\nALL ASSERTS GREEN — chunking trade-offs proven on report.md itself.")
