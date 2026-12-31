"""P7 CLI — the end-to-end surface: ask / resume / show / list / check-providers.

Cost honesty in the command set:
  - `show` and `list` are FREE (pure DB reads — the poke commands).
  - `check-providers` is a live search+fetch drill, NO LLM (keyless, free).
  - `ask` / `resume` are the priced paths (GEMINI_API_KEY; budgets clamp them).

Resume semantics follow the single-writer design: a crashed run still holds
its executor token, so resuming it requires an explicit `--steal` — the
takeover is an operator DECISION, never a timeout guess.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import AgentStep, PlanTaskRow, Report, ResearchRun, Source, create_run, get_engine
from .schemas import DEFAULT_FETCH_BUDGET, DEFAULT_LLM_CALL_BUDGET

_ENV_CANDIDATES = (".env", "deep-research/.env", "../narration-enrichment/.env")


def _load_dotenv() -> None:
    """Minimal loader: KEY=VALUE lines, os.environ wins, values never logged."""
    for candidate in _ENV_CANDIDATES:
        path = pathlib.Path(candidate)
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _print_report(report: Report) -> None:
    verified = json.loads(report.verified_json or "{}")
    print("\n=== REPORT ===")
    print(verified.get("summary", "(no summary)"))
    for i, claim in enumerate(verified.get("claims", []), 1):
        flag = "  [UNVERIFIED - no earned citation]" if claim["unverified"] else ""
        print(f"\n{i}. {claim['text']}{flag}")
        for cit in claim["citations"]:
            print(f"   [source {cit['source_id']}] \"{cit['quote']}\"")
    if verified.get("dropped_citations"):
        print(f"\n(dropped fabricated/phantom citations: {verified['dropped_citations']})")
    if report.critic_json:
        critic = json.loads(report.critic_json)
        print(f"\n--- critic (conflict scan: {critic['conflict_scan']}) ---")
        for c in critic["conflicts"]:
            print(f"SOURCES DISAGREE on {c['topic']}:")
            print(f"  A [source {c['side_a']['source_id']}] \"{c['side_a']['quote']}\"")
            print(f"  B [source {c['side_b']['source_id']}] \"{c['side_b']['quote']}\"")
        if critic.get("dropped_conflicts"):
            print(f"(dropped unverifiable conflict findings: {critic['dropped_conflicts']})")


def _cmd_ask(args) -> int:
    _load_dotenv()
    from .critic import critique
    from .executor import execute_run
    from .live_providers import make_default_fetch, make_default_search
    from .llm import make_gemini_llm

    llm = make_gemini_llm(args.model)
    engine = get_engine(args.db)
    with Session(engine) as session:
        run = create_run(session, args.question, args.llm_budget, args.fetch_budget)
        session.commit()
        run_id = run.id
        print(f"run {run_id} created (llm budget {args.llm_budget}, fetch budget {args.fetch_budget})")
        result = execute_run(session, run_id, llm, make_default_search(), make_default_fetch())
        print(f"execution: {result}")
        report = critique(session, run_id, llm)
        _print_report(report)
        run = session.get(ResearchRun, run_id)
        print(f"\nspend: llm {run.llm_calls_used}/{run.llm_call_budget}, "
              f"fetches {run.fetches_used}/{run.fetch_budget} | resume/show id: {run_id}")
    return 0


def _cmd_resume(args) -> int:
    _load_dotenv()
    from .critic import critique
    from .executor import execute_run
    from .live_providers import make_default_fetch, make_default_search
    from .llm import make_gemini_llm

    llm = make_gemini_llm(args.model)
    engine = get_engine(args.db)
    with Session(engine) as session:
        result = execute_run(
            session, args.run_id, llm, make_default_search(), make_default_fetch(),
            steal=args.steal,
        )
        if not result.get("claimed"):
            print(f"REFUSED: {result['hint']}")
            return 1
        print(f"execution: {result}")
        report = critique(session, args.run_id, llm)
        _print_report(report)
    return 0


def _cmd_show(args) -> int:
    engine = get_engine(args.db)
    with Session(engine) as session:
        run = session.get(ResearchRun, args.run_id)
        if run is None:
            print(f"run {args.run_id} not found")
            return 1
        print(f"run {run.id} [{run.status}] q={run.question!r}")
        print(f"spend: llm {run.llm_calls_used}/{run.llm_call_budget}, "
              f"fetches {run.fetches_used}/{run.fetch_budget}")
        tasks = session.execute(
            select(PlanTaskRow).where(PlanTaskRow.run_id == run.id).order_by(PlanTaskRow.task_index)
        ).scalars().all()
        for t in tasks:
            steps = session.execute(
                select(AgentStep).where(AgentStep.task_id == t.id).order_by(AgentStep.step_index)
            ).scalars().all()
            print(f"  task {t.task_index} [{t.status}] ({t.role}) {t.brief[:80]!r} - {len(steps)} steps")
            for s in steps:
                action = json.loads(s.action_json).get("action", "?")
                done = "ok" if s.observation_json is not None else "NOT EXECUTED (crash marker)"
                print(f"    step {s.step_index}: {action} [{done}]")
        sources = session.execute(
            select(Source).where(Source.run_id == run.id).order_by(Source.id)
        ).scalars().all()
        print(f"  sources: {len(sources)}")
        for s in sources:
            print(f"    [source {s.id}] {s.url} {('- ' + s.title) if s.title else ''}")
        report = session.execute(
            select(Report).where(Report.run_id == run.id).order_by(Report.id.desc())
        ).scalars().first()
        if report is not None:
            _print_report(report)
        else:
            print("  (no report yet)")
    return 0


def _cmd_list(args) -> int:
    engine = get_engine(args.db)
    with Session(engine) as session:
        runs = session.execute(
            select(ResearchRun).order_by(ResearchRun.id.desc()).limit(args.limit)
        ).scalars().all()
        if not runs:
            print("no runs yet - try: research ask \"your question\"")
            return 0
        for r in runs:
            print(f"{r.id}\t[{r.status}]\tllm {r.llm_calls_used}/{r.llm_call_budget}\t{r.question[:70]!r}")
    return 0


def _cmd_check_providers(args) -> int:
    """FREE live drill: search + fetch, no LLM (lead-enrichment's pattern)."""
    from .live_providers import make_default_fetch, make_default_search

    ok = True
    try:
        hits = make_default_search().search("Anthropic model release")
        print(f"search: {len(hits)} hits" + (f"; first: {hits[0].url}" if hits else ""))
        ok = ok and bool(hits)
    except Exception as exc:
        print(f"search FAILED: {type(exc).__name__}")
        ok = False
    try:
        text = make_default_fetch().fetch("https://example.com")
        print(f"fetch: example.com -> {len(text)} chars")
        ok = ok and len(text) > 0
    except Exception as exc:
        print(f"fetch FAILED: {type(exc).__name__}")
        ok = False
    print("PROVIDERS GREEN" if ok else "PROVIDERS DEGRADED")
    return 0 if ok else 1


def _cmd_grade(args) -> int:
    """FREE trajectory eval: code-grade stored trails (walk 193).

    Regression checks GATE (budgets/checkpoints/finish — a FAIL means the cage
    broke); capability metrics (citation yield, source utilization) are REPORTED,
    not gated — they need a baseline before a threshold would be honest.
    """
    import json as _json

    from .trajectory import FAIL, aggregate, grade_run

    engine = get_engine(args.db)
    with Session(engine) as session:
        if args.run_id is not None:
            run_ids = [args.run_id]
        else:
            run_ids = [
                r.id
                for r in session.execute(
                    select(ResearchRun).where(ResearchRun.status == "done")
                ).scalars()
            ]
        graded = []
        for rid in run_ids:
            g = grade_run(session, rid)
            if g is None:
                print(f"run {rid}: not found")
                return 1
            graded.append(g)
            print(_json.dumps(g, indent=2))
        if not graded:
            print("no finished runs to grade - run: research ask \"...\" first")
            return 0
        summary = aggregate(graded)
        print(_json.dumps({"aggregate": summary}, indent=2))
        if args.gate and summary["gate"] == FAIL:
            print("TRAJECTORY GATE: FAIL")
            return 1
        if args.gate:
            print("TRAJECTORY GATE: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="research", description="Deep-Research Multi-Agent Worker (P-II)")
    parser.add_argument("--db", default=None, help="database URL (default: sqlite:///research.db or RESEARCH_DATABASE_URL)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ask", help="run a research question end to end (needs GEMINI_API_KEY)")
    p.add_argument("question")
    p.add_argument("--llm-budget", type=int, default=DEFAULT_LLM_CALL_BUDGET)
    p.add_argument("--fetch-budget", type=int, default=DEFAULT_FETCH_BUDGET)
    p.add_argument("--model", default=None)
    p.set_defaults(fn=_cmd_ask)

    p = sub.add_parser("resume", help="resume a crashed/stopped run (crashed runs need --steal)")
    p.add_argument("run_id", type=int)
    p.add_argument("--steal", action="store_true", help="take over another executor's claim (operator decision)")
    p.add_argument("--model", default=None)
    p.set_defaults(fn=_cmd_resume)

    p = sub.add_parser("show", help="FREE: print a run's trail, sources and report")
    p.add_argument("run_id", type=int)
    p.set_defaults(fn=_cmd_show)

    p = sub.add_parser("list", help="FREE: recent runs")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(fn=_cmd_list)

    p = sub.add_parser("check-providers", help="FREE live drill: search + fetch, no LLM")
    p.set_defaults(fn=_cmd_check_providers)

    p = sub.add_parser("grade", help="FREE trajectory eval: code-grade stored run trails")
    p.add_argument("run_id", type=int, nargs="?", default=None, help="one run (default: all finished runs)")
    p.add_argument("--gate", action="store_true", help="exit 1 if any structural check fails")
    p.set_defaults(fn=_cmd_grade)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
