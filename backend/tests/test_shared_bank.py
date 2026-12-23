import pytest

from backend.app.risk_analytics import shared_bank_replay


def operation(entry, exit_time, cost, payout):
    return {'entry_at': f'2026-01-01T{entry}:00+00:00',
            'exit_at': f'2026-01-01T{exit_time}:00+00:00',
            'payout': payout, 'profit': payout - cost}


def test_shared_bank_reserves_cash_until_settlement():
    results = [{'operations': [operation('12:00', '13:00', 8, 12),
                               operation('13:00', '14:00', 10, 0)]},
               {'operations': [operation('12:30', '13:30', 8, 12)]}]
    replay = shared_bank_replay(results, 10)
    assert replay['accepted'] == 2
    assert replay['rejected_cash'] == 1
    assert replay['max_locked'] == 10
    assert replay['final_cash'] == 4
    assert replay['profit'] == -6
    assert replay['max_drawdown'] == 10


def test_shared_bank_rejects_missing_cash_flow():
    with pytest.raises(ValueError, match='fluxo'):
        shared_bank_replay([{'operations': [{'profit': 1}]}], 10)
    with pytest.raises(ValueError, match='Banca'):
        shared_bank_replay([], float('nan'))
