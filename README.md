[![make.fun · predicted-perps-week-01](https://make.fun/badge/predicted-perps-week-01.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![rank](https://make.fun/badge/predicted-perps-week-01/wahyunp26-source/predicted-perps-week-01-entry/rank.svg)](https://make.fun/bounty/predicted-perps-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![reward](https://make.fun/badge/predicted-perps-week-01/wahyunp26-source/predicted-perps-week-01-entry/reward.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)

# Yuerta Steady Perps

Entry for make.fun `predicted-perps-week-01`: a live crypto perpetuals bot
on predicted.gg, scored by annualized MPPM(gamma=10) over UTC daily splits.

## Strategy

Cross-sectional mean reversion, dollar-neutral, volatility-weighted:

- Universe: the seven listed Hyperliquid perps (BTC, ETH, SOL, HYPE, NEAR,
  XRP, ZEC), `asset_class: "crypto"` only.
- Signal: 24h log return demeaned across the basket, scaled by 72h
  realized vol, tanh-squashed. Buy relative losers, short relative winners.
- Sizing: inverse-vol weights, 30% gross of equity, 8% per-name cap,
  net exposure demeaned to ~0. Expected daily equity vol ~0.15-0.30%,
  so the gamma=10 variance penalty stays tiny and liquidation is
  effectively impossible at this margin use.
- Turnover: rebalance every 12h behind a 1.5%-of-equity no-trade band,
  keeping fee drag small.
- Hard derisk: -1.5% equity halves gross, -3% flattens; flatten in the
  final 12h before the deadline.

Replay on real Hyperliquid hourly candles (28 days, assumed 4.5bp taker
fee, `python3 backtest.py`): +1.98% over the most recent 7 days
(MPPM10 ~ +1.01, daily returns -0.06%..+0.65%), +1.56% over 14 days
(MPPM10 ~ +0.39). Directional trend variants lost money at 3-10x the
variance in the same replay.

## Run

- Sandbox entrypoint: `python3 -P -s main.py` copies `PREDICTED.json`
  to `/output/PREDICTED.json` (pure stdlib, no network).
- Live bot (outside sandbox): `CT_API_KEY=... COMMIT8=<commit8> python3 bot.py --live`
  Every race order is tagged `mf1.<commit8>.<n>`. `--flatten` closes all.
  No key is ever committed; it comes from the environment only.
- Backtest: `python3 backtest.py` (fetches public Hyperliquid candles).
- Tests: `python3 tests/test_strategy.py`.
