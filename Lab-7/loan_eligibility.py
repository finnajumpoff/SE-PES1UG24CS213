"""Loan eligibility helpers, hardened against invalid input found by fuzzing.

Every public function returns None for input it cannot handle instead of
raising, so a bad value typed by a user can never crash the program.
"""
import math
import re

CATEGORIES = {"P": "Individual", "C": "Company", "H": "HUF", "F": "Firm"}

# Sanity limits. They also stop absurd inputs from reaching int()/float maths
# (int() refuses > 4300 digits, (1 + r) ** n overflows for very long terms).
MAX_INCOME_DIGITS = 15          # up to 999 trillion per month
MAX_PRINCIPAL = 10**12          # 1 lakh crore
MAX_RATE = 100                  # % per annum
MAX_YEARS = 50

# [0-9] rather than \d: \d also matches non-ASCII digits such as '٥'.
_INCOME_RE = re.compile(r"[0-9]+(?:,[0-9]+)*")            # 50000, 50,000, 1,00,000
_WHOLE_RE = re.compile(r"[0-9]{1,15}")
_RATE_RE = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,6})?")       # 10, 8.5, 7.25
_PAN_RE = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")              # e.g. ABCPE1234F


def parse_income(income):
    """Parse a monthly income such as '50,000'. Returns a non-negative int or None."""
    if not isinstance(income, str):
        return None
    income = income.strip()
    if not _INCOME_RE.fullmatch(income):
        return None             # empty, letters, signs, decimals, stray commas
    digits = income.replace(",", "")
    if len(digits) > MAX_INCOME_DIGITS:
        return None
    return int(digits)


def monthly_emi(details):
    """EMI for 'principal,rate,years' (rate = % per annum). Returns a float or None."""
    if not isinstance(details, str):
        return None
    parts = [part.strip() for part in details.split(",")]
    if len(parts) != 3:
        return None
    principal_s, rate_s, years_s = parts
    if not (_WHOLE_RE.fullmatch(principal_s) and _RATE_RE.fullmatch(rate_s)
            and _WHOLE_RE.fullmatch(years_s)):
        return None

    principal, rate, years = int(principal_s), float(rate_s), int(years_s)
    if not (0 < principal <= MAX_PRINCIPAL and 0 <= rate <= MAX_RATE
            and 0 < years <= MAX_YEARS):
        return None

    n = years * 12
    r = rate / 1200
    if r == 0:
        return round(principal / n, 2)          # 0 % loan: no division by zero
    # (1 + r) ** n - 1 computed without cancellation error for tiny rates.
    growth_minus_one = math.expm1(n * math.log1p(r))
    emi = principal * r * (growth_minus_one + 1) / growth_minus_one
    if not math.isfinite(emi):
        return None
    return round(emi, 2)


def pan_category(pan):
    """Holder category from a PAN such as 'ABCPE1234F'. Returns a str or None."""
    if not isinstance(pan, str):
        return None
    pan = pan.strip()
    # isascii() first: str.upper() turns some non-ASCII letters into ASCII ones
    # (e.g. 'ſ' -> 'S'), which would let them slip past the pattern.
    if not pan.isascii():
        return None
    pan = pan.upper()
    if not _PAN_RE.fullmatch(pan):
        return None
    return CATEGORIES.get(pan[3])   # None for categories not in the table (A, T, B, ...)


def main():
    print("==== Running parse_income ====")
    user_input = input("Enter monthly income (e.g. 50,000): ")
    result = parse_income(user_input)
    if result is None:
        print("Invalid income: enter a non-negative whole number, e.g. 50,000")
    else:
        print("Income:", result)

    print("\n==== Running monthly_emi ====")
    user_input = input("Enter principal,rate,years (e.g. 500000,10,5): ")
    result = monthly_emi(user_input)
    if result is None:
        print(f"Invalid loan details: use principal (1-{MAX_PRINCIPAL}), "
              f"rate % (0-{MAX_RATE}), years (1-{MAX_YEARS}), e.g. 500000,10,5")
    else:
        print("Monthly EMI:", result)

    print("\n==== Running pan_category ====")
    user_input = input("Enter a PAN number (e.g. ABCPE1234F): ")
    result = pan_category(user_input)
    if result is None:
        print("Invalid PAN or unsupported category: expected format ABCPE1234F "
              f"with 4th letter one of {', '.join(CATEGORIES)}")
    else:
        print("PAN Category:", result)


if __name__ == "__main__":
    main()
