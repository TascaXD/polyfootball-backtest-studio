"""Divisão cronológica por datas, preservando partidas no mesmo dia."""

from datetime import UTC, date, datetime, timedelta
from math import isfinite
from random import Random

from backend.app.dataset import Archive
from backend.app.reports import report
from backend.app.risk_analytics import _quantile
from backend.app.simulator import Strategy, _eligible_games, simulate

SWEEP_FIELDS = {'min_minute', 'max_minute', 'min_odd', 'max_odd', 'ttl_min', 'spread_pct', 'stake'}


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


def scoped_archive(archive, games):
    selected = {game.game_id: game for game in games}
    return Archive(selected, [c for c in archive.contracts if c.game_id in selected],
                   archive.candles, archive.source, archive.statistics)


def training_archive(archive, market, test_start):
    """Exclude fixtures whose target outcome was not resolved before the test date."""
    cutoff = datetime.fromisoformat(test_start).replace(tzinfo=UTC)
    games = [game for game in archive.games.values() if game.start < cutoff]
    unresolved = {c.game_id for c in archive.contracts
                  if c.market == market and c.resolved_at >= cutoff}
    settled = [game for game in games if game.game_id not in unresolved]
    return scoped_archive(archive, settled), len(games) - len(settled)


def _variants(config, field, values):
    if field is None and values is None:
        return [(None, config)]
    if field not in SWEEP_FIELDS or values is None or not 2 <= len(values) <= 30:
        raise ValueError('Informe parâmetro e valores válidos para a seleção de variantes')
    if not all(isfinite(value) for value in values) or len(set(values)) != len(values):
        raise ValueError('Os valores das variantes devem ser distintos e finitos')
    return [(value, Strategy.model_validate({**config.model_dump(), field: value})) for value in values]


def selection_diagnostic(daily_profits, seed=42, paths=500, block_days=2):
    """Bootstrap circular por dias, mantendo variantes juntas em cada sorteio.

    Compara o maior P/L médio diário com uma distribuição nula centrada.
    É um diagnóstico exploratório, sensível ao período e à dependência temporal.
    """
    if not daily_profits or len(daily_profits[0]) < 3:
        return None
    days = len(daily_profits[0])
    if any(len(row) != days for row in daily_profits) or paths < 1 or not 1 <= block_days <= days:
        raise ValueError('Dimensões inválidas para diagnóstico')
    means = [sum(row) / days for row in daily_profits]
    centered = [[value - mean for value in row] for row, mean in zip(daily_profits, means, strict=True)]
    observed = max(means)
    rng = Random(seed)
    maxima = []
    for _ in range(paths):
        indices = []
        while len(indices) < days:
            start = rng.randrange(days)
            indices.extend((start + offset) % days for offset in range(block_days))
        indices = indices[:days]
        maxima.append(max(sum(row[i] for i in indices) / days for row in centered))
    exceedances = sum(value >= observed for value in maxima)
    return {'paths': paths, 'seed': seed, 'days': days, 'block_days': block_days,
            'variants': len(daily_profits), 'max_mean_daily_profit': observed,
            'null_p95': _quantile(maxima, .95), 'tail_fraction': (exceedances + 1) / (paths + 1),
            'warning': 'Diagnóstico exploratório do maior P/L médio diário entre variantes elegíveis. '
                       'Supõe blocos de dias intercambiáveis e não testa diretamente o yield selecionado.'}


def validate_walk_forward(archive, config, folds=3, field=None, values=None, min_train_operations=5):
    if min_train_operations < 1:
        raise ValueError('A amostra mínima de treino deve ser positiva')
    variants = _variants(config, field, values)
    games = _eligible_games(archive, config)
    scoped = scoped_archive(archive, games)
    windows = expanding_windows(games, folds)
    selection = field is not None
    results = []
    for window in windows:
        train_archive, purged = training_archive(scoped, config.market, window['test_start'])
        candidates = []
        daily_by_candidate = []
        days = sorted({game.start.date().isoformat() for game in train_archive.games.values()
                       if window['train_start'] <= game.start.date().isoformat() <= window['train_end']})
        for value, variant in variants:
            train_config = bounded_config(variant, window['train_start'], window['train_end'])
            simulation = simulate(train_archive, train_config)
            summary = report(simulation)['summary']
            eligible = not selection or (summary['total_bets'] >= min_train_operations and summary['stake'] > 0)
            candidates.append({'value': value, 'train': summary, 'eligible': eligible})
            if selection and eligible:
                daily = dict.fromkeys(days, 0.0)
                for operation in simulation['operations']:
                    day = datetime.fromisoformat(operation['entry_at']).date().isoformat()
                    if day in daily:
                        daily[day] += operation['profit']
                daily_by_candidate.append(list(daily.values()))
        ranked = [i for i, candidate in enumerate(candidates) if candidate['eligible']]
        best = max(ranked, key=lambda i: (candidates[i]['train']['yield_pct'],
                                         candidates[i]['train']['total_bets'], -i), default=None)
        test = None
        if best is not None:
            test_config = bounded_config(variants[best][1], window['test_start'], window['test_end'])
            test = report(simulate(scoped, test_config))['summary']
        results.append({**window, 'train': candidates[best]['train'] if best is not None else None,
                        'test': test, 'selected_value': variants[best][0] if best is not None else None,
                        'candidates': candidates if selection else [], 'train_games': len(train_archive.games),
                        'selection_diagnostic': selection_diagnostic(daily_by_candidate) if selection else None,
                        'purged_train_games': purged,
                        'test_games': sum(window['test_start'] <= game.start.date().isoformat() <= window['test_end']
                                          for game in games)})

    tested = [window['test'] for window in results if window['test'] is not None]
    stake = sum(item['stake'] for item in tested)
    profit = sum(item['profit'] for item in tested)
    warning = ('Seleção pelo yield do treino, com desempate por quantidade e ordem dos valores. '
               'O teste avalia apenas a variante selecionada.' if selection else 'Configuração fixa.')
    warning += (' Corte por data UTC; partidas sem resolução anterior ao corte são excluídas do treino. '
                'Banca reiniciada em cada janela. Resultados agregados independentes e amostra limitada. '
                'A repetição de varreduras após consultar o teste aumenta o risco de sobreajuste.')
    return {'mode': 'selection' if selection else 'fixed', 'field': field,
            'min_train_operations': min_train_operations if selection else None, 'windows': results,
            'out_of_sample': {'total_bets': sum(item['total_bets'] for item in tested),
                              'profit': profit, 'stake': stake, 'yield_pct': 100 * profit / stake if stake else None,
                              'selected_windows': len(tested), 'skipped_windows': len(results) - len(tested)},
            'warning': warning}
