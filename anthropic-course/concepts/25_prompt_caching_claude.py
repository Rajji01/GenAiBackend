"""
Lesson 25 — Prompt caching — CLAUDE (native Anthropic API) version.
Pairs with 25_prompt_caching.py (Gemini explicit caching). Explainer: 25_prompt_caching.md.

Claude ka caching EXPLICIT + REQUEST-SIDE hai: koi server object nahi banta — tu rendered
prompt me `cache_control` breakpoint lagata hai, aur cache key = us point tak ke EXACT
BYTES (order: tools -> system -> messages). Do rules jo sab decide karti hain:
  1. PREFIX match — ek byte badla to us point ke baad ka sab invalid.
  2. Minimum cacheable prefix model-dependent (512-4096 tokens) — chhota prefix SILENTLY
     cache nahi hota: koi error nahi, bas cache_creation_input_tokens: 0. Usage fields
     hi ground truth hain.

Ye script teen calls se POORA contract PROVE karti hai (assert ke saath):
  call 1: same prefix, pehli baar  -> cache_creation > 0  (write premium 1.25x diya)
  call 2: same prefix, dobara      -> cache_read > 0      (discount ~0.1x mila)
  call 3: prefix me EK LINE badli  -> cache_read == 0     (invalidation — the trap, live)

Run (LIVE — tokens kharchta hai, Rajat ka leg; ANTHROPIC_API_KEY chahiye):
    python anthropic-course/concepts/25_prompt_caching_claude.py
"""

from pathlib import Path

from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")
client = Anthropic()
MODEL = "claude-haiku-5-5"  # course convention: cheapest current model; min cacheable = 512 tokens

# System prompt ko minimum floor (512 tokens) se COMFORTABLY bada banaya — warna breakpoint
# hone ke bawajood silently kuch cache nahi hota (lesson ka gotcha #1):
STABLE_RULES = (
    "You are a policy assistant. Answer ONLY from the policy manual below. "
    "Cite the rule number you used. If the manual does not cover it, say so.\n\n"
    "TRANSACTION POLICY MANUAL (stable reference — yahi prefix cache hota hai)\n"
    + "\n".join(
        f"Rule {i}: Disputes on category-{i % 7} transactions require evidence level "
        f"{i % 3 + 1}, reviewed within {i % 5 + 1} business days, escalation path E{i % 4}."
        for i in range(1, 220)
    )
)


def ask(question: str, rules: str):
    """Ek call: stable rules CACHED system block me, volatile sawal messages me (stability
    order = cache order). Return: (answer_text, usage)."""
    message = client.messages.create(
        model=MODEL,
        max_tokens=300,
        system=[
            {
                "type": "text",
                "text": rules,
                "cache_control": {"type": "ephemeral"},  # 5-min TTL; breakpoint = is block tak sab
            }
        ],
        messages=[{"role": "user", "content": question}],
    )
    text = next((b.text for b in message.content if getattr(b, "type", None) == "text"), "")
    return text, message.usage


def show(label: str, usage) -> None:
    # input_tokens sirf UNCACHED remainder hai — total = teeno ka sum (akela field mat padho)
    print(
        f"{label}: write={usage.cache_creation_input_tokens} "
        f"read={usage.cache_read_input_tokens} uncached={usage.input_tokens}"
    )


if __name__ == "__main__":
    q = "What is the evidence level for a category-3 transaction dispute?"

    # Call 1 — cold: prefix pehli baar dikha, provider cache LIKHTA hai (1.25x premium).
    a1, u1 = ask(q, STABLE_RULES)
    show("call 1 (cold)   ", u1)
    assert u1.cache_creation_input_tokens > 0, (
        "write 0 hai — prefix minimum floor (512 tok) se chhota ya marker galat jagah"
    )

    # Call 2 — warm: byte-identical prefix, ab READ hota hai (~0.1x). Yahi paisa hai.
    a2, u2 = ask("Which escalation path applies to rule 42?", STABLE_RULES)
    show("call 2 (warm)   ", u2)
    assert u2.cache_read_input_tokens > 0, "read 0 hai — silent invalidator dhundho (byte diff)"

    # Call 3 — THE TRAP, live: prefix ke SHURU me ek chhota sa 'harmless' dynamic field
    # (jo log datetime.now() se karte hain) — aur pura cache invalid. Write premium phir se.
    poisoned = "session: 2027-01-02T03:00:00Z\n" + STABLE_RULES
    a3, u3 = ask(q, poisoned)
    show("call 3 (poisoned)", u3)
    assert u3.cache_read_input_tokens == 0, "read aa gaya?! prefix-match invariant toot gaya"
    print(
        "\nLESSON PROVED: ek line prefix ke aage judi -> 100% miss + naya write premium.\n"
        "Prod me yahi SILENT regression hota hai: errors zero, bill 3x. Standing check rakho:\n"
        "do identical requests, dusri me cache_read_input_tokens > 0 (integration test)."
    )
