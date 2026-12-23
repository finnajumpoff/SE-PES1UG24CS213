# USDT/INR gap tracker

Logs public prices, simulates trades and reports. It never places orders and needs no keys.
Python 3.11+, no dependencies.

    python -m unittest discover tests
    python -m tracker collect                      # every 5 minutes until stopped
    python -m tracker quote sell 105.7 --min-inr 1000 --max-inr 50000
    python -m tracker calc --rate 92.85 --price 105.7
    python -m tracker trade --help                 # log a real route C trade
    python -m tracker compare                      # real trades against the model
    python -m tracker export trades.csv
    python -m tracker report
    python -m tracker live                         # D (main route) and C1 against P2P buyers right now

| Route | Meaning | Sell price from |
|---|---|---|
| A | exchange to exchange | order books |
| B | P2P buy, exchange sale | hand-entered buy quote, then order book |
| C1 | card on Bybit, P2P sale | hand-entered sell quote |
| C2 | card on Bybit, exchange sale | order books |
| D | exchange buy, P2P sale | hand-entered sell quote |

## Limitations
- `live` sees only the 20 best-priced buyers per search, so lower-priced ones are missed. It runs once per call. Binance restricts bots, so check its terms before putting it in a loop.
- `config.toml` marks unverified costs as ASSUMED. The report is only as good as those.
- The Bybit card quote is one observation, assumed to hold at every size and time.
- Coinbase has USDC/INR only, so that route assumes a USDT to USDC conversion.
- ZebPay does not document its depth units; the code guesses the smaller reading.
- USD/INR is a daily reference rate, not the card network's rate.
- P2P quotes are typed in by hand, so they say nothing about how long a gap lasted.
