"""Public, keyless price endpoints. Each returns (bids, asks, exchange_time|None)."""
import json
import urllib.request
from datetime import datetime

DEPTH = 50


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "price-logger/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _book(bids, asks):
    bids = sorted(((float(p), float(q)) for p, q in bids), reverse=True)[:DEPTH]
    asks = sorted((float(p), float(q)) for p, q in asks)[:DEPTH]
    if not bids or not asks:
        raise ValueError("empty order book")
    if bids[0][0] >= asks[0][0]:
        raise ValueError("crossed order book")
    return bids, asks


def coindcx():
    d = get("https://public.coindcx.com/market_data/orderbook?pair=I-USDT_INR")
    return *_book(d["bids"].items(), d["asks"].items()), d["timestamp"] / 1000


# ZebPay sends integer amounts with no documented unit. 1e-8 is a guess; it is also
# the pessimistic one, because it makes the book look thinner.
ZEBPAY_UNIT = 1e-8


def zebpay():
    d = get("https://www.zebapi.com/pro/v1/market/USDT-INR/book")
    side = lambda s: [(x["price"], x["amount"] * ZEBPAY_UNIT) for x in d[s]]
    return *_book(side("bids"), side("asks")), None


def wazirx():
    d = get("https://api.wazirx.com/sapi/v1/depth?symbol=usdtinr&limit=50")
    return *_book(d["bids"], d["asks"]), d["timestamp"] / 1000


def coinbase():
    d = get("https://api.exchange.coinbase.com/products/USDC-INR/book?level=2")
    side = lambda s: [x[:2] for x in d[s]]
    ts = d.get("time")
    ts = datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() if ts else None
    return *_book(side("bids"), side("asks")), ts


BOOKS = {"coindcx": coindcx, "zebpay": zebpay, "wazirx": wazirx, "coinbase": coinbase}


def usdinr():
    """Daily reference rate, not a live one."""
    d = get("https://api.frankfurter.dev/v1/latest?base=USD&symbols=INR")
    return d["rates"]["INR"], d["date"]
