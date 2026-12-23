"""One-shot D (main) and C1 check against live Binance P2P ads.

Uses the keyless endpoints Binance documents for agents in binance-skills-hub.
Binance's terms restrict bots "except as expressly permitted" and nothing found
clearly covers continuous polling, so this runs on demand and has no loop."""
import time
from concurrent.futures import ThreadPoolExecutor

from . import sources
from .costs import break_even_price, units_for_inr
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


def usable(ads, units, p2p, trusted):
    """Best-priced ads that take `units`, at most top_n."""
    return [a for a in ads if a["min"] <= units <= a["max"] and
            (not trusted or (a["orders"] >= p2p["min_orders"] and a["finish"] >= p2p["min_finish"]))
            ][:p2p["top_n"]]


def legs(cfg, asks, rate):
    """(route, size label, cash, units bought, units lost, tax basis). D first."""
    c, v = cfg["card"], cfg["venues"]["coindcx"]
    for inr in cfg["p2p"]["amounts_inr"]:       # the amount includes the trading fee
        basis = inr / (1 + v["fee"] * (1 + cfg["tax"]["gst"]))
        units = units_for_inr(asks, basis)
        if units:
            yield "D", f"Rs {inr}", inr, units, v["withdraw_units"], basis
    for usd in cfg["general"]["sizes_usd"]:
        cash, units = buy_card(cfg, usd, rate, c["markup"])
        yield "C1", f"${usd}", cash, units, c["withdraw_units"], cash


def evaluate(cfg, ads, asks, rate):
    """Rows of (route, size, break-even price, buyer kind, ads used, price, Result|None)."""
    t, out = cfg["tax"], []
    for route, size, cash, units, lost, basis in legs(cfg, asks, rate):
        if units <= lost:
            continue
        be = break_even_price(cash, units, lost, 0, 0, t["rate"], t["gst"], basis)
        loose = usable(ads, units - lost, cfg["p2p"], False)
        kinds = (("best", loose[:1]), ("avg any", loose),
                 ("avg trusted", usable(ads, units - lost, cfg["p2p"], True)))
        for kind, found in kinds:
            price = sum(a["price"] for a in found) / len(found) if found else None
            q = dict(price=price, min_inr=None, max_inr=None)
            out.append((route, size, be, kind, found, price,
                        sell_on_quote(cfg, q, cash, units, lost, basis) if found else None))
    return out


def live(con, cfg):
    with ThreadPoolExecutor(3) as pool:
        ads, book, fx = [f.result() for f in (pool.submit(fetch_ads, cfg["p2p"]["methods"]),
                                              pool.submit(sources.coindcx), pool.submit(sources.usdinr))]
    ts = time.time()
    print(f"USD/INR {fx[0]} ({fx[1]}), CoinDCX ask {book[1][0][0]}, {len(ads)} P2P buyers seen")
    print(f"{'route':6}{'size':10}{'needs':>8}  {'buyer':13}{'ads':>4}{'price':>9}{'net Rs':>8}")
    for route, size, be, kind, found, price, r in evaluate(cfg, ads, book[1], fx[0]):
        con.execute("INSERT INTO checks VALUES(?,?,?,?,?,?,?)",
                    (ts, route, size, kind, len(found), price, r and r.net))
        print(f"{route:6}{size:10}{be:>8.2f}  {kind:13}" + (f"{len(found):>4}{price:>9.2f}{r.net:>8.0f}"
              if found else "  none among the buyers seen"))
        if kind == "best" and found:
            a = found[0]
            print(f"{'':26}{','.join(a['methods'])}; {a['orders']} orders this month, {a['finish']:.1%} completed")
    con.commit()
    print("\nAll checks so far:")
    for r in con.execute("SELECT route,size,buyer,COUNT(*) n,SUM(net>0) w,AVG(net) a FROM checks "
                         "GROUP BY 1,2,3 ORDER BY 1 DESC,MIN(rowid)"):
        print(f"{r['route']:6}{r['size']:10}{r['buyer']:13}profitable {r['w'] or 0}/{r['n']}, average "
              + ("-" if r["a"] is None else f"{r['a']:+.0f}"))
    print("\nD assumes both prices hold during the transfer and that CoinDCX lets you withdraw.")
