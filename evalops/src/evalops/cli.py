"""CLI: register / run / gate / history. Gate speaks in exit codes (0 pass / 1 breach)
because CI reads exit codes, not prose."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import select

from evalops import datasets as ds
from evalops.db import Dataset, JudgeCalibration, Run, get_engine, session_scope
from evalops.gate import evaluate
from evalops.judge import calibration_verdict, latest_calibration, load_labels, run_calibration
from evalops.mining import add_candidates, export_dataset, load_candidates_file, promote, reject
from evalops.runner import run_dataset


def load_task(spec: str) -> Callable[[Any], Any]:
    """'pkg.mod:fn' or 'path/to/file.py:fn'."""
    if ":" not in spec:
        raise SystemExit(f"task must be 'module:function' or 'file.py:function', got {spec!r}")
    target, fn_name = spec.rsplit(":", 1)
    if target.endswith(".py") or "/" in target or "\\" in target:
        path = Path(target)
        module_spec = importlib.util.spec_from_file_location(path.stem, path)
        if module_spec is None or module_spec.loader is None:
            raise SystemExit(f"cannot load task file: {target}")
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
    else:
        sys.path.insert(0, os.getcwd())
        module = importlib.import_module(target)
    try:
        return getattr(module, fn_name)
    except AttributeError:
        raise SystemExit(f"{target} has no function {fn_name!r}") from None


def _register_and_run(engine, dataset_path: str, task_spec: str, scorers: list[str],
                      judge=None, judge_name: str | None = None):
    task = load_task(task_spec)
    dataset_in = ds.load_file(dataset_path)
    with session_scope(engine) as session:
        row, created = ds.register(session, dataset_in)
        summary, outcomes = run_dataset(session, row, task, task_spec, scorers,
                                        judge=judge, judge_name=judge_name)
        session.flush()
        return row, created, summary, outcomes


def _print_run(summary, outcomes) -> None:
    print(f"\nrun #{summary.run_id}  dataset={summary.dataset_name} v{summary.dataset_version}  task={summary.task_name}")
    print(f"{'case':<28} {'status':<8} {'min':<6} detail")
    print("-" * 72)
    for oc in outcomes:
        status = "ERROR" if oc.error else ("pass" if oc.passed else "FAIL")
        min_s = "-" if oc.min_score is None else f"{oc.min_score:.2f}"
        detail = oc.error or (oc.reasons[0] if oc.reasons else "")
        print(f"{oc.key:<28} {status:<8} {min_s:<6} {detail[:60]}")
    print("-" * 72)
    means = "  ".join(f"mean.{k}={v:.3f}" for k, v in summary.means.items())
    print(f"total={summary.total}  passed={summary.passed}  errored={summary.errored}  "
          f"pass_rate={summary.pass_rate:.3f}  {means}")


def cmd_register(args) -> int:
    engine = get_engine(args.db)
    dataset_in = ds.load_file(args.dataset)
    with session_scope(engine) as session:
        row, created = ds.register(session, dataset_in)
        print(f"{'registered' if created else 'already registered'}: "
              f"{row.name} v{row.version}  checksum={row.checksum[:12]}  cases={len(dataset_in.cases)}")
    return 0


def cmd_run(args) -> int:
    judge_fn = None
    if args.judge:
        if not args.judge_name:
            raise SystemExit("--judge needs --judge-name (the label its scores are recorded under)")
        judge_fn = load_task(args.judge)
    engine = get_engine(args.db)
    _, _, summary, outcomes = _register_and_run(
        engine, args.dataset, args.task, args.scorer, judge=judge_fn, judge_name=args.judge_name
    )
    _print_run(summary, outcomes)
    return 0


def cmd_gate(args) -> int:
    # utf-8-sig: Windows tooling (PowerShell Out-File) writes a BOM; plain utf-8 still decodes fine
    config = json.loads(Path(args.config).read_text(encoding="utf-8-sig"))
    engine = get_engine(args.db)

    # The product rule, enforced BEFORE any task spend (resolve-before-spend):
    # a judge enters a GATE only through its latest stored CAN-GATE calibration.
    judge_fn = None
    judge_name = None
    judge_cfg = config.get("judge")
    if judge_cfg:
        judge_name = judge_cfg.get("name")
        judge_spec = judge_cfg.get("spec")
        if not judge_name or not judge_spec:
            raise SystemExit("gate config 'judge' needs both 'name' and 'spec'")
        with session_scope(engine) as session:
            cal = latest_calibration(session, judge_name)
            if cal is None:
                print(f"GATE: FAIL (judge {judge_name!r} has no stored calibration - "
                      f"run 'evalops judge calibrate' first; an uncalibrated judge cannot gate)")
                return 1
            if not cal.can_gate:
                print(f"GATE: FAIL (judge {judge_name!r} latest calibration says CANNOT GATE: {cal.reason})")
                return 1
            print(f"judge {judge_name!r} calibrated to gate - {cal.reason}")
        judge_fn = load_task(judge_spec)

    _, _, summary, outcomes = _register_and_run(
        engine, config["dataset"], config["task"], config.get("scorers", ["exact"]),
        judge=judge_fn, judge_name=judge_name
    )
    _print_run(summary, outcomes)
    verdict = evaluate(summary, outcomes, config.get("thresholds", {}), config.get("per_case_floor"))
    print("\nGATE CHECKS")
    for c in verdict.checks:
        actual = "missing" if c.actual is None else f"{c.actual:.3f}"
        mark = "ok  " if c.ok else "FAIL"
        print(f"  [{mark}] {c.name:<20} threshold={c.threshold:<8} actual={actual}  {c.detail}")
    print(f"\nGATE: {'PASS' if verdict.passed else 'FAIL (release blocked)'}")
    return 0 if verdict.passed else 1


def cmd_history(args) -> int:
    engine = get_engine(args.db)
    with session_scope(engine) as session:
        rows = session.execute(
            select(Run, Dataset).join(Dataset, Run.dataset_id == Dataset.id).order_by(Run.id.desc()).limit(args.limit)
        ).all()
        print(f"{'run':<6} {'dataset':<24} {'ver':<5} {'task':<30} summary")
        for run, dataset in rows:
            print(f"{run.id:<6} {dataset.name:<24} {dataset.version:<5} {run.task_name[:28]:<30} {run.summary_json or '-'}")
    return 0


def cmd_judge_calibrate(args) -> int:
    labels = load_labels(args.labels)
    judge_fn = load_task(args.judge)
    result = run_calibration(judge_fn, labels.labels)
    allowed, reason = calibration_verdict(result, args.min_labels, args.min_agreement)

    print(f"calibration  judge={args.name}  spec={args.judge}")
    print(f"  labels={result.total}  judged={result.judged}  errors={result.errors or '-'}")
    if result.report is not None:
        r = result.report
        kappa = "-" if r.kappa is None else f"{r.kappa:.3f}"
        print(f"  agreement={r.agreement_rate:.3f}  kappa={kappa}  tp={r.tp} tn={r.tn} fp={r.fp} fn={r.fn}")

    engine = get_engine(args.db)
    with session_scope(engine) as session:
        r = result.report
        session.add(JudgeCalibration(
            judge_name=args.name,
            judge_spec=args.judge,
            n_labels=result.total,
            judged=result.judged,
            errors_json=json.dumps(result.errors),
            agreement_rate=None if r is None else r.agreement_rate,
            kappa=None if r is None else r.kappa,
            tp=None if r is None else r.tp,
            tn=None if r is None else r.tn,
            fp=None if r is None else r.fp,
            fn=None if r is None else r.fn,
            can_gate=allowed,
            reason=reason,
        ))

    print(f"\nJUDGE: {'CAN GATE' if allowed else 'CANNOT GATE'} - {reason}")
    return 0 if allowed else 1


def cmd_judge_list(args) -> int:
    engine = get_engine(args.db)
    with session_scope(engine) as session:
        rows = session.execute(
            select(JudgeCalibration).order_by(JudgeCalibration.id.desc()).limit(args.limit)
        ).scalars().all()
        print(f"{'id':<4} {'judge':<20} {'labels':<7} {'agree':<7} {'kappa':<7} {'gate?':<7} reason")
        for row in rows:
            agree = "-" if row.agreement_rate is None else f"{row.agreement_rate:.3f}"
            kappa = "-" if row.kappa is None else f"{row.kappa:.3f}"
            gate = "YES" if row.can_gate else "no"
            print(f"{row.id:<4} {row.judge_name[:18]:<20} {row.n_labels:<7} {agree:<7} {kappa:<7} {gate:<7} {row.reason[:50]}")
    return 0


def cmd_candidates_add(args) -> int:
    batch = load_candidates_file(args.file)
    engine = get_engine(args.db)
    with session_scope(engine) as session:
        added, skipped = add_candidates(session, batch)
    print(f"candidates: added={added}  skipped_duplicates={skipped}  source={batch.source or '-'}")
    return 0


def cmd_candidates_list(args) -> int:
    from evalops.db import Candidate

    engine = get_engine(args.db)
    with session_scope(engine) as session:
        q = select(Candidate).order_by(Candidate.id.desc()).limit(args.limit)
        if args.status:
            q = select(Candidate).where(Candidate.status == args.status).order_by(Candidate.id.desc()).limit(args.limit)
        rows = session.execute(q).scalars().all()
        print(f"{'id':<4} {'status':<10} {'source':<20} {'input':<40} prod_output")
        for r in rows:
            print(f"{r.id:<4} {r.status:<10} {(r.source or '-')[:18]:<20} {r.input_json[:38]:<40} {(r.output_json or '-')[:30]}")
    return 0


def cmd_candidates_promote(args) -> int:
    expected = None if args.expected is None else json.loads(args.expected)
    engine = get_engine(args.db)
    try:
        with session_scope(engine) as session:
            row, case_key = promote(session, args.id, args.dataset, expected=expected, key=args.key)
            print(f"promoted candidate {args.id} -> {row.name} v{row.version} as case {case_key!r} (provenance=mined)")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    return 0


def cmd_candidates_reject(args) -> int:
    engine = get_engine(args.db)
    try:
        with session_scope(engine) as session:
            reject(session, args.id, args.reason)
            print(f"rejected candidate {args.id}")
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    return 0


def cmd_export(args) -> int:
    engine = get_engine(args.db)
    try:
        with session_scope(engine) as session:
            payload = export_dataset(session, args.name, args.version)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"exported {args.name} -> {args.out} ({len(payload['cases'])} cases)")
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalops", description="EvalOps - evals that gate releases")
    parser.add_argument("--db", default=None, help="database URL (default: sqlite:///evalops.db or EVALOPS_DATABASE_URL)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("register", help="register a dataset (checksum-idempotent)")
    p.add_argument("dataset")
    p.set_defaults(fn=cmd_register)

    p = sub.add_parser("run", help="run a task over a dataset with scorers")
    p.add_argument("dataset")
    p.add_argument("--task", required=True, help="module:function or file.py:function")
    p.add_argument("--scorer", action="append", default=None, help="repeatable; default: exact")
    p.add_argument("--judge", default=None, help="optional judge module:function -> bool (scores as judge:<name>)")
    p.add_argument("--judge-name", default=None, help="label for the judge's scores")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("gate", help="run + fail-closed threshold check (exit 1 on breach)")
    p.add_argument("--config", required=True, help="gate config JSON")
    p.set_defaults(fn=cmd_gate)

    p = sub.add_parser("history", help="recent runs")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(fn=cmd_history)

    judge = sub.add_parser("judge", help="LLM-judge calibration (a judge gates only after can_gate says yes)")
    judge_sub = judge.add_subparsers(dest="judge_command", required=True)

    p = judge_sub.add_parser("calibrate", help="run a judge over human labels; exit 1 = CANNOT GATE")
    p.add_argument("labels", help="labels JSON: {labels: [{input, output, human}]}")
    p.add_argument("--judge", required=True, help="module:function or file.py:function -> bool")
    p.add_argument("--name", required=True, help="judge name for the calibration record")
    p.add_argument("--min-labels", type=int, default=30)
    p.add_argument("--min-agreement", type=float, default=0.85)
    p.set_defaults(fn=cmd_judge_calibrate)

    p = judge_sub.add_parser("list", help="stored calibrations (refusals included - they are evidence)")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(fn=cmd_judge_list)

    cand = sub.add_parser("candidates", help="mined eval-case review queue (prod failures -> goldens, through a human)")
    cand_sub = cand.add_subparsers(dest="candidates_command", required=True)

    p = cand_sub.add_parser("add", help="queue candidates from a JSON file (checksum-idempotent)")
    p.add_argument("file", help='{"source": "...", "candidates": [{"input", "output"?, "note"?}]}')
    p.set_defaults(fn=cmd_candidates_add)

    p = cand_sub.add_parser("list", help="review queue")
    p.add_argument("--status", default=None, choices=["pending", "promoted", "rejected"])
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(fn=cmd_candidates_list)

    p = cand_sub.add_parser("promote", help="promote a pending candidate into a dataset (new version, provenance=mined)")
    p.add_argument("id", type=int)
    p.add_argument("--dataset", required=True)
    p.add_argument("--expected", default=None, help="expected value as JSON (e.g. '\"food\"'); omit for judge-scored sets")
    p.add_argument("--key", default=None, help="case key (default: mined-<id>)")
    p.set_defaults(fn=cmd_candidates_promote)

    p = cand_sub.add_parser("reject", help="reject a pending candidate (stays stored - evidence)")
    p.add_argument("id", type=int)
    p.add_argument("--reason", default="")
    p.set_defaults(fn=cmd_candidates_reject)

    p = sub.add_parser("export", help="export a dataset version to golden-file JSON (commit it; gates run from files)")
    p.add_argument("name")
    p.add_argument("--version", type=int, default=None, help="default: latest")
    p.add_argument("--out", default=None, help="write to file instead of stdout")
    p.set_defaults(fn=cmd_export)

    args = parser.parse_args(argv)
    if getattr(args, "scorer", None) is not None and not args.scorer:
        args.scorer = None
    if hasattr(args, "scorer") and args.scorer is None:
        args.scorer = ["exact"]
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
