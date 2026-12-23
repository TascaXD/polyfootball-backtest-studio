from datetime import UTC, datetime, timedelta
from itertools import pairwise
from types import SimpleNamespace

import pytest

from backend.app.walk_forward import expanding_windows


def test_windows_keep_dates_separate():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    games = [SimpleNamespace(start=start + timedelta(days=i // 2)) for i in range(16)]
    windows = expanding_windows(games, 3)
    assert len(windows) == 3
    assert all(w['train_end'] < w['test_start'] <= w['test_end'] for w in windows)
    assert all(a['test_end'] < b['test_start'] for a, b in pairwise(windows))
    with pytest.raises(ValueError):
        expanding_windows(games[:2], 3)
