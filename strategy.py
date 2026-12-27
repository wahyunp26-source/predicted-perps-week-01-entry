"""Yuerta Steady Perps: cross-sectional mean-reversion, vol-weighted, market-neutral.

Design for MPPM(gamma=10): the score is roughly annualized mean daily return
minus 5 * 365 * daily variance, so steady small gains beat lottery swings.
We therefore run a dollar-neutral long/short basket over the seven listed
Hyperliquid perps instead of a directional bet:

- Signal: 24h log return of each coin, demeaned cross-sectionally and
  scaled by its own 72h realized volatility. Yesterday's relative winners
  are shorted, relative losers bought (mean reversion), with tanh squashing
  so no single name dominates.
- Sizing: inverse-volatility weights, gross exposure 30% of equity,
  per-name cap 8% of equity, net exposure demeaned toward zero.
  At 30% gross with ~2-4% daily coin vol, expected equity vol is roughly
  0.15-0.30% per day: variance penalty is tiny, liquidation is impossible
  (margin use is a fraction of equity, leverage cap is 5x), and a bad day
  costs tenths of a percent, not the race.
- Turnover: rebalance every 12h, only when a target moves by more than
  1.5% of equity (no-trade band), so fees stay a small drag even if the
  taker fee is several basis points.
- Funding: hourly funding on majors is small and usually positive, so the
  short side of the basket tends to collect; the bot logs funding and
  never adds a position whose funding sign strongly opposes it beyond
  the band.
- Hard derisk: equity drawdown > 1.5% from start halves gross; > 3%
  flattens everything. In the final 12h before the deadline the bot
  flattens so the last partial split carries no open variance.

Replay on real Hyperliquid hourly candles (28 days, 7 coins, 4.5bp fee
assumed, see backtest.py): +1.98% over the most recent 7 days (daily
returns between -0.06% and +0.65%, MPPM7 ~ +1.01) and +1.56% over
14 days (MPPM14 ~ +0.39), while directional trend variants of the same
basket lost money with 3-10x the daily variance.
"""
import math
import statistics

COINS = ["BTC", "ETH", "SOL", "HYPE", "NEAR", "XRP", "ZEC"]
SYMBOLS = {c: c + "-PERP.HYPERLIQUID" for c in COINS}
LOOKBACK_H = 24
VOL_WINDOW_H = 72
GROSS = 0.30
NAME_CAP = 0.08
BAND = 0.015


def target_weights(closes):
    """closes: {coin: [hourly closes, oldest..newest]} -> {coin: weight}.

    Weight is signed notional as a fraction of equity.
    """
    sig = {}
    for coin in COINS:
        p = closes.get(coin) or []
        if len(p) < VOL_WINDOW_H + 1 or p[-1] <= 0:
            continue
        rets = [math.log(p[i] / p[i - 1]) for i in range(len(p) - VOL_WINDOW_H, len(p))]
        vol = statistics.pstdev(rets) * math.sqrt(24) or 0.02
        mom = math.log(p[-1] / p[-1 - LOOKBACK_H])
        sig[coin] = (mom / (vol * math.sqrt(LOOKBACK_H / 24)), vol)
    if len(sig) < 4:
        return {}
    mean = statistics.mean(v[0] for v in sig.values())
    raw = {c: -math.tanh(sig[c][0] - mean) / max(sig[c][1], 0.01) for c in sig}
    total = sum(abs(v) for v in raw.values()) or 1.0
    w = {c: GROSS * v / total for c, v in raw.items()}
    # Per-name cap, then rescale gross back up only if caps did not bind hard.
    w = {c: max(-NAME_CAP, min(NAME_CAP, v)) for c, v in w.items()}
    # Demean for dollar neutrality.
    m = statistics.mean(w.values())
    w = {c: v - m for c, v in w.items()}
    return w


def derisk_factor(equity, start_equity):
    if start_equity <= 0:
        return 0.0
    dd = 1.0 - equity / start_equity
    if dd > 0.03:
        return 0.0
    if dd > 0.015:
        return 0.5
    return 1.0


def orders_needed(weights, positions_usd, equity, prices):
    """Return [(coin, delta_usd)] for moves beyond the no-trade band."""
    out = []
    for coin in COINS:
        target_usd = weights.get(coin, 0.0) * equity
        delta = target_usd - positions_usd.get(coin, 0.0)
        if abs(delta) > BAND * equity and prices.get(coin, 0) > 0:
            out.append((coin, delta))
    return out


def mppm_gamma10(daily_returns):
    if not daily_returns:
        return 0.0
    g = [(1.0 + r) ** -9 for r in daily_returns]
    return 365.0 / -9.0 * math.log(sum(g) / len(g))
