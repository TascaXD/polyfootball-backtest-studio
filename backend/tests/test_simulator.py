from datetime import UTC, datetime, timedelta

import pytest

from backend.app.dataset import Archive, Candle, Contract, Game, Snapshot
from backend.app.simulator import Strategy, simulate


def fixture(change_at=None, low=.45, available=100, win=0):
    t = datetime(2026, 6, 21, 16, tzinfo=UTC)
    states = [Snapshot(t, 15, '1H', 0, 0, True),
              Snapshot(t + timedelta(minutes=4), 19, '1H', 0, 0, True),
              Snapshot(t + timedelta(minutes=30), None, 'HT', 0, 0, False)]
    if change_at is not None:
        states.insert(1, Snapshot(t + timedelta(seconds=change_at), 16, '1H', 1, 0, True))
    game = Game('g', 'Home vs. Away', t, tuple(states))
    contract = Contract('m', 'g', 'OVER_0_5_HT', 'Over', 'c', 'a', 'b', 'Over', 'Under', win,
                        t + timedelta(hours=2))
    bars = [Candle(t - timedelta(minutes=1), .5, .5, .5, .5, 100, 'test'),
            Candle(t + timedelta(minutes=1), .48, .55, low, .5, available, 'test')]
    return Archive({'g': game}, [contract], {'a': bars, 'b': bars}, 'fixture')


def test_taker_fee_and_resolution():
    r = simulate(fixture(), Strategy(spread_pct=0))
    op = r['operations'][0]
    assert op['shares'] == 10
    assert op['fees'] == pytest.approx(.125)
    assert op['profit'] == pytest.approx(4.875)
    assert op['entry_at'] > op['signal_at']
    assert op['execution'] == 'HYPOTHETICAL'


def test_pending_cancels_on_goal():
    r = simulate(fixture(change_at=90), Strategy())
    assert r['coverage']['signals'] == 1
    assert r['coverage']['unfilled'] == 1
    assert not r['operations']


def test_maker_touch_and_volume_limits():
    r = simulate(fixture(low=.51), Strategy(order_type='MAKER'))
    assert r['coverage']['unfilled'] == 1
    r = simulate(fixture(available=2), Strategy(order_type='MAKER'))
    assert r['coverage']['volume_rejected'] == 1
    assert not r['operations']


def test_missing_indicator_cannot_trigger():
    r = simulate(fixture(), Strategy(indicators={'pressure': 'sot_h + sot_a'},
                                    rules=[{'field': 'pressure', 'op': '>=', 'value': 0}]))
    assert r['coverage']['signals'] == 0


def test_operation_reports_only_available_statistics_from_selected_provider():
    from backend.app.temporal_stats import Snapshot as Statistic

    archive = fixture()
    time = archive.games['g'].snapshots[0].ts - timedelta(minutes=2)
    archive.statistics = (Statistic('g', 'feed', 'external', 'sot_h', 2, time, time, time, time),)
    result = simulate(archive, Strategy(statistics_provider='feed'))
    assert result['operations'][0]['has_live_stats'] is False  # Expirou no instante da execução.
    result = simulate(archive, Strategy(statistics_provider='feed', max_state_age_min=5))
    assert result['operations'][0]['has_live_stats'] is True
    assert result['operations'][0]['statistics_fields'] == ['sot_h']
    assert result['operations'][0]['statistics_provider'] == 'feed'
    assert simulate(archive, Strategy(statistics_provider='other'))['operations'][0]['has_live_stats'] is False


def test_lay_buys_opposite_contract():
    r = simulate(fixture(win=1), Strategy(side='LAY', spread_pct=0))
    assert r['operations'][0]['selection'] == 'Under'
    assert r['operations'][0]['profit'] == pytest.approx(4.875)


def test_invalid_prices_do_not_abort_and_fill_rechecks_odds():
    from dataclasses import replace

    a = fixture()
    a.candles['a'][1] = replace(a.candles['a'][1], close=.995)
    assert simulate(a, Strategy())['coverage']['unfilled'] == 1
    a.candles['a'][1] = replace(a.candles['a'][1], close=.8, high=.8)
    result = simulate(a, Strategy(min_odd=1.9, max_odd=2.1, spread_pct=0))
    assert result['coverage']['signals'] == result['coverage']['unfilled'] == 1


def test_rules_rechecked_at_execution_and_stale_state_rejected():
    from dataclasses import replace

    a = fixture()
    game = a.games['g']
    ts = game.snapshots[0].ts
    a.games['g'] = replace(game, snapshots=(game.snapshots[0],
        Snapshot(ts + timedelta(seconds=60), 16, '1H', 0, 0, True), *game.snapshots[1:]))
    r = simulate(a, Strategy(rules=[{'field': 'minute', 'op': '==', 'value': 15}]))
    assert r['coverage']['signals'] == r['coverage']['unfilled'] == 1
    r = simulate(a, Strategy())
    assert r['operations'][0]['minute'] == 16 and r['operations'][0]['signal_minute'] == 15
    assert simulate(fixture(), Strategy(max_state_age_min=1))['coverage']['unfilled'] == 1


def test_adverse_sensitivity_does_not_remove_losing_cashout():
    a = fixture()
    t = a.games['g'].snapshots[0].ts
    a.candles['a'].append(Candle(t + timedelta(minutes=4), .3, .3, .3, .3, 100, 'test'))
    config = Strategy(order_type='MAKER', exit_mode='MINUTE', exit_minute=19,
                      latency_seconds=0, spread_pct=0, maker_adverse_pct=100)
    result = simulate(a, config)
    assert result['operations'][0]['exit_reason'] == 'MINUTE'
    assert result['operations'][0]['profit'] < 0
    assert result['coverage']['adverse_rejected'] == 0
