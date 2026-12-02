"""Phase 5 statistical honesty (walk 148): paired bootstrap comparison.
The rules under test: seeded = reproducible; thin pairs = None never a fake
verdict; errored cases excluded + reported; cross-version compare refused."""

import json

import pytest

from evalops.cli import main
from evalops.stats import bootstrap_diff_ci, pairwise

DATASET = {
    "name": "cmp",
    "cases": [{"key": f"c{i}", "input": f"in{i}", "expected": "ok"} for i in range(12)],
}


def test_bootstrap_is_seed_deterministic():
    diffs = [0.1, -0.2, 0.3, 0.0, 0.1, -0.1, 0.2, 0.05, -0.05, 0.15]
    a = bootstrap_diff_ci(diffs, resamples=500, seed=42)
    b = bootstrap_diff_ci(diffs, resamples=500, seed=42)
    c = bootstrap_diff_ci(diffs, resamples=500, seed=7)
    assert a == b
    assert a != c  # different seed resamples differently


def test_constant_improvement_is_significant():
    report = pairwise([0.0] * 12, [1.0] * 12, seed=1)
    assert (report.ci_low, report.ci_high) == (1.0, 1.0)
    assert report.significant is True and report.diff == 1.0


def test_identical_runs_not_significant():
    report = pairwise([1.0] * 12, [1.0] * 12, seed=1)
    assert report.significant is False and report.diff == 0.0


def test_noise_around_zero_not_significant():
    a = [0.5, 0.6, 0.4, 0.5, 0.7, 0.3, 0.5, 0.6, 0.4, 0.5, 0.55, 0.45]
    b = [0.6, 0.5, 0.5, 0.4, 0.6, 0.4, 0.6, 0.5, 0.5, 0.4, 0.45, 0.55]  # shuffled-ish, no real shift
    report = pairwise(a, b, seed=3)
    assert report.significant is False
    assert report.ci_low <= 0.0 <= report.ci_high


def test_thin_pairs_verdict_is_none_never_faked():
    # a HUGE apparent effect on 3 cases still gets no verdict
    report = pairwise([0.0, 0.0, 0.0], [1.0, 1.0, 1.0], seed=1)
    assert report.significant is None
    with pytest.raises(ValueError, match="zero paired"):
        bootstrap_diff_ci([])
    with pytest.raises(ValueError, match="nothing to compare"):
        pairwise([], [])


def _write(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


def test_cli_compare_detects_real_regression(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'cmp.db'}"
    ds = _write(tmp_path, "ds.json", json.dumps(DATASET))
    good = _write(tmp_path, "good.py", "def t(i):\n    return 'ok'\n")
    bad = _write(tmp_path, "bad.py", "def t(i):\n    return 'ok' if i in ('in0','in1','in2') else 'broken'\n")

    assert main(["--db", db_url, "run", str(ds), "--task", f"{good}:t"]) == 0  # run 1
    assert main(["--db", db_url, "run", str(ds), "--task", f"{bad}:t"]) == 0   # run 2
    capsys.readouterr()

    rc = main(["--db", db_url, "compare", "1", "2", "--metric", "exact"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "A IS BETTER" in out
    assert "regressed:" in out and "c3" in out  # movers named
    assert "pairs=12" in out


def test_cli_compare_refuses_different_dataset_versions(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'ver.db'}"
    ds1 = _write(tmp_path, "d1.json", json.dumps(DATASET))
    v2 = dict(DATASET)
    v2["cases"] = DATASET["cases"] + [{"key": "extra", "input": "x", "expected": "ok"}]
    ds2 = _write(tmp_path, "d2.json", json.dumps(v2))
    task = _write(tmp_path, "t.py", "def t(i):\n    return 'ok'\n")

    main(["--db", db_url, "run", str(ds1), "--task", f"{task}:t"])
    main(["--db", db_url, "run", str(ds2), "--task", f"{task}:t"])
    capsys.readouterr()

    with pytest.raises(SystemExit, match="DIFFERENT dataset versions"):
        main(["--db", db_url, "compare", "1", "2"])


def test_cli_compare_excludes_errored_cases(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'err.db'}"
    ds = _write(tmp_path, "ds.json", json.dumps(DATASET))
    good = _write(tmp_path, "good.py", "def t(i):\n    return 'ok'\n")
    flaky = _write(tmp_path, "flaky.py",
                   "def t(i):\n    if i == 'in5':\n        raise RuntimeError('boom')\n    return 'ok'\n")
    main(["--db", db_url, "run", str(ds), "--task", f"{good}:t"])
    main(["--db", db_url, "run", str(ds), "--task", f"{flaky}:t"])
    capsys.readouterr()

    rc = main(["--db", db_url, "compare", "1", "2"])
    out = capsys.readouterr().out
    assert rc == 0 and "pairs=11" in out and "excluded=1" in out
