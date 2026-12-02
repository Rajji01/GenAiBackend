"""Phase 6, the honest thin rung: a SELF-CONTAINED static HTML report built
from the DB. No server, no auth, no JS, no dependency — a CI job runs
`evalops report --out report.html` and uploads it as an artifact; a human opens
a file. (A live dashboard is a different product with an ops burden; this ships
the 80% — what ran, what gated, which judges may gate, what awaits review.)

Every DB string is html.escape()d: dataset names, task specs and judge reasons
are DATA, and this file is opened in browsers — an unescaped hostile case key
must never become markup."""

from __future__ import annotations

import json
from datetime import datetime
from html import escape

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from evalops.db import Candidate, Dataset, JudgeCalibration, Run

_CSS = """
:root { --bg:#f6f7fb; --card:#ffffff; --ink:#23263a; --muted:#6b7194; --line:#e3e6f2;
        --ok:#1a7f4b; --bad:#b3264a; --accent:#4650c9; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#14162210; } :root { --bg:#141622; --card:#1d2032; --ink:#e8eaf6;
        --muted:#8a90b8; --line:#2c3050; --ok:#4fd08a; --bad:#ff7a9c; --accent:#8c94ff; }
}
body { background:var(--bg); color:var(--ink); font:15px/1.55 system-ui,Segoe UI,sans-serif;
       margin:0; padding:24px 16px; }
main { max-width:980px; margin:0 auto; }
h1 { font-size:1.5rem; } h2 { font-size:1.1rem; margin:28px 0 8px; }
.sub { color:var(--muted); font-size:.85rem; }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line);
        border-radius:8px; overflow:hidden; font-size:.85rem; }
th, td { text-align:left; padding:7px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--muted); font-weight:600; }
.ok { color:var(--ok); font-weight:600; } .bad { color:var(--bad); font-weight:600; }
.empty { color:var(--muted); font-style:italic; padding:10px; }
"""


def _fmt(dt: datetime | None) -> str:
    return "-" if dt is None else dt.strftime("%Y-%m-%d %H:%M")


def _table(headers: list[str], rows: list[list[str]], empty_msg: str) -> str:
    if not rows:
        return f'<p class="empty">{escape(empty_msg)}</p>'
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def build_report(session: Session, limit: int = 20) -> str:
    """Pure string builder — testable without a filesystem. Cells are pre-escaped
    here; _table escapes only headers (rows may carry our own <span> verdicts)."""
    n_datasets = session.execute(select(func.count()).select_from(Dataset)).scalar_one()
    n_runs = session.execute(select(func.count()).select_from(Run)).scalar_one()
    n_pending = session.execute(
        select(func.count()).select_from(Candidate).where(Candidate.status == "pending")
    ).scalar_one()

    ds_rows: list[list[str]] = []
    latest_by_name: dict[str, Dataset] = {}
    for d in session.execute(select(Dataset).order_by(Dataset.name, Dataset.version)).scalars():
        latest_by_name[d.name] = d
    for name, d in sorted(latest_by_name.items()):
        ds_rows.append([escape(name), f"v{d.version}", escape(d.checksum[:12]), _fmt(d.created_at)])

    run_rows: list[list[str]] = []
    runs = session.execute(
        select(Run, Dataset).join(Dataset, Run.dataset_id == Dataset.id).order_by(Run.id.desc()).limit(limit)
    ).all()
    for run, dataset in runs:
        summary = json.loads(run.summary_json) if run.summary_json else {}
        pass_rate = summary.get("pass_rate")
        errored = summary.get("errored", 0)
        pr_cell = "-" if pass_rate is None else (
            f'<span class="{"ok" if pass_rate == 1.0 and not errored else "bad"}">{pass_rate:.3f}</span>'
        )
        means = summary.get("means", {})
        means_cell = escape("  ".join(f"{k}={v:.3f}" for k, v in means.items())) or "-"
        run_rows.append([
            str(run.id),
            f"{escape(dataset.name)} v{dataset.version}",
            escape(run.task_name[:48]),
            pr_cell,
            str(errored),
            means_cell,
            _fmt(run.started_at),
        ])

    cal_rows: list[list[str]] = []
    for c in session.execute(select(JudgeCalibration).order_by(JudgeCalibration.id.desc()).limit(limit)).scalars():
        gate_cell = '<span class="ok">CAN GATE</span>' if c.can_gate else '<span class="bad">cannot gate</span>'
        cal_rows.append([
            str(c.id),
            escape(c.judge_name),
            str(c.n_labels),
            "-" if c.agreement_rate is None else f"{c.agreement_rate:.3f}",
            "-" if c.kappa is None else f"{c.kappa:.3f}",
            gate_cell,
            escape(c.reason[:80]),
        ])

    cand_rows: list[list[str]] = []
    for c in session.execute(
        select(Candidate).where(Candidate.status == "pending").order_by(Candidate.id.desc()).limit(limit)
    ).scalars():
        cand_rows.append([
            str(c.id),
            escape(c.source or "-"),
            escape(c.input_json[:60]),
            escape((c.output_json or "-")[:40]),
            escape(c.note[:40] or "-"),
        ])

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EvalOps Report</title>
<style>{_CSS}</style>
</head>
<body>
<main>
<h1>EvalOps report</h1>
<p class="sub">generated {generated} &middot; {n_datasets} dataset versions &middot; {n_runs} runs &middot; {n_pending} candidates awaiting review</p>

<h2>Datasets (latest versions)</h2>
{_table(["name", "latest", "checksum", "registered"], ds_rows, "no datasets registered yet")}

<h2>Recent runs</h2>
{_table(["run", "dataset", "task", "pass_rate", "errored", "means", "started"], run_rows, "no runs yet")}

<h2>Judge calibrations (latest decides gating power)</h2>
{_table(["id", "judge", "labels", "agreement", "kappa", "verdict", "reason"], cal_rows, "no calibrations yet - judges cannot gate")}

<h2>Candidate review queue (pending)</h2>
{_table(["id", "source", "input", "prod output", "note"], cand_rows, "queue empty - no mined candidates waiting")}
</main>
</body>
</html>
"""
