import pytest

from evalops.metrics import SCORERS, contains, exact, icontains, regex


def test_exact_pass_and_fail():
    assert exact("food", "food").passed
    s = exact("food", "transport")
    assert not s.passed and s.value == 0.0 and "expected" in s.reason


def test_exact_on_dict_output_uses_canonical_json():
    assert exact({"b": 1, "a": 2}, '{"a": 2, "b": 1}').passed


def test_contains_is_case_sensitive_icontains_is_not():
    assert not contains("Refund approved", "refund").passed
    assert icontains("Refund approved", "refund").passed


def test_regex_search():
    assert regex("order #4821 shipped", r"#\d+").passed
    assert not regex("no number here", r"#\d+").passed


def test_missing_expected_raises():
    with pytest.raises(ValueError, match="needs an 'expected'"):
        exact("anything", None)


def test_registry_names_frozen():
    assert set(SCORERS) == {"exact", "contains", "icontains", "regex"}
