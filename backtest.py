"""Replay the strategy on real Hyperliquid hourly candles.

Fetches the last 28 days for the seven listed perps, rebalances every 12h
with the same code the live bot uses, charges an assumed 4.5bp taker fee
(predicted.gg does not publish its fee schedule; account.fees_total is the
live source of truth), and reports daily returns + MPPM(gamma=10) for the
most recent 7 and 14 days.
"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import BAND, COINS, mppm_gamma10, target_weights

FEE = 0.00045


def fetch():
    now = int(time.time() * 1000)
    data = {}
    for coin in COINS:
        body = json.dumps({"type": "candleSnapshot",
                           "req": {"coin": coin, "interval": "1h",
                                   "startTime": now - 28 * 86400_000, "endTime": now}}).encode()
        req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body,
                                     headers={"Content-Type": "application/json"})
        candles = json.load(urllib.request.urlopen(req, timeout=30))
        data[coin] = {int(c["t"]): float(c["c"]) for c in candles}
    ts = sorted(set.intersection(*[set(v) for v in data.values()]))
    return ts, {c: [data[c][t] for t in ts] for c in COINS}


def main():
    ts, prices = fetch()
    eq, pos, daily, fills, turnover = 1.0, {c: 0.0 for c in COINS}, {}, 0, 0.0
    for t in range(96, len(ts) - 1):
        if t % 12 == 0:
            closes = {c: prices[c][:t + 1] for c in COINS}
            w = target_weights(closes)
            for c in COINS:
                delta = w.get(c, 0.0) - pos[c]
                if abs(delta) > BAND:
                    eq -= abs(delta) * FEE
                    turnover += abs(delta)
                    fills += 1
                    pos[c] = w.get(c, 0.0)
        eq *= 1 + sum(pos[c] * (prices[c][t + 1] / prices[c][t] - 1) for c in COINS)
        daily[ts[t] // 86400000] = eq
    vals = list(daily.values())
    rets = [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals))]
    for label, rr in [("7d", rets[-7:]), ("14d", rets[-14:])]:
        total = 1.0
        for r in rr:
            total *= 1 + r
        print(label, "return %.4f%%" % ((total - 1) * 100),
              "MPPM10 %.3f" % mppm_gamma10(rr),
              "daily%", [round(r * 100, 3) for r in rr])
    print("fills", fills, "turnover(x equity)", round(turnover, 2), "final eq", round(eq, 4))


if __name__ == "__main__":
    main()
