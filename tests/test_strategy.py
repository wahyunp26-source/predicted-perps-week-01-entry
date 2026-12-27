import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from strategy import COINS, derisk_factor, mppm_gamma10, orders_needed, target_weights


def fake_closes(trend):
    closes = {}
    for i, c in enumerate(COINS):
        base = 100.0 + 10 * i
        closes[c] = [base * (1 + trend * (i - 3) * 0.001) ** t for t in range(120)]
    return closes


def test_weights_neutral_and_capped():
    w = target_weights(fake_closes(1.0))
    assert w, "expected weights"
    assert abs(sum(w.values())) < 0.02, "dollar neutral"
    assert sum(abs(v) for v in w.values()) <= 0.31, "gross cap"
    assert all(abs(v) <= 0.09 for v in w.values()), "name cap"


def test_mean_reversion_sign():
    w = target_weights(fake_closes(1.0))
    # COINS[0] trended down hardest, COINS[-1] up hardest: buy loser, short winner.
    assert w[COINS[0]] > w[COINS[-1]]


def test_derisk():
    assert derisk_factor(100000, 100000) == 1.0
    assert derisk_factor(98000, 100000) == 0.5
    assert derisk_factor(96000, 100000) == 0.0


def test_orders_band():
    prices = {c: 100.0 for c in COINS}
    assert orders_needed({COINS[0]: 0.01}, {}, 100000, prices) == []
    out = orders_needed({COINS[0]: 0.05}, {}, 100000, prices)
    assert len(out) == 1 and out[0][1] == 5000.0


def test_mppm():
    assert mppm_gamma10([0.0] * 8) == 0.0
    assert mppm_gamma10([0.001] * 8) > 0
    # Same mean, more variance -> lower MPPM at gamma=10.
    assert mppm_gamma10([0.011, -0.009] * 4) < mppm_gamma10([0.001] * 8)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all tests passed")
