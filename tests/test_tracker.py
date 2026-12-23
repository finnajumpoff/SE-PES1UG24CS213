import json
import tomllib
import unittest
from pathlib import Path

from tracker import db
from tracker.costs import break_even_price, card_cost, fill, min_usd, settle, units_for_inr
from tracker.report import streaks
from tracker.simulate import simulate

T = dict(tax_rate=0.312, gst=0.18)
COST = card_cost(30, 92.71, 0.02, 0.18)
P = 2980 / 28.2


def c1(lost, price=P):
    return settle(COST, COST, 28.2, lost, (28.2 - lost) * price, 0, 0, tds=0.01, **T)


class Baseline(unittest.TestCase):
    def test_card_cost(self):
        self.assertAlmostEqual(COST, 2847, delta=1)
        self.assertAlmostEqual(COST / 28.2, 101, delta=0.1)

    def test_no_transfer_fee(self):
        self.assertAlmostEqual(c1(0).pre_tax, 133, delta=1)
        self.assertAlmostEqual(c1(0).net, 92, delta=1)

    def test_one_usdt_fee(self):
        self.assertAlmostEqual(c1(1).net, -13, delta=1)


class Costs(unittest.TestCase):
    def test_loss_gets_no_tax_credit(self):
        r = c1(0, 98)
        self.assertEqual(r.tax, 0)
        self.assertLess(r.net, 0)

    def test_break_even_nets_zero(self):
        for lost, fee, w in ((0, 0, 0), (1, 0.005, 15)):
            p = break_even_price(COST, 28.2, lost, fee, w, **T)
            r = settle(COST, COST, 28.2, lost, (28.2 - lost) * p, fee, w, tds=0.01, **T)
            self.assertAlmostEqual(r.net, 0, places=6)

    def test_min_size_nets_zero(self):
        c, u = COST / 30, 28.2 / 30
        usd = min_usd(c, u, P, 1, 0, 0, **T)
        r = settle(c * usd, c * usd, u * usd, 1, (u * usd - 1) * P, 0, 0, tds=0.01, **T)
        self.assertAlmostEqual(r.net, 0, places=6)

    def test_min_size_never(self):
        self.assertIsNone(min_usd(COST / 30, 28.2 / 30, 98, 1, 0.005, 0, **T))

    def test_fill_walks_the_book(self):
        self.assertEqual(fill([(100, 1), (90, 2)], 2), 190)
        self.assertIsNone(fill([(100, 1)], 2))
        self.assertAlmostEqual(units_for_inr([(100, 1), (200, 5)], 300), 2)


class Simulation(unittest.TestCase):
    def test_delay_uses_later_book_and_hole_ends_streak(self):
        cfg = tomllib.loads((Path(__file__).parent.parent / "config.toml").read_text())
        cfg["general"].update(sizes_usd=[100], transfer_delay_minutes=30)
        con = db.connect(":memory:")
        con.execute("INSERT INTO fx VALUES(0,90,'x')")
        for ts, bid in ((0, 200), (1800, 95)):   # rich bid is gone after the transfer
            for v in ("coindcx", "wazirx"):
                con.execute("INSERT INTO books VALUES(?,?,NULL,?,?)",
                            (ts, v, json.dumps([[bid, 1e6]]), json.dumps([[bid + 1, 1e6]])))
        a = [r for r in simulate(con, cfg) if r[0] == "A coindcx->wazirx"]
        self.assertEqual(len(a), 1)
        self.assertLess(a[0][3].net, 0)
        self.assertEqual(streaks([(0, 1), (300, 1), (9000, 1), (9300, 0)], 750), [5, 0])

    def test_route_d_buys_before_the_quote(self):
        cfg = tomllib.loads((Path(__file__).parent.parent / "config.toml").read_text())
        cfg["general"].update(sizes_usd=[100], transfer_delay_minutes=30)
        con = db.connect(":memory:")
        con.execute("INSERT INTO fx VALUES(0,90,'x')")
        for ts, ask in ((0, 100), (1800, 50)):   # the cheap ask came too late to use
            con.execute("INSERT INTO books VALUES(?,'coindcx',NULL,?,?)",
                        (ts, json.dumps([[ask - 1, 1e6]]), json.dumps([[ask, 1e6]])))
        con.execute("INSERT INTO quotes(ts,venue,side,price) VALUES(1800,'p2p','sell',110)")
        r = [x[3] for x in simulate(con, cfg) if x[0] == "D coindcx->p2p"][0]
        self.assertAlmostEqual(r.units_sold, 89)
        # 89*110=9790; paid 9053.1; tax 0.312*(9790-8900)=277.7
        self.assertAlmostEqual(r.net, 9790 - 9053.1 - 277.68, places=2)

    def test_p2p_only_uses_buyers_that_take_the_size(self):
        from tracker.p2p import usable
        p2p = dict(min_orders=100, min_finish=0.95, top_n=2)
        ad = lambda p, lo, hi, n, f: dict(price=p, min=lo, max=hi, orders=n, finish=f)
        ads = [ad(105, 240, 9000, 900, 1.0), ad(104, 1, 95, 3, 0.5), ad(103, 1, 95, 99, 1.0),
               ad(102, 1, 95, 100, 0.95)]
        prices = lambda *a: [x["price"] for x in usable(ads, *a)]
        self.assertEqual(prices(27.2, p2p, False), [104, 103])
        self.assertEqual(prices(27.2, p2p, True), [102])
        self.assertEqual(prices(100, p2p, True), [])

    def test_route_d_10000_rupees(self):
        """Rs 10,000 in, buy at 98.33, 1 USDT lost, sell at 104.8: about +290."""
        basis = 10000 / 1.0059
        u = basis / 98.33
        r = settle(10000, basis, u, 1, (u - 1) * 104.8, 0, 0, tds=0.01, **T)
        self.assertAlmostEqual(r.net, 290, delta=3)
        p = break_even_price(10000, u, 1, 0, 0, basis=basis, **T)
        self.assertAlmostEqual(p, 100.6, delta=0.1)
        self.assertAlmostEqual(settle(10000, basis, u, 1, (u - 1) * p, 0, 0, tds=0.01, **T).net, 0, places=6)


if __name__ == "__main__":
    unittest.main()
