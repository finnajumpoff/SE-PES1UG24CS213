"""Lab 6 - code (line) coverage tests for loan_eligibility.py.

Goal: execute every line of the module at least once. Each test targets
one line-producing outcome. These tests deliberately do NOT exercise every
branch: interest_rate is only called for self-employed applicants with
collateral, so the "salaried" and "no collateral" paths never run.
Line coverage still reports 100%, which is exactly the gap that
BranchCoverageTest_PES1UG24CS213_loan_eligibility.py closes.
"""
import pytest
from loan_eligibility import credit_band, is_eligible, interest_rate


# ---------- credit_band ----------

def test_invalid_score_raises():
    with pytest.raises(ValueError):
        credit_band(250)


def test_excellent_band():
    assert credit_band(800) == "excellent"


def test_good_band():
    assert credit_band(700) == "good"


def test_fair_band():
    assert credit_band(600) == "fair"


def test_poor_band():
    assert credit_band(500) == "poor"


# ---------- is_eligible ----------

def test_unknown_employment_raises():
    with pytest.raises(ValueError):
        is_eligible(30, 50000, "student", 800)


def test_rejected_for_age():
    assert is_eligible(18, 50000, "salaried", 800) is False


def test_rejected_for_low_income():
    assert is_eligible(30, 10000, "salaried", 800) is False


def test_rejected_for_poor_credit():
    assert is_eligible(30, 50000, "salaried", 500) is False


def test_eligible():
    assert is_eligible(30, 50000, "salaried", 800) is True


# ---------- interest_rate ----------

def test_rate_excellent_self_employed_with_collateral():
    assert interest_rate(800, "self_employed", True) == 7      # 8 + 1 - 2


def test_rate_good_self_employed_with_collateral():
    assert interest_rate(700, "self_employed", True) == 9      # 10 + 1 - 2


def test_rate_fair_self_employed_with_collateral():
    assert interest_rate(600, "self_employed", True) == 12     # 13 + 1 - 2
