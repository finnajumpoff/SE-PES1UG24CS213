import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS books(ts REAL, venue TEXT, exch_ts REAL, bids TEXT, asks TEXT);
CREATE INDEX IF NOT EXISTS books_i ON books(venue, ts);
CREATE TABLE IF NOT EXISTS fx(ts REAL, rate REAL, ref_date TEXT);
CREATE TABLE IF NOT EXISTS errors(ts REAL, source TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY, ts REAL, venue TEXT,
  side TEXT CHECK(side IN ('buy','sell')), price REAL, min_inr REAL, max_inr REAL, note TEXT);
CREATE TABLE IF NOT EXISTS checks(ts REAL, route TEXT, size TEXT, buyer TEXT, ads INTEGER, price REAL, net REAL);
CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, buy_date TEXT, sell_date TEXT,
  usd REAL, inr_charged REAL, usdt_received REAL, usdt_sold REAL, inr_received REAL,
  tds REAL, sell_venue TEXT, usd_inr REAL, note TEXT);
"""


def connect(path):
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con
