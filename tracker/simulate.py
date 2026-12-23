"""Paper trades over logged books. Buy at time t, sell on the first snapshot
at least `transfer_delay_minutes` later."""
import json
from bisect import bisect_left

from .costs import card_cost, fill, settle, units_for_inr


class Data:
    def __init__(self, con, cfg):
        stale = cfg["general"]["stale_after_seconds"]
        self.books = {}
        for r in con.execute("SELECT * FROM books ORDER BY ts"):
            if r["exch_ts"] and r["ts"] - r["exch_ts"] > stale:
                continue
            self.books.setdefault(r["venue"], []).append(
                (r["ts"], json.loads(r["bids"]), json.loads(r["asks"])))
        self.fx = [(r["ts"], r["rate"]) for r in con.execute("SELECT * FROM fx ORDER BY ts")]
        self.quotes = [dict(r) for r in con.execute("SELECT * FROM quotes ORDER BY ts")]
        self.tol = 3 * cfg["general"]["interval_seconds"]

    def book_after(self, venue, ts):
        rows = self.books.get(venue, [])
        i = bisect_left(rows, ts - 1, key=lambda r: r[0])
        return rows[i] if i < len(rows) and rows[i][0] - ts <= self.tol else None

    def book_before(self, venue, ts):
        rows = self.books.get(venue, [])
        i = bisect_left(rows, ts + 1, key=lambda r: r[0]) - 1
        return rows[i] if i >= 0 and ts - rows[i][0] <= self.tol else None

    def rate_at(self, ts):
        past = [r for t, r in self.fx if t <= ts + 1]
        return past[-1] if past else (self.fx[0][1] if self.fx else None)


def _settle(cfg, *a, fee, inr_withdraw):
    t = cfg["tax"]
    return settle(*a, fee, inr_withdraw, t["rate"], t["gst"], t["tds"])


def buy_card(cfg, usd, rate, markup, asset="USDT"):
    c = cfg["card"]
    units = usd * c["quote_units"] / c["quote_usd"]
    if asset != "USDT":
        units *= 1 - c["convert_to_usdc"]
    return card_cost(usd, rate, markup, cfg["tax"]["gst"], c["network_rate_diff"]), units


def sell_on_book(cfg, venue, bids, cash, basis, units, lost):
    v = cfg["venues"][venue]
    if units <= lost:
        return None
    gross = fill(bids, units - lost)
    if gross is None:
        return None
    return _settle(cfg, cash, basis, units, lost, gross,
                   fee=v["fee"], inr_withdraw=v["inr_withdraw"])


def sell_on_quote(cfg, q, cash, units, lost, basis=None):
    gross = (units - lost) * q["price"]
    if units <= lost or (q["min_inr"] and gross < q["min_inr"]) or (q["max_inr"] and gross > q["max_inr"]):
        return None
    return _settle(cfg, cash, cash if basis is None else basis, units, lost, gross,
                   fee=0.0, inr_withdraw=0.0)


def simulate(con, cfg):
    """Yields (route, usd_size, ts, Result|None). None = could not be filled."""
    d = Data(con, cfg)
    delay = cfg["general"]["transfer_delay_minutes"] * 60
    card = cfg["card"]
    cards = {"2% card": card["markup"], "0% card": card["zero_markup"]}
    for usd in cfg["general"]["sizes_usd"]:
        for name, markup in cards.items():
            for venue, rows in d.books.items():
                for ts, bids, _ in rows:            # every snapshot is a possible sale
                    rate = d.rate_at(ts - delay)
                    if rate is None:
                        continue
                    cash, units = buy_card(cfg, usd, rate, markup, cfg["venues"][venue]["asset"])
                    yield (f"C2 {venue} ({name})", usd, ts,
                           sell_on_book(cfg, venue, bids, cash, cash, units, card["withdraw_units"]))
            for q in d.quotes:
                rate = d.rate_at(q["ts"])
                if q["side"] == "sell" and rate:
                    cash, units = buy_card(cfg, usd, rate, markup)
                    yield (f"C1 {q['venue']} ({name})", usd, q["ts"],
                           sell_on_quote(cfg, q, cash, units, card["withdraw_units"]))
        for q in d.quotes:                              # D: buy on exchange, sell on P2P
            if q["side"] != "sell":
                continue
            for a in d.books:
                va = cfg["venues"][a]
                early, rate = d.book_before(a, q["ts"] - delay), d.rate_at(q["ts"] - delay)
                if va["asset"] != "USDT" or not early or not rate:
                    continue
                basis = usd * rate
                units = units_for_inr(early[2], basis)
                yield (f"D {a}->{q['venue']}", usd, q["ts"], None if units is None else
                       sell_on_quote(cfg, q, basis * (1 + va["fee"] * (1 + cfg["tax"]["gst"])),
                                     units, va["withdraw_units"], basis))
        for a, rows in d.books.items():
            va = cfg["venues"][a]
            for b in d.books:
                if a == b or va["asset"] != cfg["venues"][b]["asset"]:
                    continue
                for ts, _, asks in rows:
                    later, rate = d.book_after(b, ts + delay), d.rate_at(ts)
                    if not later or not rate:
                        continue
                    basis = usd * rate
                    cash = basis * (1 + va["fee"] * (1 + cfg["tax"]["gst"]))
                    units = units_for_inr(asks, basis)
                    yield (f"A {a}->{b}", usd, ts, None if units is None else
                           sell_on_book(cfg, b, later[1], cash, basis, units, va["withdraw_units"]))
        for q in d.quotes:
            rate = d.rate_at(q["ts"])
            if q["side"] != "buy" or not rate:
                continue
            cash = usd * rate
            fits = not ((q["min_inr"] and cash < q["min_inr"]) or (q["max_inr"] and cash > q["max_inr"]))
            for b in d.books:
                later = d.book_after(b, q["ts"] + delay)
                if later and cfg["venues"][b]["asset"] == "USDT":
                    yield (f"B {q['venue']}->{b}", usd, q["ts"], None if not fits else
                           sell_on_book(cfg, b, later[1], cash, cash, cash / q["price"], card["withdraw_units"]))
