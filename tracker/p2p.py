"""One-shot C1 and D check against live Binance P2P ads.

Uses the keyless endpoints Binance documents for agents in binance-skills-hub.
Binance's terms restrict bots "except as expressly permitted" and nothing found
clearly covers continuous polling, so this runs on demand and has no loop."""
import time
from concurrent.futures import ThreadPoolExecutor

from . import sources
from .costs import units_for_inr
from .simulate import buy_card, sell_on_quote

BASE = "https://www.binance.com/bapi/c2c/v1/public/c2c/agent/ad-list"


def parse(d):
    if not d.get("success"):
        raise ValueError(f"Binance error {d.get('code')}: {d.get('message')}")
    # Limits come back in USDT, not rupees. Advertiser names are not kept.
    return {x["adNo"]: dict(price=float(x["price"]), min=float(x["minTransAmount"]),
                            max=min(float(x["maxTransAmount"]), float(x["tradableAmount"])),
                            methods=x["tradeMethods"], orders=x["advertiser"]["monthOrderCount"],
                            finish=float(x["advertiser"]["monthFinishRate"]))
            for x in d["data"]["items"]}


def fetch_ads(methods):
    ads = {}
    for m in [None, *methods]:
        ads.update(parse(sources.get(f"{BASE}?fiat=INR&asset=USDT&tradeType=SELL&limit=20"
                                     + (f"&tradeMethodIdentifiers={m}" if m else ""))))
        time.sleep(0.5)
    return sorted(ads.values(), key=lambda a: -a["price"])


def best(ads, units, p2p, trusted):
    for a in ads:
        ok = a["orders"] >= p2p["min_orders"] and a["finish"] >= p2p["min_finish"]
        if a["min"] <= units <= a["max"] and (ok or not trusted):
            return a


def evaluate(cfg, ads, asks, rate):
    """Rows of (route, usd, trusted, ad|None, Result|None)."""
    c, v, gst = cfg["card"], cfg["venues"]["coindcx"], cfg["tax"]["gst"]
    out = []
    for usd in cfg["general"]["sizes_usd"]:
        legs = []
        for name, m in (("C1 2% card", c["markup"]), ("C1 0% card", c["zero_markup"])):
            cash, units = buy_card(cfg, usd, rate, m)
            legs.append((name, cash, units, c["withdraw_units"], None))
        basis = usd * rate
        units = units_for_inr(asks, basis)
        if units:
            legs.append(("D coindcx", basis * (1 + v["fee"] * (1 + gst)), units, v["withdraw_units"], basis))
        for route, cash, units, lost, basis in legs:
            for trusted in (False, True):
                ad = best(ads, units - lost, cfg["p2p"], trusted)
                q = ad and dict(price=ad["price"], min_inr=None, max_inr=None)
                out.append((route, usd, trusted, ad,
                            sell_on_quote(cfg, q, cash, units, lost, basis) if ad else None))
    return out


def live(con, cfg):
    with ThreadPoolExecutor(3) as pool:
        ads, book, fx = [f.result() for f in (pool.submit(fetch_ads, cfg["p2p"]["methods"]),
                                              pool.submit(sources.coindcx), pool.submit(sources.usdinr))]
    rows, ts = evaluate(cfg, ads, book[1], fx[0]), time.time()
    print(f"USD/INR {fx[0]} ({fx[1]}), CoinDCX ask {book[1][0][0]}, {len(ads)} P2P buyers seen")
    print(f"{'route':12}{'USD':>6} {'buyer':8}{'price':>8}{'net Rs':>8}  payment / month orders / completion")
    for route, usd, trusted, ad, r in rows:
        who = "trusted" if trusted else "any"
        con.execute("INSERT INTO live VALUES(?,?,?,?,?,?)",
                    (ts, route, usd, who, ad and ad["price"], r and r.net))
        print(f"{route:12}{usd:>6} {who:8}" + ("  none among the buyers seen" if not ad else
              f"{ad['price']:>8.2f}{r.net:>8.0f}  {','.join(ad['methods'])} / {ad['orders']} / {ad['finish']:.0%}"))
    con.commit()
    print("\nAll checks so far:")
    for r in con.execute("SELECT route,usd,buyer,COUNT(*) n,SUM(net>0) w,AVG(net) a FROM live "
                         "GROUP BY 1,2,3 ORDER BY 1,2,3"):
        print(f"{r['route']:12}{r['usd']:>6} {r['buyer']:8} profitable {r['w'] or 0}/{r['n']}, average "
              + ("-" if r["a"] is None else f"{r['a']:+.0f}"))
    print("\nD assumes both prices hold during the transfer and that CoinDCX lets you withdraw.")
