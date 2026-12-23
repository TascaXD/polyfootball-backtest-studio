from datetime import UTC, datetime, timedelta

from backend.app.coverage import strategy_coverage
from backend.app.dataset import Snapshot as MatchState
from backend.app.presets import presets
from backend.app.simulator import Strategy, _state_values
from backend.app.temporal_stats import Snapshot, load_snapshots, save_snapshots


def test_original_reports_indirect_missing_fields():
    config = Strategy(**presets()[-1]['config'])
    item = strategy_coverage(config)['expressions']['lay_casa']
    assert 'cross_h' in item['missing_fields']
    assert 'prelive_odd_home' in item['missing_fields']


def test_simulation_features_use_only_available_provider_snapshots(tmp_path):
    now = datetime(2026, 1, 1, tzinfo=UTC)
    future = now + timedelta(minutes=5)
    rows = [Snapshot('g', 'p', 'external', 'sot_h', 2, now, now, now, now),
            Snapshot('g', 'p', 'external', 'sot_h', 9, future, future, future, future)]
    database = tmp_path / 'stats.sqlite'
    save_snapshots(database, rows)
    save_snapshots(database, rows)
    state = MatchState(now, 55, '2H', 0, 0, True)
    values = _state_values(state, 2, 10, load_snapshots(database), 'g', 'p')
    assert values['sot_h'] == 2
    assert 'sot_h' not in _state_values(state, 2, 10, rows, 'g', 'other')
