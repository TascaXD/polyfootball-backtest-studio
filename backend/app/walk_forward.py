"""Divisão cronológica por datas, preservando partidas no mesmo dia."""

from datetime import date, timedelta


def expanding_windows(games, folds=3):
    if not 2 <= folds <= 5:
        raise ValueError('Use de 2 a 5 janelas')
    dates = sorted({game.start.date() for game in games})
    if len(dates) < folds + 1:
        raise ValueError('Datas insuficientes para validação temporal')
    windows = []
    for index in range(1, folds + 1):
        start = index * len(dates) // (folds + 1)
        stop = (index + 1) * len(dates) // (folds + 1)
        windows.append({'train_start': dates[0].isoformat(),
                        'train_end': (dates[start] - timedelta(days=1)).isoformat(),
                        'test_start': dates[start].isoformat(),
                        'test_end': dates[stop - 1].isoformat()})
    return windows


def bounded_config(config, start, end):
    date.fromisoformat(start)
    date.fromisoformat(end)
    return config.model_copy(update={'start_date': start, 'end_date': end, 'limit_games': None})
