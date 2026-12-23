import math

import numpy as np
import pytest

from backend.app.formula_eval import evaluate
from backend.app.poisson_live import fit_lambdas, live_price
from backend.app.polymarket_fees import cashout, quote_order, trade_fee


def test_fees():
    assert trade_fee(100, 0.5, "TAKER") == 1.25
    assert trade_fee(500, 0.1, "TAKER") == 2.25
    assert quote_order(0.99, 0.5, "TAKER", "ADJUST") is None
    assert quote_order(1, 0.5, "TAKER").shares == 2
    assert trade_fee(100, 0.5, "MAKER", 2) == 1
    assert trade_fee(100, 0.5, "TAKER", 0, 0.25) == 1.5
    with pytest.raises(ValueError):
        quote_order(1, 0, "MAKER")


@pytest.mark.parametrize("price,stake", [(0.2, 1), (0.5, 2.5), (0.67, 3.35), (0.8, 4)])
def test_maker(price, stake):
    assert quote_order(stake - 0.01, price, "MAKER") is None
    assert not quote_order(stake, price, "MAKER").adjusted
    order = quote_order(stake - 0.01, price, "MAKER", "ADJUST")
    assert order.adjusted and order.shares == 5 and order.stake == stake and order.fee == 0


def test_poisson():
    h, a = fit_lambdas([2, 4], [3, 3], [4, 2])
    assert np.allclose(h, a[::-1])
    assert np.allclose(live_price("HOME", h, a, 0), [6 / 13, 3 / 13], atol=1e-6)
    assert live_price("OVER_0_5_HT", 1, 1, 45) == 0
    assert live_price("OVER_0_5_HT", 1, 1, 42, 1) == 1
    assert live_price("OVER_2_5_FT", 1, 1, 0, 1, 1) == pytest.approx(1 - math.exp(-2))
    assert live_price("HOME", 1, 1, 90, 1) == 1
    with pytest.raises(ValueError):
        fit_lambdas(0, 3, 3)


def test_formulas():
    row = {"minute": 15, "favorite_side": "AWAY", "sot_h": 2, "sot_a": 5}
    assert evaluate("max(abs(-fav_sot),dog_sot)+diff_sot", row) == 8
    assert evaluate("delta(sot_h,10)", row, {5: {"sot_h": 1}}) == 1
    assert evaluate("delta(sot_h,10)", row, {6: {"sot_h": 1}}) is None
    assert evaluate("xg_h+1", row) is None
    assert evaluate("2/0", row) is None
    assert evaluate("pressure", row, indicators={"pressure": "sot_h*2"}) == 4


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os')",
        "sot_h.real",
        "1**99",
        "ft_home",
        "delta(sot_h,-1)",
        "foo",
        "1e400",
        "[1]",
    ],
)
def test_unsafe(expr):
    with pytest.raises(ValueError):
        evaluate(expr, {})


def test_cashout_and_configurable_fee():
    entry = quote_order(50, 0.5, "TAKER", exchange_fee_rate=0.05)
    sale = cashout(entry.shares, entry.stake + entry.fee, 0.7, "TAKER")
    assert sale.gross == 70
    assert sale.fee == 1.05
    assert sale.net == 68.95
    assert sale.pnl == 17.7
    assert cashout(100, 50, 0.5, "MAKER").pnl == 0
    assert trade_fee(100, 0.5, "TAKER", exchange_fee_rate=0) == 0
    with pytest.raises(ValueError):
        trade_fee(1, 0.5, "UNKNOWN")
    with pytest.raises(ValueError):
        quote_order(1, float("nan"), "TAKER")


def test_poisson_probabilities_and_calibration():
    home, away = fit_lambdas(2, 3, 4)
    assert home > away > 0
    targets = np.array([1 / 2, 1 / 3, 1 / 4])
    assert np.allclose(
        [live_price(market, home, away, 0) for market in ("HOME", "DRAW", "AWAY")],
        targets / targets.sum(),
    )
    scores = [0, 1, 2]
    times = [0, 45, 90]
    result = [
        live_price(market, home, away, times, scores, 1)
        for market in ("MATCH_ODDS_HOME", "MATCH_ODDS_DRAW", "MATCH_ODDS_AWAY")
    ]
    assert np.allclose(np.sum(result, axis=0), 1)
    assert result[0][-1] == 1
    assert live_price("HOME", 0, 0, 60, 0, 1) == 0
    assert live_price("DRAW", 0, 0, 60, 1, 1) == 1
    assert live_price("OVER_0_5_HT", 1, 1, 15, second_half_share=0.7) < live_price(
        "OVER_0_5_HT", 1, 1, 15, second_half_share=0.5
    )
    assert live_price("HOME", 1, 1, 30, red_h=1, red_card_factor=0.5) < live_price("HOME", 1, 1, 30)
    assert live_price("OVER_1_5_FT", 1, 1, 40) + live_price(
        "UNDER_1_5_FT", 1, 1, 40
    ) == pytest.approx(1)
    with pytest.raises(ValueError):
        live_price("OVER_0_5_HT", 1, 1, 50)


def test_formula_aliases_windows_and_causal_fields():
    row = {
        "minute": 15,
        "favorite_side": "HOME",
        "sot_h": 3,
        "sot_a": 2,
        "score_h": 1,
        "score_a": 0,
        "poss_h": 60,
    }
    assert evaluate("diff_sot + dog_poss + score_total", row) == 42
    assert evaluate("fav_sot", {**row, "favorite_side": "EVEN"}) is None
    history = {5: {"sot_h": 1}, 16: {"sot_h": 99}}
    assert evaluate("delta_10m(fav_sot)", row, history) == 2
    assert evaluate("delta(sot_h,10)", row, {5: {"minute": 16, "sot_h": 99}}) is None
    assert (
        evaluate("delta(pressure,10)", row, history, [{"id": "pressure", "expression": "sot_h*2"}])
        == 4
    )
    assert evaluate("delta(sot_a,10)", row, history) is None
    assert evaluate("1e300*1e300", row) is None
    with pytest.raises(ValueError):
        evaluate("a", row, indicators={"a": "b", "b": "delta(a,1)"})
    with pytest.raises(ValueError):
        evaluate("missing_field", {"missing_field": 1})
