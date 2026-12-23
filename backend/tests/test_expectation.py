import pytest

from backend.app.expectation import evaluate_expectations


def forecast(**changes):
    return {'training_cutoff': '2025-12-01T00:00:00Z',
            'forecast_at': '2026-01-01T09:00:00Z', 'entry_at': '2026-01-01T10:00:00Z',
            'probability': 0.4, 'payoff_1': 18, 'payoff_0': -12, 'outcome': 1, **changes}


def test_net_payoff_and_calibration():
    result = evaluate_expectations([forecast(), forecast(outcome=None)])
    assert result['expected'] == pytest.approx(0)
    assert result['realized'] == 18
    assert result['brier'] == pytest.approx(0.36)
    assert result['settled_count'] == 1
    assert result['calibration_bins'][4]['frequency'] == 1
    assert result['operations'][0]['variance'] == pytest.approx(216)


def test_monte_carlo_is_reproducible_and_respects_payoffs():
    operations = [forecast(probability=1), forecast(probability=0)]
    first = evaluate_expectations(operations)['monte_carlo']
    assert first == evaluate_expectations(operations)['monte_carlo']
    assert first['profit_p05'] == first['profit_p95'] == 6
    assert first['paths'] == 1000
    assert evaluate_expectations([])['monte_carlo'] is None


@pytest.mark.parametrize('changes', [
    {'probability': None}, {'probability': 1.1}, {'probability': float('nan')},
    {'forecast_at': '2026-01-01T10:00:00Z'}, {'training_cutoff': '2026-01-02T00:00:00Z'},
    {'entry_at': '2026-01-01T10:00:00'}, {'payoff_1': -20}, {'outcome': 2},
])
def test_invalid_forecasts(changes):
    with pytest.raises(ValueError):
        evaluate_expectations([forecast(**changes)])
