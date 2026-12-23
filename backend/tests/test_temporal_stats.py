from datetime import UTC, datetime, timedelta

import pytest

from backend.app.temporal_stats import Snapshot, as_of


def test_future_observation_and_revision_do_not_leak():
    start = datetime(2026, 1, 1, tzinfo=UTC)

    def snapshot(minute, value):
        time = start + timedelta(minutes=minute)
        return Snapshot('match', 'provider', 'external', 'sot_h', value, time, time, time, time)

    rows = [snapshot(55, 2), snapshot(60, 3)]
    assert as_of(rows, 'match', 'provider', start + timedelta(minutes=55))['sot_h'].value == 2
    assert as_of(rows, 'match', 'provider', start + timedelta(minutes=59)) == {}
    with pytest.raises(ValueError):
        as_of(rows, 'match', 'provider', datetime(2026, 1, 1))
