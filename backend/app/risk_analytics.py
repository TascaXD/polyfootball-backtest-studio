"""Análise de cenários sobre operações já simuladas, sem execução de ordens."""

from collections import defaultdict
from datetime import UTC, datetime
from heapq import heappop, heappush
from math import isfinite
from random import Random


def _timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(UTC).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def _drawdown(profits, initial_bank):
    balance = peak = initial_bank
    maximum = 0.0
    for profit in profits:
        balance += profit
        peak = max(peak, balance)
        maximum = max(maximum, peak - balance)
    return maximum


def _quantile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def shared_bank_replay(results, initial_bank):
    """Reavalia apenas a disponibilidade de caixa das operações já simuladas."""
    if not isfinite(initial_bank) or initial_bank <= 0:
        raise ValueError('Banca compartilhada inválida')
    entries = []
    for strategy, result in enumerate(results):
        for index, op in enumerate(result['operations']):
            entry, exit_time = _timestamp(op.get('entry_at')), _timestamp(op.get('exit_at'))
            try:
                payout, profit = float(op['payout']), float(op['profit'])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError('Operação sem fluxo de caixa verificável') from exc
            cost = payout - profit
            if (entry is None or exit_time is None or exit_time <= entry or
                    not all(isfinite(v) for v in (payout, profit, cost)) or payout < 0 or cost <= 0):
                raise ValueError('Operação sem fluxo de caixa verificável')
            entries.append((entry, strategy, index, exit_time, cost, payout))
    cash = initial_bank
    locked = maximum_locked = 0.0
    opened = []
    realized = defaultdict(float)
    accepted = rejected = 0

    def settle(until):
        nonlocal cash, locked
        while opened and opened[0][0] <= until:
            moment, _, _, cost, payout = heappop(opened)
            cash += payout
            locked -= cost
            realized[moment] += payout - cost

    for entry, strategy, index, exit_time, cost, payout in sorted(entries):
        settle(entry)
        if cost > cash + 1e-9:
            rejected += 1
            continue
        cash -= cost
        locked += cost
        maximum_locked = max(maximum_locked, locked)
        accepted += 1
        heappush(opened, (exit_time, strategy, index, cost, payout))
    settle(float('inf'))
    profits = [realized[time] for time in sorted(realized)]
    return {'initial_bank': initial_bank, 'final_cash': cash, 'profit': sum(profits),
            'accepted': accepted, 'rejected_cash': rejected, 'max_locked': maximum_locked,
            'max_drawdown': _drawdown(profits, initial_bank),
            'warning': 'Reaplica apenas a restrição de caixa às operações existentes, com valores fixos. '
                       'Não recria sinais, stakes ou liquidez. Empates seguem a ordem de seleção.'}


def portfolio_risk(results, paths=1000, seed=42):
    """Compara exposição e pesos fixos. Bootstrap reamostra jogos inteiros.

    Os pesos escalam resultados e bancas independentes já simulados. Não refazem
    limites de capital, liquidez ou ordens. Datas ausentes impedem análise temporal.
    """
    if not 1 <= paths <= 10000:
        raise ValueError('Número de trajetórias deve estar entre 1 e 10000')
    banks = [float(result.get('config', {}).get('initial_bank', 0)) for result in results]
    games, markets = [], []
    records = []
    missing_times = 0
    for index, result in enumerate(results):
        game_set, market_set = set(), set()
        for op in result['operations']:
            game = op.get('game_id')
            market = op.get('market_id')
            if game is not None:
                game_set.add(str(game))
            if market is not None:
                market_set.add((str(market), str(op.get('selection', ''))))
            entry, exit_time = _timestamp(op.get('entry_at')), _timestamp(op.get('exit_at'))
            if entry is None or exit_time is None or exit_time < entry:
                missing_times += 1
            records.append((index, game, entry, exit_time, float(op['profit'])))
        games.append(game_set)
        markets.append(market_set)

    def overlap(sets):
        return [[{'intersection': len(a & b), 'union': len(a | b),
                  'jaccard': len(a & b) / len(a | b) if a | b else None}
                 for b in sets] for a in sets]

    def scenario(weights):
        if missing_times:
            return None
        settlements = defaultdict(float)
        for index, _, _, exit_time, profit in records:
            settlements[exit_time] += profit * weights[index]
        profits = [settlements[time] for time in sorted(settlements)]
        bank = sum(b * w for b, w in zip(banks, weights, strict=True))
        return {'weights': weights, 'initial_bank': bank, 'profit': sum(profits),
                'max_drawdown': _drawdown(profits, bank)}

    weights = [1.0] * len(results)
    scenarios = []
    for index in range(len(results)):
        for weight in (0.0, 0.5):
            adjusted = weights.copy()
            adjusted[index] = weight
            scenarios.append({'strategy_index': index, 'weight': weight,
                              'result': scenario(adjusted)})

    blocks = defaultdict(list)
    intervals = [defaultdict(list) for _ in results]
    for _, game, entry, exit_time, profit in records:
        if game is not None and entry is not None and exit_time is not None:
            blocks[str(game)].append((exit_time, profit))
    for index, game, entry, exit_time, _ in records:
        if game is not None and entry is not None and exit_time is not None and exit_time > entry:
            intervals[index][str(game)].append((entry, exit_time))

    def simultaneous(first, second):
        shared = 0
        for game in first.keys() & second.keys():
            a, b = sorted(first[game]), sorted(second[game])
            i = j = 0
            while i < len(a) and j < len(b):
                if max(a[i][0], b[j][0]) < min(a[i][1], b[j][1]):
                    shared += 1
                    break
                if a[i][1] <= b[j][1]:
                    i += 1
                else:
                    j += 1
        return shared
    bootstrap = None
    if blocks and not missing_times and all(row[1] is not None for row in records):
        samples = []
        for block in blocks.values():
            settlements = defaultdict(float)
            for exit_time, profit in block:
                settlements[exit_time] += profit
            samples.append([settlements[time] for time in sorted(settlements)])
        rng = Random(seed)
        profits, drawdowns = [], []
        for _ in range(paths):
            path = [profit for _ in samples for profit in rng.choice(samples)]
            profits.append(sum(path))
            drawdowns.append(_drawdown(path, sum(banks)))
        bootstrap = {'paths': paths, 'seed': seed, 'games': len(samples),
                     'profit_p05': _quantile(profits, 0.05),
                     'profit_p50': _quantile(profits, 0.5),
                     'profit_p95': _quantile(profits, 0.95),
                     'drawdown_p50': _quantile(drawdowns, 0.5),
                     'drawdown_p95': _quantile(drawdowns, 0.95)}
    return {'game_overlap': overlap(games), 'market_selection_overlap': overlap(markets),
            'simultaneous_games': [[simultaneous(a, b) for b in intervals] for a in intervals],
            'baseline': scenario(weights), 'weight_scenarios': scenarios,
            'bootstrap': bootstrap, 'missing_times': missing_times,
            'limitations': ['Pesos escalam P/L e bancas independentes sem simular execução.',
                            'Bootstrap empírico por jogo pressupõe jogos intercambiáveis; não estima vantagem futura.',
                            'Sobreposição por mercado e seleção independe do horário de entrada.']}
