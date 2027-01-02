"""
Lesson 25 — Prompt caching — GEMINI version (explicit context caching + implicit note).
Pairs with 25_prompt_caching_claude.py. Explainer: 25_prompt_caching.md.

Gemini ke DO mode:
  1. IMPLICIT — zero code: common prefix repeat hone par Google khud discount de sakta hai
     (usage me cached_content_token_count dikhta hai). Guarantee NAHI — bonus hai, plan nahi.
  2. EXPLICIT — neeche wala: ek named server-side cache OBJECT banao (lease!), har call
     usko reference kare. Discount guaranteed, PAR per-token-per-HOUR storage fee chalti
     hai jab tak object zinda hai — isliye TTL chhota rakho aur kaam ke baad DELETE karo.

Claude se philosophy ka farq: Claude ka cache_control ek request-side HINT hai (stateless,
koi handle nahi); Gemini ka explicit cache ek RESOURCE hai jise tu manage karta hai
(create → use → delete lifecycle). Concept ek — "stable prefix dobara mat ginno".

Run (LIVE — quota kharchta hai, Rajat ka leg; GEMINI_API_KEY chahiye):
    python anthropic-course/concepts/25_prompt_caching.py
"""

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

from google import genai
from google.genai import types

client = genai.Client()
MODEL = "gemini-3.6-flash"

# Explicit caching ka minimum-token floor model-dependent hai (Flash ~1024+, Pro zyada) —
# chhota content cache create hi refuse/waste karega. Isliye ek BADA stable document:
BIG_STABLE_DOC = (
    "TRANSACTION POLICY MANUAL (stable reference — yahi cache hota hai)\n"
    + "\n".join(
        f"Rule {i}: Disputes on category-{i % 7} transactions require evidence level "
        f"{i % 3 + 1}, reviewed within {i % 5 + 1} business days, escalation path E{i % 4}."
        for i in range(1, 220)
    )
)

SYSTEM_RULES = (
    "You are a policy assistant. Answer ONLY from the cached policy manual. "
    "Cite the rule number you used. If the manual does not cover it, say so."
)


def main() -> None:
    # ---- 1. LEASE the cache: named server-side object, TTL = 300s (5 min) -------------
    cache = client.caches.create(
        model=MODEL,
        config=types.CreateCachedContentConfig(
            display_name="lesson25-policy-manual",
            system_instruction=SYSTEM_RULES,
            contents=[BIG_STABLE_DOC],
            ttl="300s",  # storage meter isi ke against chalta hai — chhota rakho
        ),
    )
    print(f"cache created: {cache.name}")
    print(f"  cached tokens: {cache.usage_metadata.total_token_count}")

    try:
        # ---- 2. Do sawaal, dono ek hi cache ko REFERENCE karte hain -------------------
        for q in (
            "What is the evidence level for a category-3 transaction dispute?",
            "Which escalation path applies to rule 42?",
        ):
            resp = client.models.generate_content(
                model=MODEL,
                contents=q,
                config=types.GenerateContentConfig(cached_content=cache.name),
            )
            um = resp.usage_metadata
            # cached_content_token_count = jo tokens CACHE se aaye (discount rate pe);
            # prompt_token_count = total input (cached + naya sawal).
            print(f"\nQ: {q}\nA: {(resp.text or '').strip()[:160]}")
            print(
                f"   usage: prompt={um.prompt_token_count} "
                f"cached={um.cached_content_token_count} "
                f"output={um.candidates_token_count}"
            )
            assert (um.cached_content_token_count or 0) > 0, (
                "cached_content_token_count 0 hai — cache reference nahi lagi"
            )
    finally:
        # ---- 3. Lease KHATAM karo — storage meter yahin rukta hai ---------------------
        client.caches.delete(name=cache.name)
        print(f"\ncache deleted: {cache.name} (storage meter stopped)")


if __name__ == "__main__":
    main()
