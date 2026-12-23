import pytest

from backend.app.risk_analytics import portfolio_risk


def operation(game, profit, start, end, market='m'):
    return {'game_id': game, 'market_id': market, 'selection': 'A', 'profit': profit,
            'entry_at': f'2026-01-01T{start}:00+00:00',
            'exit_at': f'2026-01-01T{end}:00+00:00'}


def test_overlap_weights_and_reproducible_bootstrap():
    results = [
        {'config': {'initial_bank': 100}, 'operations': [operation('g', -10, '10:00', '11:00')]},
        {'config': {'initial_bank': 100}, 'operations': [operation('g', 20, '10:30', '12:00')]},
    ]
    risk = portfolio_risk(results, paths=20)
    assert risk == portfolio_risk(results, paths=20)
    assert risk['game_overlap'][0][1]['jaccard'] == 1
    assert risk['simultaneous_games'][0][1] == 1
    assert risk['baseline']['profit'] == 10
    assert risk['baseline']['max_drawdown'] == 10
    assert risk['weight_scenarios'][0]['result']['profit'] == 20
    assert risk['bootstrap']['profit_p50'] == 10


def test_missing_timestamps_and_disjoint_positions():
    first = operation('g', -1, '10:00', '11:00')
    second = operation('g', 2, '11:00', '12:00')
    result = portfolio_risk([{'operations': [first]}, {'operations': [second]}], paths=2)
    assert result['simultaneous_games'][0][1] == 0
    second['entry_at'] = None
    result = portfolio_risk([{'operations': [second]}], paths=2)
    assert result['baseline'] is None
    assert result['bootstrap'] is None
    assert result['missing_times'] == 1
    with pytest.raises(ValueError):
        portfolio_risk([], paths=0)
