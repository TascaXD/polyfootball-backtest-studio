from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.dataset import Archive
from backend.app.simulator import Strategy
from backend.app.walk_forward import expanding_windows, validate_walk_forward
from backend.tests.test_simulator import fixture


def test_windows_keep_dates_separate():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    games = [SimpleNamespace(start=start + timedelta(days=i // 2)) for i in range(16)]
    windows = expanding_windows(games, 3)
    assert len(windows) == 3
    assert all(w['train_end'] < w['test_start'] <= w['test_end'] for w in windows)
    assert all(a['test_end'] < b['test_start'] for a, b in pairwise(windows))
    with pytest.raises(ValueError):
        expanding_windows(games[:2], 3)


def variant_archive():
    archive = Archive({}, [], {}, 'test variants')
    for day, winners in enumerate(((0, 1), (1, 0), (0, 0))):
        for number, (price, win) in enumerate(zip((0.5, 1 / 3), winners, strict=True)):
            identifier = f'{day}-{number}'
            shift = timedelta(days=day)
            sample = fixture(win=win)
            game = sample.games['g']
            archive.games[identifier] = replace(game, game_id=identifier, start=game.start + shift,
                                                snapshots=tuple(replace(s, ts=s.ts + shift) for s in game.snapshots))
            token_a, token_b = f'{identifier}-a', f'{identifier}-b'
            archive.contracts.append(replace(sample.contracts[0], market_id=identifier, game_id=identifier,
                                             token_first=token_a, token_second=token_b,
                                             resolved_at=sample.contracts[0].resolved_at + shift))
            archive.candles[token_a] = [replace(bar, ts=bar.ts + shift, open=price, high=price, low=price,
                                                close=price) for bar in sample.candles['a']]
            archive.candles[token_b] = [replace(bar, ts=bar.ts + shift, open=1-price, high=1-price,
                                                low=1-price, close=1-price) for bar in sample.candles['b']]
    return archive


def test_variant_selected_only_from_training_and_aggregated_weighted():
    result = validate_walk_forward(variant_archive(), Strategy(spread_pct=0), 2, 'max_odd', [2.1, 3.5], 1)
    first, second = result['windows']
    assert first['selected_value'] == 2.1
    assert first['test']['total_bets'] == 1 and first['test']['profit'] < 0
    assert second['selected_value'] == 3.5
    assert second['test']['total_bets'] == 2 and second['test']['profit'] > 0
    assert [item['train']['total_bets'] for item in first['candidates']] == [1, 2]
    assert all('test' not in candidate for candidate in first['candidates'])
    aggregate = result['out_of_sample']
    assert aggregate['total_bets'] == 3
    assert aggregate['profit'] == pytest.approx(first['test']['profit'] + second['test']['profit'])
    assert aggregate['yield_pct'] == pytest.approx(100 * aggregate['profit'] / aggregate['stake'])


def test_variant_selection_skips_fold_with_insufficient_training():
    result = validate_walk_forward(variant_archive(), Strategy(spread_pct=0), 2, 'max_odd', [2.1, 3.5], 3)
    first, second = result['windows']
    assert first['selected_value'] is None and first['test'] is None and first['train'] is None
    assert second['selected_value'] == 3.5
    assert result['out_of_sample']['skipped_windows'] == 1
    result = validate_walk_forward(variant_archive(), Strategy(), 2, 'max_odd', [2.1, 3.5], 10)
    assert result['out_of_sample']['yield_pct'] is None


def test_variant_selection_ties_keep_input_order():
    result = validate_walk_forward(variant_archive(), Strategy(), 2, 'max_odd', [4, 3.5], 1)
    assert all(window['selected_value'] == 4 for window in result['windows'])


def test_training_excludes_outcome_resolved_at_test_boundary():
    archive = variant_archive()
    cutoff = datetime.combine(archive.games['1-0'].start.date(), datetime.min.time(), tzinfo=UTC)
    archive.contracts[0] = replace(archive.contracts[0], resolved_at=cutoff)
    result = validate_walk_forward(archive, Strategy(spread_pct=0), 2)
    first, second = result['windows']
    assert first['purged_train_games'] == 1
    assert first['train']['total_bets'] == 1 and first['train']['profit'] < 0
    assert second['purged_train_games'] == 0
    assert second['train']['total_bets'] == 4


def test_walk_forward_api_respects_universe_and_rejects_invalid_variants(monkeypatch):
    monkeypatch.setattr(main, '_archive', variant_archive)
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    body = {'config': {'spread_pct': 0, 'limit_games': 5}, 'folds': 2,
            'field': 'max_odd', 'values': [2.1, 3.5], 'min_train_operations': 1}
    response = client.post('/api/walk-forward', json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['mode'] == 'selection'
    assert result['windows'][1]['test_games'] == 1
    assert result['windows'][1]['test']['total_bets'] == 1
    for change in ({'values': [2.1, 2.1]}, {'values': [1, 3.5]}, {'field': 'market'}, {'values': None}):
        assert client.post('/api/walk-forward', json={**body, **change}).status_code == 422


def test_exploratory_optimization_purges_outcomes_after_cutoff(monkeypatch):
    archive = variant_archive()
    cutoff = datetime.combine(archive.games['2-0'].start.date(), datetime.min.time(), tzinfo=UTC)
    archive.contracts[2] = replace(archive.contracts[2], resolved_at=cutoff)
    monkeypatch.setattr(main, '_archive', lambda: archive)
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    response = client.post('/api/optimize', json={'config': {'spread_pct': 0}, 'field': 'max_odd',
                                                  'values': [2.1, 3.5]})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['purged_train_games'] == 1
    assert result['results'][1]['train']['total_bets'] == 3
    assert result['results'][1]['test']['total_bets'] == 2
