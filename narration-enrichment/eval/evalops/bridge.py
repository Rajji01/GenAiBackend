"""EvalOps dogfood bridge (P-IV Phase 2): exposes P-I's pure quality surfaces as
EvalOps tasks. Imported file-based by `evalops gate --task eval/evalops/bridge.py:<fn>`,
so it must work WITHOUT the narration venv — pii/merchant_norm are stdlib-pure."""

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from narration_enrichment.merchant_norm import canonicalize  # noqa: E402
from narration_enrichment.pii import redact  # noqa: E402


def pii_task(case_input):
    redacted, _tags = redact(case_input["narration"])
    return redacted


def merchant_task(case_input):
    return canonicalize(case_input["merchant"])
