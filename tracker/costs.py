"""Pure cost arithmetic. No I/O. Percentages are fractions (0.02 = 2%)."""
from dataclasses import dataclass


@dataclass
class Result:
    cash_out: float        # rupees paid
    units_sold: float
    gross_sale: float
    pre_tax: float
    tax: float
    net: float
    tds_locked: float


def fill(levels, units):
    """Rupees for trading `units` through [(price, units), ...], best first.
    None if the book is too thin."""
    left, value = units, 0.0
    for price, avail in levels:
        take = min(left, avail)
        value += take * price
        left -= take
        if left <= 1e-9:
            return value
    return None


def units_for_inr(asks, inr):
    """Units that `inr` buys through the asks. None if the book is too thin."""
    left, units = inr, 0.0
    for price, avail in asks:
        spend = min(left, price * avail)
        units += spend / price
        left -= spend
        if left <= 1e-6:
            return units
    return None


def card_cost(usd, rate, markup, gst, rate_diff=0.0):
    return usd * rate * (1 + rate_diff) * (1 + markup * (1 + gst))


def settle(cash_out, basis, units_bought, units_lost, gross_sale,
           fee, inr_withdraw, tax_rate, gst, tds):
    """Tax rule: only the purchase cost of the units actually sold is deductible.
    Fees and units lost to transfer are not. Losses get no tax credit."""
    sold = units_bought - units_lost
    received = gross_sale * (1 - fee * (1 + gst)) - inr_withdraw
    tax = max(0.0, gross_sale - basis * sold / units_bought) * tax_rate
    pre = received - cash_out
    return Result(cash_out, sold, gross_sale, pre, tax, pre - tax, gross_sale * tds)


def break_even_price(cash_out, units_bought, units_lost, fee, inr_withdraw,
                     tax_rate, gst, basis=None):
    """Sell price at which the after-tax result is zero. Basis defaults to cash_out."""
    sold = units_bought - units_lost
    if sold <= 0:
        return None
    basis = (cash_out if basis is None else basis) * sold / units_bought
    gross = ((cash_out + inr_withdraw - tax_rate * basis)
             / (1 - fee * (1 + gst) - tax_rate))
    return gross / sold


def min_usd(cost_per_usd, units_per_usd, price, units_lost, fee,
            inr_withdraw, tax_rate, gst):
    """Smallest USD size that covers fixed fees, or None if no size ever does."""
    keep = price * (1 - fee * (1 + gst))
    taxed = tax_rate * max(0.0, price - cost_per_usd / units_per_usd)
    slope = units_per_usd * (keep - taxed) - cost_per_usd
    fixed = units_lost * (keep - taxed) + inr_withdraw
    return fixed / slope if slope > 1e-12 else None
