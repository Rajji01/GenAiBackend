import pytest

from evalops.calibration import AgreementReport, agreement, can_gate


def test_perfect_agreement():
    r = agreement([True, False, True], [True, False, True])
    assert r.agreement_rate == 1.0 and r.kappa == 1.0 and r.fp == 0


def test_known_kappa_value():
    # 2x2: tp=20 tn=15 fp=5 fn=10 -> po=0.7, pe=0.5, kappa=0.4
    judge = [True] * 20 + [False] * 15 + [True] * 5 + [False] * 10
    human = [True] * 20 + [False] * 15 + [False] * 5 + [True] * 10
    r = agreement(judge, human)
    assert r.agreement_rate == 0.7
    assert r.kappa == pytest.approx(0.4)


def test_degenerate_distribution_kappa_is_none_not_fake():
    # both always-pass: po=1.0 but pe=1.0 -> kappa undefined, must be None
    r = agreement([True, True, True], [True, True, True])
    assert r.agreement_rate == 1.0 and r.kappa is None


def test_length_mismatch_and_empty_raise():
    with pytest.raises(ValueError, match="differ in length"):
        agreement([True], [True, False])
    with pytest.raises(ValueError, match="zero labels"):
        agreement([], [])


def test_can_gate_refuses_too_few_labels():
    r = agreement([True] * 5, [True] * 4 + [False])
    allowed, reason = can_gate(r)
    assert not allowed and "only 5 labeled" in reason


def test_can_gate_refuses_low_agreement_and_names_fp():
    judge = [True] * 30
    human = [True] * 20 + [False] * 10  # judge approves everything humans rejected
    allowed, reason = can_gate(agreement(judge, human))
    assert not allowed and "fp=10" in reason


def test_can_gate_allows_calibrated_judge():
    judge = [True] * 25 + [False] * 5
    human = [True] * 24 + [False] + [False] * 4 + [True]
    r = agreement(judge, human)
    allowed, reason = can_gate(r)
    assert allowed and "calibrated" in reason
