"""Live bot for Yuerta Steady Perps (runs outside the sandbox).

Usage:
  CT_API_KEY=... COMMIT8=<submitted commit8> python3 bot.py --live
  CT_API_KEY=... COMMIT8=... python3 bot.py --live --flatten
  python3 bot.py            # dry run: print targets, place nothing

Every race order is tagged client_order_id=mf1.<commit8>.<n> with a
monotonic counter persisted in BOT_STATE (default ~/.yuerta-perps-state.json).
Only crypto perpetuals (asset_class=crypto, <BASE>-PERP.HYPERLIQUID) are
ever ordered. The API key is read from the environment, never committed.
"""
import argparse
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import COINS, SYMBOLS, derisk_factor, orders_needed, target_weights

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
HL = "https://api.hyperliquid.xyz/info"
DEADLINE = 1798938480  # 2027-01-02T23:48:00Z


def http_json(url, body=None, key=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    if key:
        req.add_header("Authorization", "Bearer " + key)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_closes():
    now = int(time.time() * 1000)
    closes, prices = {}, {}
    for coin in COINS:
        body = {"type": "candleSnapshot",
                "req": {"coin": coin, "interval": "1h",
                        "startTime": now - 96 * 3600_000, "endTime": now}}
        candles = http_json(HL, body)
        closes[coin] = [float(c["c"]) for c in candles]
        prices[coin] = closes[coin][-1]
    return closes, prices


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {"counter": 0, "start_equity": None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--flatten", action="store_true")
    args = ap.parse_args()

    key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("COMMIT8", "")
    state_path = os.environ.get("BOT_STATE", os.path.expanduser("~/.yuerta-perps-state.json"))
    state = load_state(state_path)

    closes, prices = fetch_closes()
    weights = target_weights(closes)
    print("prices", {c: prices[c] for c in COINS})
    print("target weights", {c: round(weights.get(c, 0.0), 4) for c in COINS})
    if not weights:
        print("no signal (insufficient data); doing nothing")
        return 0
    if not args.live:
        print("dry run; pass --live with CT_API_KEY and COMMIT8 to trade")
        return 0
    if not key or len(commit8) != 8:
        print("CT_API_KEY and 8-char COMMIT8 required for --live")
        return 2

    account = http_json(API + "/v1/account", key=key)
    equity = float(account["equity"])
    if state["start_equity"] is None:
        state["start_equity"] = equity
    positions = http_json(API + "/v1/positions", key=key).get("items", [])
    pos_usd, pos_qty = {}, {}
    for p in positions:
        coin = p["symbol"].split("-")[0]
        qty = float(p["qty"])
        pos_qty[coin] = qty
        pos_usd[coin] = qty * prices.get(coin, 0.0)
    print("equity", equity, "positions_usd", {k: round(v, 2) for k, v in pos_usd.items()})

    flatten = args.flatten or time.time() > DEADLINE - 12 * 3600
    factor = 0.0 if flatten else derisk_factor(equity, state["start_equity"])
    if factor == 0.0:
        weights = {}
    elif factor != 1.0:
        weights = {c: w * factor for c, w in weights.items()}
    print("flatten", flatten, "derisk factor", factor)

    # When flattening / derisked to zero, close exact held quantities.
    plan = []
    if factor == 0.0:
        for coin, qty in pos_qty.items():
            if qty != 0:
                plan.append((coin, -qty * prices[coin], abs(qty)))
    else:
        for coin, delta_usd in orders_needed(weights, pos_usd, equity, prices):
            # One order may open/add at most 25% of equity; our caps keep
            # every order far below that, but clamp defensively anyway.
            delta_usd = max(-0.20 * equity, min(0.20 * equity, delta_usd))
            plan.append((coin, delta_usd, abs(delta_usd) / prices[coin]))

    for coin, delta_usd, qty in plan:
        state["counter"] += 1
        order = {
            "client_order_id": "mf1.%s.%d" % (commit8, state["counter"]),
            "symbol": SYMBOLS[coin],
            "asset_class": "crypto",
            "side": "buy" if delta_usd > 0 else "sell",
            "qty": ("%.8f" % qty).rstrip("0").rstrip("."),
            "type": "market",
            "time_in_force": "gtc",
        }
        try:
            resp = http_json(API + "/v1/orders", order, key=key)
            o = resp.get("order", resp)
            print("order", order["client_order_id"], coin, order["side"], order["qty"],
                  "->", o.get("status"), "filled", o.get("filled_qty"))
        except Exception as e:
            print("order failed", coin, e)
        with open(state_path, "w") as f:
            json.dump(state, f)
    with open(state_path, "w") as f:
        json.dump(state, f)
    print("done, counter", state["counter"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
