import re

from hypothesis import given, settings, strategies as st
from loan_eligibility import parse_income, monthly_emi, pan_category, CATEGORIES

# Some generated inputs are large; don't let Hypothesis' per-example deadline
# turn a slow-but-correct example into a flaky failure.
settings.register_profile("lab7", deadline=None, max_examples=200)
settings.load_profile("lab7")

PAN_PATTERN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")


def no_crash(func, value):
    """Call func(value); fail the test if it raises anything at all."""
    try:
        return func(value)
    except Exception as e:  # noqa: BLE001 - catching everything is the point of the test
        shown = repr(value) if len(repr(value)) <= 60 else repr(value)[:57] + "..."
        assert False, f"{func.__name__}({shown}) crashed with: {type(e).__name__}: {str(e)[:90]}"


# ---------------------------------------------------------------------------
# 1. Starter tests from the template: completely random text (or None) must
#    never crash any of the three functions.
# ---------------------------------------------------------------------------

@given(st.text() | st.none())
def test_parse_income_no_crash(s):
    no_crash(parse_income, s)


@given(st.text() | st.none())
def test_monthly_emi_no_crash(s):
    no_crash(monthly_emi, s)


@given(st.text() | st.none())
def test_pan_category_no_crash(s):
    no_crash(pan_category, s)


# ---------------------------------------------------------------------------
# 2. parse_income - more edge cases
# ---------------------------------------------------------------------------

# Things a caller might pass instead of a string.
non_strings = (
    st.integers() | st.floats() | st.booleans() | st.binary()
    | st.lists(st.integers(), max_size=3) | st.dictionaries(st.text(), st.integers(), max_size=2)
)


@given(non_strings)
def test_parse_income_non_string_no_crash(value):
    no_crash(parse_income, value)


@given(st.text(alphabet="0123456789,- .", max_size=6000))
def test_parse_income_numeric_looking_text(s):
    # Digit/comma/sign soup, including strings far longer than int() accepts.
    result = no_crash(parse_income, s)
    assert result is None or (isinstance(result, int) and result >= 0)


@given(st.integers(min_value=4301, max_value=6000))
def test_parse_income_huge_number_no_crash(k):
    # Python refuses int() on strings over 4300 digits (DoS protection).
    no_crash(parse_income, "9" * k)


@given(st.integers(min_value=0, max_value=10**12))
def test_parse_income_round_trip(n):
    # Any valid income written with thousands separators parses back exactly.
    assert parse_income(f"{n:,}") == n
    assert parse_income(str(n)) == n


@given(st.integers(max_value=-1))
def test_parse_income_rejects_negative(n):
    # A monthly income cannot be negative.
    assert no_crash(parse_income, str(n)) is None


# ---------------------------------------------------------------------------
# 3. monthly_emi - more edge cases
# ---------------------------------------------------------------------------

@given(non_strings)
def test_monthly_emi_non_string_no_crash(value):
    no_crash(monthly_emi, value)


@given(st.tuples(st.integers(), st.integers(), st.integers()))
def test_monthly_emi_any_three_integers(t):
    # Well-formed "p,r,y" strings with ANY integers: zero rate, zero/negative
    # years, huge years (overflow), negative principal, etc.
    result = no_crash(monthly_emi, ",".join(map(str, t)))
    assert result is None or result > 0


@given(st.lists(st.integers(min_value=0, max_value=10**6), max_size=6))
def test_monthly_emi_wrong_number_of_fields(parts):
    no_crash(monthly_emi, ",".join(map(str, parts)))


@given(
    principal=st.integers(min_value=1_000, max_value=10**9),
    rate=st.decimals(min_value=0, max_value=30, places=2),
    years=st.integers(min_value=1, max_value=30),
)
def test_monthly_emi_valid_loans(principal, rate, years):
    # Realistic loans (rates such as 8.75 % included) must give a sensible EMI.
    emi = no_crash(monthly_emi, f"{principal},{rate},{years}")
    assert emi is not None, "valid loan details were rejected"
    months = years * 12
    assert emi > 0
    # Total repaid can never be less than the amount borrowed (allow rounding).
    assert emi * months >= principal - months * 0.01


@given(
    principal=st.integers(min_value=1, max_value=10**9),
    years=st.integers(min_value=1, max_value=30),
)
def test_monthly_emi_zero_interest(principal, years):
    # A 0 % loan is just the principal split evenly across the months.
    assert monthly_emi(f"{principal},0,{years}") == round(principal / (years * 12), 2)


# ---------------------------------------------------------------------------
# 4. pan_category - more edge cases
# ---------------------------------------------------------------------------

@given(non_strings)
def test_pan_category_non_string_no_crash(value):
    no_crash(pan_category, value)


@given(st.from_regex(PAN_PATTERN, fullmatch=True))
def test_pan_category_any_well_formed_pan(pan):
    # Every correctly formatted PAN must be handled, whatever its 4th letter.
    result = no_crash(pan_category, pan)
    assert result is None or result in CATEGORIES.values()


@given(
    st.from_regex(r"[A-Z]{3}", fullmatch=True),
    st.sampled_from(sorted(CATEGORIES)),
    st.from_regex(r"[A-Z][0-9]{4}[A-Z]", fullmatch=True),
    st.booleans(),
)
def test_pan_category_known_categories(head, cat, tail, lower):
    pan = head + cat + tail
    if lower:
        pan = pan.lower()
    assert pan_category(pan) == CATEGORIES[cat]


@given(st.text(max_size=20))
def test_pan_category_rejects_malformed(s):
    # Anything that is not a 10-character PAN must not be given a category.
    if not PAN_PATTERN.fullmatch(s.strip().upper()) or not s.isascii():
        assert no_crash(pan_category, s) is None
