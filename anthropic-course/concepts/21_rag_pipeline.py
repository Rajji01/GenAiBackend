"""
Lesson 21 — The complete RAG pipeline — ZERO-QUOTA runnable.
Explainer: 21_rag_pipeline.md. Live E2E twin: 21_rag_pipeline_claude.py.

Course ka 2D toy model ("dim 1 = medical-ness, dim 2 = software-ness" —
pedagogical fiction, L20 ne bola real dims unreadable hote hain) ke EXACT
numbers re-derive + assert karta hai, cosine ke properties pin karta hai,
aur ek pure-python "vector database" me poora query-time path chalata hai.

Catch: course ka medical-similarity figure 0.398 unke APNE vectors se
nahi nikalta — sahi value 0.434 hai (niche asserted). "Re-derive, don't
recall" — course pe bhi lagu.

Run (no key, no network):
    python anthropic-course/concepts/21_rag_pipeline.py
"""

import math


def norm(v):
    return math.sqrt(sum(x * x for x in v))


def normalize(v):
    n = norm(v)
    return [x / n for x in v]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / (norm(a) * norm(b))


def close(x, y, tol=1e-3):  # course prints truncate (0.9937 -> "0.993")
    return abs(x - y) < tol


if __name__ == "__main__":
    # Step 1-2: course ke raw embeddings. Dekho vocabulary SWAP: medical
    # text me "bug" hai, software text me "infection vectors" — isi liye
    # dono vectors me doosri dimension ka thoda score hai (L19 ka
    # contamination point, miniature me).
    medical_raw = [0.97, 0.34]   # "...XDR-47, a 'bug' we have not seen before"
    software_raw = [0.30, 0.97]  # "...infection vectors in our distributed systems"

    # Normalization: magnitude -> 1.0 (course ke printed values asserted).
    med, soft = normalize(medical_raw), normalize(software_raw)
    assert close(med[0], 0.944) and close(med[1], 0.331), med
    assert close(soft[0], 0.295) and close(soft[1], 0.955), soft
    for v in (med, soft):
        assert close(norm(v), 1.0)
    print(f"medical  normalized: [{med[0]:.3f}, {med[1]:.3f}]  (course: [0.944, 0.331])")
    print(f"software normalized: [{soft[0]:.3f}, {soft[1]:.3f}]  (course: [0.295, 0.955])")

    # Step 3: "vector database" at this scale = a list + a sort. Yehi
    # tera rag.py SQLite rows pe karta hai — DB specialization (ANN/HNSW)
    # tab chahiye jab corpus itna bada ho ki sab compare karna mehenga ho.
    vector_db = [("medical", med), ("software", soft)]

    # Step 4: query embed + normalize (course values asserted).
    query = normalize([0.1, 0.89])
    assert close(query[0], 0.112) and close(query[1], 0.993), query
    print(f"query    normalized: [{query[0]:.3f}, {query[1]:.3f}]  (course: [0.112, 0.993])")

    # Step 5: similarity search = cosine, sorted desc. Unit vectors pe
    # cosine == dot (denominator 1x1) — L20 ka MRL gotcha yaad rakh:
    # truncation ke baad ye shortcut TOOT jaata hai.
    ranked = sorted(((name, cosine(query, v)) for name, v in vector_db),
                    key=lambda nv: nv[1], reverse=True)
    for name, v in vector_db:
        assert close(cosine(query, v), sum(q * x for q, x in zip(query, v)))

    (win_name, win_sim), (lose_name, lose_sim) = ranked
    print(f"\nranked: {win_name}={win_sim:.3f}  {lose_name}={lose_sim:.3f}")
    assert win_name == "software" and close(win_sim, 0.983, 1e-3)
    # COURSE SLIP: unka claimed 0.398 unke vectors se nahi aata — 0.434 aata hai.
    assert close(lose_sim, 0.434, 1e-3), f"medical sim is {lose_sim:.3f}"
    print("course said medical=0.398 — unke apne vectors se 0.434 nikalta hai (slip pinned)")

    # Cosine ke 4 anchor-points + cosine distance = 1 - similarity.
    assert close(cosine([1, 0], [1, 0]), 1.0)        # same direction
    assert close(cosine([1, 0], [-1, 0]), -1.0)      # opposite
    assert close(cosine([1, 0], [0, 1]), 0.0)        # perpendicular = unrelated
    assert close(1 - win_sim, 1 - 0.983, 1e-3)       # distance: 0 = closest
    print("cosine anchors hold: same=1, opposite=-1, perpendicular=0; distance = 1 - sim")

    # Step 6: prompt assembly — aur RETRIEVAL ki seema ka honest point:
    # jeeta hua chunk user ke sawaal ("how many bugs FIXED?") ka jawab
    # CARRY hi nahi karta. Retrieval sirf sabse-kam-door chunk laata hai;
    # "accurate response" ab generation ki faithfulness pe hai — sahi
    # jawab yahan "report me count diya hi nahi" hota (walk-10 ka beat).
    prompt = ("Answer the user's question using ONLY the report excerpt.\n\n"
              "<user_question>\nHow many bugs did engineers fix this year?\n"
              "</user_question>\n\n<report>\n## Section 2: Software Engineering\n"
              "This division dedicated significant effort to studying various "
              "infection vectors in our distributed systems\n</report>")
    assert "bug" not in prompt.split("<report>")[1].lower().replace("debug", "")
    print("\nStep 6 prompt built — note: the winning chunk contains NO bug count;")
    print("a faithful answer is 'the report does not say', not a made-up number.")

    print("\nALL ASSERTS GREEN — course numbers re-derived (one slip caught: 0.398 -> 0.434).")
