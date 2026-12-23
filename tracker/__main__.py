import argparse
import csv
import time
import tomllib
from pathlib import Path

from . import collector, db
from .costs import break_even_price, min_usd, settle
from .p2p import live
from .report import render, summarise
from .simulate import buy_card, simulate

ROOT = Path(__file__).resolve().parent.parent
TRADE = ["buy_date", "sell_date", "usd", "inr_charged", "usdt_received", "usdt_sold",
         "inr_received", "tds", "sell_venue", "usd_inr", "note"]


def calc(cfg, a):
    t, c = cfg["tax"], cfg["card"]
    lost = c["withdraw_units"] if a.withdraw_units is None else a.withdraw_units
    for name, m in (("2% card", c["markup"]), ("0% card", c["zero_markup"])):
        cash, units = buy_card(cfg, a.usd, a.rate, m)
        r = settle(cash, cash, units, lost, (units - lost) * a.price, a.fee, a.inr_withdraw,
                   t["rate"], t["gst"], t["tds"])
        be = break_even_price(cash, units, lost, a.fee, a.inr_withdraw, t["rate"], t["gst"])
        size = min_usd(cash / a.usd, units / a.usd, a.price, lost, a.fee, a.inr_withdraw, t["rate"], t["gst"])
        print(f"{name}: cost Rs {cash:.0f}, pre-tax {r.pre_tax:+.0f}, tax {r.tax:.0f}, net {r.net:+.0f}, "
              f"TDS locked {r.tds_locked:.0f} | break-even Rs {be:.2f} | min size "
              + ("never" if size is None else f"${size:.0f}"))


def compare(con, cfg):
    t = cfg["tax"]
    for r in con.execute("SELECT * FROM trades ORDER BY id"):
        model, units = buy_card(cfg, r["usd"], r["usd_inr"], cfg["card"]["markup"])
        cash_net = r["inr_received"] + (r["tds"] or 0) - r["inr_charged"]
        gross = r["inr_received"] + (r["tds"] or 0)
        tax = max(0, gross - r["inr_charged"] * r["usdt_sold"] / r["usdt_received"]) * t["rate"]
        print(f"#{r['id']} charged Rs {r['inr_charged']:.0f} (model {model:.0f}), "
              f"USDT {r['usdt_received']:.2f} (model {units:.2f}), lost in transfer "
              f"{r['usdt_received'] - r['usdt_sold']:.2f}, net after est. tax Rs {cash_net - tax:+.0f}")


def main():
    p = argparse.ArgumentParser(prog="tracker", description="Logs prices and simulates. Never trades.")
    p.add_argument("--db", default=str(ROOT / "data" / "prices.sqlite"))
    s = p.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("collect"); x.add_argument("--once", action="store_true"); x.add_argument("--minutes", type=float)
    x = s.add_parser("quote", help="log a P2P price by hand")
    x.add_argument("side", choices=["buy", "sell"], help="what YOU would do")
    x.add_argument("price", type=float); x.add_argument("--venue", default="binance-p2p")
    x.add_argument("--min-inr", type=float); x.add_argument("--max-inr", type=float); x.add_argument("--note")
    x = s.add_parser("trade", help="log a real route C trade")
    for f in TRADE:
        num = f not in ("buy_date", "sell_date", "sell_venue", "note")
        x.add_argument("--" + f.replace("_", "-"), type=float if num else str, required=f not in ("tds", "note"))
    s.add_parser("compare")
    x = s.add_parser("export"); x.add_argument("file")
    s.add_parser("report")
    s.add_parser("live", help="check C1 and D against Binance P2P buyers right now")
    x = s.add_parser("calc", help="route C what-if")
    x.add_argument("--usd", type=float, default=30); x.add_argument("--rate", type=float, required=True)
    x.add_argument("--price", type=float, required=True); x.add_argument("--fee", type=float, default=0)
    x.add_argument("--inr-withdraw", type=float, default=0); x.add_argument("--withdraw-units", type=float)
    a = p.parse_args()
    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    if a.cmd == "calc":
        return calc(cfg, a)
    con = db.connect(a.db)
    interval = cfg["general"]["interval_seconds"]
    if a.cmd == "collect":
        collector.run(con, interval, 0.001 if a.once else a.minutes)
    elif a.cmd == "quote":
        con.execute("INSERT INTO quotes(ts,venue,side,price,min_inr,max_inr,note) VALUES(?,?,?,?,?,?,?)",
                    (time.time(), a.venue, a.side, a.price, a.min_inr, a.max_inr, a.note))
        con.commit()
    elif a.cmd == "trade":
        con.execute(f"INSERT INTO trades({','.join(TRADE)}) VALUES({','.join('?' * len(TRADE))})",
                    [getattr(a, f) for f in TRADE])
        con.commit()
    elif a.cmd == "compare":
        compare(con, cfg)
    elif a.cmd == "export":
        with open(a.file, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["id", *TRADE])
            w.writerows(tuple(r) for r in con.execute(f"SELECT id,{','.join(TRADE)} FROM trades ORDER BY id"))
    elif a.cmd == "live":
        live(con, cfg)
    elif a.cmd == "report":
        print(render(summarise(simulate(con, cfg), interval)))


if __name__ == "__main__":
    main()
