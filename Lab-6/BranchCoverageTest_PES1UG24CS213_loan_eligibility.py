"""Lab 6 - branch coverage tests for loan_eligibility.py.

Goal: every decision takes both its True and its False branch. On top of
the code-coverage tests this adds the missing False branches in
interest_rate (salaried applicant, no collateral) and tests each decision
at its exact boundary, where off-by-one bugs (> vs >=) hide.

coverage.py measures branches per `if` line, not per condition, so
`score < 300 or score > 900` would count as fully covered without ever
testing the `> 900` half. Both halves of each `or` are tested anyway.
"""
import pytest
from loan_eligibility import credit_band, is_eligible, interest_rate


# ---------- credit_band ----------

@pytest.mark.parametrize("score", [299, 901, 0, -50, 1000])
def test_invalid_scores_raise(score):
    """True branch of line 5, via both halves of the `or`."""
    with pytest.raises(ValueError):
        credit_band(score)


@pytest.mark.parametrize("score, band", [
    (300, "poor"),        # lowest valid score (line 5 False branch)
    (549, "poor"),
    (550, "fair"),        # boundary of `>= 550`
    (649, "fair"),
    (650, "good"),        # boundary of `>= 650`
    (749, "good"),
    (750, "excellent"),   # boundary of `>= 750`
    (900, "excellent"),   # highest valid score
])
def test_band_boundaries(score, band):
    assert credit_band(score) == band


# ---------- is_eligible ----------

def test_unknown_employment_raises():
    with pytest.raises(ValueError):
        is_eligible(30, 50000, "student", 800)


@pytest.mark.parametrize("age, expected", [
    (20, False),   # `age < 21` half
    (21, True),    # youngest accepted
    (60, True),    # oldest accepted
    (61, False),   # `age > 60` half
])
def test_age_limits(age, expected):
    assert is_eligible(age, 50000, "salaried", 800) is expected


@pytest.mark.parametrize("employment, income, expected", [
    ("salaried", 24999, False),
    ("salaried", 25000, True),         # exactly the minimum passes
    ("self_employed", 39999, False),
    ("self_employed", 40000, True),
])
def test_income_minimum_per_employment(employment, income, expected):
    assert is_eligible(30, income, employment, 800) is expected


@pytest.mark.parametrize("score, expected", [
    (549, False),  # poor -> rejected
    (550, True),   # fair is enough
])
def test_credit_requirement(score, expected):
    assert is_eligible(30, 50000, "salaried", score) is expected


def test_all_checks_pass():
    assert is_eligible(35, 100000, "self_employed", 780) is True


# ---------- interest_rate ----------
# 3 base rates x 2 employment types x 2 collateral options = all 12 paths.

@pytest.mark.parametrize("score, base", [
    (800, 8),    # excellent
    (700, 10),   # good
    (600, 13),   # fair  -> else branch
    (400, 13),   # poor  -> else branch too
])
@pytest.mark.parametrize("employment, employment_adj", [
    ("salaried", 0),        # line 36 False branch (missing before)
    ("self_employed", 1),
])
@pytest.mark.parametrize("has_collateral, collateral_adj", [
    (False, 0),             # line 38 False branch (missing before)
    (True, -2),
])
def test_interest_rate_all_combinations(score, base, employment, employment_adj,
                                        has_collateral, collateral_adj):
    expected = base + employment_adj + collateral_adj
    assert interest_rate(score, employment, has_collateral) == expected


def test_interest_rate_rejects_invalid_score():
    with pytest.raises(ValueError):
        interest_rate(950, "salaried", False)
