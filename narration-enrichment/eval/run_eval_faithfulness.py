"""
Faithfulness-judge CALIBRATION runner (§3-14 Walk 10). Usage:

    uv run python eval/run_eval_faithfulness.py

LIVE-QUOTA run (one judge call per golden case — Rajat's call, rule 3-6).

What it measures — and deliberately NOT what you might expect: this run does
not grade the chat system; it grades THE JUDGE. The golden cases carry human
labels (expect_faithful), so the number that comes out is judge CALIBRATION:
"does the judge agree with a human on labeled cases?" Only a calibrated judge
earns the right to gate unlabeled prod answers later. (The retrieval half of
eval is code-graded and free — eval/run_eval_retrieval.py.)

Exits non-zero when calibration accuracy < GATE — fail-closed, same contract
as run_eval_disputes.py.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from narration_enrichment import faithfulness  # noqa: E402

GOLDEN = Path(__file__).parent / "golden_faithfulness.json"
GATE_MIN_CALIBRATION = 0.8  # the judge must agree with the human on >= 80%


def main() -> int:
    cases = json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]
    agree = 0
    print(f"\nfaithfulness-judge calibration over {len(cases)} labeled cases "
          f"(rubric {faithfulness.FAITHFULNESS_RUBRIC_VERSION})\n")
    for case in cases:
        result = faithfulness.judge_faithfulness(case["answer"], case["context"])
        ok = result.faithful == case["expect_faithful"]
        agree += ok
        print(f"  {'AGREE ' if ok else 'DIVERGE'} {case['id']:28} "
              f"score={result.score:.2f} judge_faithful={result.faithful} "
              f"human={case['expect_faithful']}")
        for quote in result.unsupported_quotes:
            print(f"           unsupported: \"{quote[:70]}\"")

    accuracy = agree / len(cases)
    print(f"\ncalibration accuracy: {accuracy:.2f} (gate {GATE_MIN_CALIBRATION})")
    if accuracy < GATE_MIN_CALIBRATION:
        print("GATE FAILED — do not trust this judge on unlabeled answers; "
              "re-pin the rubric/model and re-run.")
        return 1
    print("GATE PASSED — the judge may gate unlabeled answers at this rubric version.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
