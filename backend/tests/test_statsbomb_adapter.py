from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import StringIO

import pytest

from backend.app.statsbomb_adapter import PROVIDER, reconstruct, write_jsonl
from backend.app.temporal_stats import as_of, load_snapshots, save_snapshots

START = datetime(2024, 1, 1, 12, tzinfo=UTC)


def event(index, period, timestamp, team, kind, detail):
    return {'id': str(index), 'index': index, 'period': period, 'timestamp': timestamp,
            'team': {'id': team}, 'type': {'name': kind}, kind.lower(): detail}


def setup(events):
    return reconstruct(events, match_id='g', provider_match_id='42', home_id=1, away_id=2,
                       period_starts={'1': START, '2': START + timedelta(minutes=60)},
                       delay_seconds=10, ingested_at=START + timedelta(hours=3))


def test_reconstruction_respects_completion_delay_and_periods():
    events = [event(1, 1, '00:00:20.000', 1, 'Shot',
                    {'outcome': {'name': 'Goal'}, 'statsbomb_xg': .3}),
              event(2, 1, '00:01:00.000', 2, 'Pass', {'cross': True, 'type': {'name': 'Corner'}}),
              event(3, 2, '00:00:10.000', 2, 'Shot',
                    {'outcome': {'name': 'Saved'}, 'statsbomb_xg': .2})]
    events[0]['duration'] = 45
    snapshots = setup(events)
    assert not as_of(snapshots, 'g', PROVIDER, START + timedelta(minutes=1, seconds=9))
    first = as_of(snapshots, 'g', PROVIDER, START + timedelta(minutes=2, seconds=10))
    assert first['sot_h'].value == 1
    assert first['xg_h'].value == .3
    assert first['cross_a'].value == first['corners_a'].value == 1
    last = as_of(snapshots, 'g', PROVIDER, START + timedelta(minutes=61, seconds=10))
    assert last['sot_a'].value == 1
    output = StringIO()
    write_jsonl(snapshots, output)
    assert len(output.getvalue().splitlines()) == len(snapshots)


def test_missing_xg_and_duplicate_events():
    shot = event(1, 1, '00:00:20', 1, 'Shot', {'outcome': {'name': 'Saved'}})
    snapshots = setup([shot])
    assert not any(item.field == 'xg_h' for item in snapshots)
    with pytest.raises(ValueError, match='duplicado'):
        setup([shot, shot])


def test_reimport_preserves_first_ingestion(tmp_path):
    snapshots = setup([event(1, 1, '00:00:20', 1, 'Pass', {})])
    database = tmp_path / 'stats.sqlite'
    save_snapshots(database, snapshots)
    later = [replace(item, ingested_at=item.ingested_at + timedelta(days=1)) for item in snapshots]
    save_snapshots(database, later)
    assert load_snapshots(database)[0].ingested_at == snapshots[0].ingested_at
    with pytest.raises(ValueError, match='conflitante'):
        save_snapshots(database, [replace(snapshots[0], value=99)])
