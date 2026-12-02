"""EvalOps dogfood bridge (P-IV Phase 2): exposes P-I's pure quality surfaces as
EvalOps tasks. Imported file-based by `evalops gate --task eval/evalops/bridge.py:<fn>`,
so it must work WITHOUT the narration venv — pii/merchant_norm are stdlib-pure."""

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from narration_enrichment.bm25 import BM25  # noqa: E402
from narration_enrichment.merchant_norm import canonicalize  # noqa: E402
from narration_enrichment.pii import redact  # noqa: E402


def pii_task(case_input):
    redacted, _tags = redact(case_input["narration"])
    return redacted


def merchant_task(case_input):
    return canonicalize(case_input["merchant"])


# Fixed mini-corpus for the lexical retrieval golden: pins tokenizer/idf/ranking
# behavior of the shipped BM25 (the free half of retrieval quality; the dense
# half stays in run_eval_retrieval.py — priced, release-gate not commit-gate).
_RETRIEVAL_CORPUS = [
    ("refund-policy", "Refunds are processed within 30 days of the dispute being approved by a human reviewer."),
    ("card-dispute", "Card disputes require the transaction reference and must be raised within 60 days."),
    ("upi-limits", "UPI transactions above the daily limit are declined and limits reset at midnight IST."),
    ("kyc-docs", "KYC verification needs PAN and address proof and accounts stay restricted until verified."),
]


def retrieval_task(case_input):
    bm25 = BM25([text for _, text in _RETRIEVAL_CORPUS])
    scores = bm25.scores(case_input["query"])
    best = max(range(len(scores)), key=lambda i: scores[i])
    return _RETRIEVAL_CORPUS[best][0]
