from backend.app.risk_analytics import portfolio_risk


def test_simultaneous_settlements_do_not_create_drawdown():
    time = '2026-01-01T00:00:00Z'
    operations = [{'game_id': 'g', 'entry_at': time, 'exit_at': time, 'profit': p} for p in (-5, 5)]
    for rows in (operations, list(reversed(operations))):
        result = portfolio_risk([{'operations': rows}], paths=10)
        assert result['baseline']['max_drawdown'] == 0
        assert result['bootstrap']['drawdown_p95'] == 0
