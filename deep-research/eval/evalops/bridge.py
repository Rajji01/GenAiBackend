"""EvalOps bridge — P-II is EvalOps customer #2 (frozen decision #9).

Exposes the report-trust arithmetic (earned citations + conflict verification)
as EvalOps tasks. Imported file-based by
`uv run --project ../evalops evalops gate --task eval/evalops/bridge.py:<fn>`,
so it runs inside the EVALOPS venv: it may import deep_research only through
modules whose deps evalops already has (pydantic) — the pure verify functions,
never the DB/session layer."""

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from deep_research.critic import CriticScan, verify_conflict_findings  # noqa: E402
from deep_research.synthesizer import ReportDraft, verify_claims  # noqa: E402


def _content_map(case_input):
    # JSON object keys are strings; source ids are ints
    return {int(k): v for k, v in case_input["sources"].items()}


def citations_task(case_input):
    """Pin the earned-citations verdicts: which claims ship unverified and how
    many citations get dropped - the anti-fabrication contract as a golden."""
    draft = ReportDraft.model_validate(case_input["draft"])
    out = verify_claims(_content_map(case_input), draft)
    return {
        "unverified": [c["unverified"] for c in out["claims"]],
        "dropped": out["dropped_citations"],
    }


def conflicts_task(case_input):
    """Pin the conflict-verification arithmetic: a critic can propose a
    disagreement, it cannot manufacture the evidence for one."""
    scan = CriticScan.model_validate(case_input["scan"])
    kept, dropped = verify_conflict_findings(_content_map(case_input), scan)
    return {"kept": len(kept), "dropped": dropped}
