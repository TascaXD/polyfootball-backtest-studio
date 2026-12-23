from pytest import approx

from backend.app.reports import audit_payload, breakdown, cross, portfolio, preview, report


def _operation(index, profit, *, odd=1.5, stake=10, minute=20, score='0-0', date=None, indicator=None):
    return {'game_id': str(index), 'game': 'Home vs. Away', 'league': 'Copa', 'market_id': str(index),
            'market': 'OVER_0_5_HT', 'selection': 'Over', 'entry_at': '2026-06-21T10:00:00+00:00',
            'exit_at': date or f'2026-06-{21 + index:02d}T10:00:00+00:00', 'minute': minute,
            'score': score, 'odd': odd, 'stake': stake, 'profit': profit, 'fees': 0.2,
            'price_source': 'POLYMARKET_TAPE_1M', 'execution': 'HYPOTHETICAL',
            'indicators': {'press': indicator}, 'has_live_stats': False}


def _result(operations):
    return {'operations': operations, 'config': {'name': 'Teste', 'initial_bank': 100,
                                                 'indicators': {'press': 'score_total'}},
            'coverage': {'games': 10, 'min_rejected': 2}, 'limitations': []}


def test_summary_drawdown_streak_and_equity():
    operations = [_operation(0, 10), _operation(1, -4), _operation(2, -6), _operation(3, 3)]
    result = report(_result(list(reversed(operations))))
    summary = result['summary']
    assert summary['total_bets'] == 4
    assert summary['total_profit_usdc'] == 3
    assert summary['yield_pct'] == 7.5
    assert summary['bankroll_roi_pct'] == 3
    assert summary['total_fees_usdc'] == approx(0.8)
    assert summary['max_drawdown_usdc'] == 10
    assert summary['max_drawdown_stakes'] == 1
    assert summary['max_losing_streak'] == 2
    assert summary['max_winning_streak'] == 1
    assert summary['missing_stats_share_pct'] == 100
    assert result['equity'][-1]['bankroll'] == 103


def test_breakdowns_and_cross_reconcile_every_operation():
    operations = [_operation(0, 10, odd=1.5, indicator=0),
                  _operation(1, -4, odd=1.75, score='1-0'),
                  _operation(2, -2, odd=1.749, minute=24, indicator=4)]
    result = _result(operations)
    full = report(result)
    assert full['summary']['profit'] == 4
    for rows in full['breakdowns'].values():
        assert sum(row['operations'] for row in rows) == 3
        assert sum(row['profit'] for row in rows) == approx(4)
    odds = breakdown(result, 'odd', width=0.25)
    assert [row['count'] for row in odds] == [2, 1]
    assert full['breakdowns']['indicator:press'][-1]['label'] == 'Sem dados'
    crossed = cross(result, 'odd', 'score')
    assert crossed['total_operations'] == 3
    assert sum(cell['profit'] for cell in crossed['cells']) == approx(4)
    assert sum(cell['operations'] for cell in crossed['cells']) == 3


def test_preview_uses_exclusive_upper_bound_and_preserves_original():
    result = _result([_operation(0, 2, odd=1.5), _operation(1, -3, odd=1.75)])
    filtered = preview(result, {'odd': {'min': 1.5, 'max': 1.75}})
    assert filtered['summary']['total_bets'] == 1
    assert filtered['summary']['profit'] == 2
    assert filtered['coverage']['preview_original_operations'] == 2
    assert len(result['operations']) == 2
    assert filtered['limitations']


def test_empty_and_portfolio():
    empty = report(_result([]))
    assert empty['summary']['total_bets'] == 0
    assert empty['summary']['avg_odd'] is None
    one = _result([_operation(0, 10), _operation(1, -10)])
    two = _result([_operation(0, -10), _operation(1, 10)])
    combined = portfolio([one, two])
    assert combined['summary']['total_bets'] == 4
    assert combined['summary']['profit'] == 0
    assert combined['equity'][-1]['bankroll'] == 200
    assert combined['summary']['max_drawdown_usdc'] == 0
    assert combined['correlation'][0][1] == approx(-1)
    assert audit_payload(one, [{'mode': 'stress'}])['sensitivity'] == [{'mode': 'stress'}]
