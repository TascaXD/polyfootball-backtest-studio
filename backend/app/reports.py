"""Reconciled analytics over simulated operations, independent of the execution engine."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal
from itertools import groupby
from math import isfinite, sqrt

DEFAULT_WIDTHS = {'odd': 0.25, 'minute': 5}
DIMENSIONS = ('entry_day_brt', 'entry_hour_brt', 'entry_weekday_brt', 'odd', 'minute', 'score', 'league', 'home_team', 'away_team', 'game',
              'market', 'selection', 'price_source', 'execution', 'archive_source')
MISSING = 'Sem dados'


def _number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value):
        return float(value)
    return None


def _time(op):
    return datetime.fromisoformat(op['exit_at'])


def _ordered(operations):
    return sorted(operations, key=lambda op: (_time(op), str(op.get('game_id', '')),
                                               str(op.get('market_id', ''))))


def _pct(numerator, denominator):
    return 100 * numerator / denominator if denominator else 0.0


def _units(op):
    return op['profit'] / op['stake'] if op['stake'] else 0.0


def _equity(operations, initial_bank=0):
    cumulative = units = peak = peak_units = 0.0
    equity = []
    for _, group in groupby(_ordered(operations), key=_time):
        batch = list(group)
        profit = sum(op['profit'] for op in batch)
        cumulative += profit
        units += sum(_units(op) for op in batch)
        peak = max(peak, cumulative)
        peak_units = max(peak_units, units)
        equity.append({'exit_at': batch[0]['exit_at'], 'game_id': batch[0].get('game_id'),
                       'game_ids': [op.get('game_id') for op in batch], 'operations': len(batch),
                       'profit': profit, 'cumulative_profit': cumulative,
                       'cumulative_profit_stakes': units, 'drawdown': peak - cumulative,
                       'drawdown_stakes': peak_units - units, 'bankroll': initial_bank + cumulative})
    return equity


def _streaks(operations):
    wins = losses = best_wins = best_losses = 0
    for op in _ordered(operations):
        profit = op['profit']
        wins = wins + 1 if profit > 0 else 0
        losses = losses + 1 if profit < 0 else 0
        best_wins = max(best_wins, wins)
        best_losses = max(best_losses, losses)
    return best_wins, best_losses


def _summary(operations, initial_bank=0, coverage=None, month_count=None, order_type=None):
    count = len(operations)
    profit = sum(op['profit'] for op in operations)
    stake = sum(op['stake'] for op in operations)
    fees = sum(op['fees'] for op in operations)
    greens = sum(op['profit'] > 0 for op in operations)
    reds = sum(op['profit'] < 0 for op in operations)
    odds = [op['odd'] for op in operations if _number(op.get('odd')) is not None]
    equity = _equity(operations)
    drawdown = max((point['drawdown'] for point in equity), default=0.0)
    dd_stakes = max((point['drawdown_stakes'] for point in equity), default=0.0)
    good, bad = _streaks(operations)
    sources = defaultdict(int)
    for op in operations:
        sources[str(op.get('price_source') or MISSING)] += 1
    coverage = coverage or {}
    months = month_count if month_count is not None else len({_time(op).strftime('%Y-%m') for op in operations})
    return {
        'total_bets': count, 'count': count, 'greens': greens, 'reds': reds,
        'voids': count - greens - reds, 'total_profit_usdc': profit,
        'total_profit_stakes': sum(_units(op) for op in operations), 'total_stake_usdc': stake,
        'total_fees_usdc': fees, 'profit': profit, 'stake': stake, 'fees': fees,
        'avg_profit_usdc': profit / count if count else 0.0,
        'roi_pct': _pct(profit, stake), 'yield_pct': _pct(profit, stake),
        'bankroll_roi_pct': _pct(profit, initial_bank), 'win_rate_pct': _pct(greens, count),
        'min_odd': min(odds, default=None), 'avg_odd': sum(odds) / len(odds) if odds else None,
        'max_odd': max(odds, default=None), 'max_drawdown_usdc': drawdown,
        'max_drawdown_stakes': dd_stakes, 'max_winning_streak': good, 'max_losing_streak': bad,
        'exit_point_stakes': 1.5 * dd_stakes, 'avg_bets_per_month': count / months if months else 0.0,
        'price_source_breakdown': {source: _pct(number, count) for source, number in sources.items()},
        'missing_stats_share_pct': _pct(sum(not op.get('has_live_stats') for op in operations), count),
        'rejected_min_shares_count': coverage.get('min_rejected', 0),
        'unfilled_count': coverage.get('unfilled', 0),
        'unfilled_maker_count': coverage.get('unfilled', 0) if order_type == 'MAKER' else 0,
    }


def _field(op, field):
    if field in ('entry_day_brt', 'entry_hour_brt', 'entry_weekday_brt'):
        timestamp = datetime.fromisoformat(op['entry_at'])
        if timestamp.tzinfo is None:
            return None
        local = timestamp.astimezone(timezone(timedelta(hours=-3)))
        if field == 'entry_day_brt':
            return local.date().isoformat()
        if field == 'entry_hour_brt':
            return f'{local.hour:02d}h'
        return ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo'][local.weekday()]
    if field in ('home_team', 'away_team'):
        teams = op.get('game', '').split(' vs. ', 1)
        return teams[0 if field == 'home_team' else 1] if len(teams) == 2 else None
    if field.startswith('indicator:'):
        return op.get('indicators', {}).get(field.partition(':')[2])
    if field == 'month':
        return _time(op).strftime('%Y-%m')
    if field == 'year':
        return _time(op).strftime('%Y')
    return op.get(field)


def _bucket(op, field, width=None):
    value = _field(op, field)
    if value is None or value == '':
        return (1, 0), MISSING
    numeric = _number(value)
    if numeric is not None and width is not None:
        step = Decimal(str(width))
        if not step.is_finite() or step <= 0:
            raise ValueError('Largura de faixa precisa ser positiva e finita')
        start = (Decimal(str(numeric)) / step).to_integral_value(rounding=ROUND_FLOOR) * step
        stop = start + step
        return (0, start), f'{start:g} – <{stop:g}'
    if numeric is not None:
        return (0, numeric), f'{numeric:g}'
    return (0, str(value)), str(value)


def _indicator_width(operations, field):
    values = [_number(_field(op, field)) for op in operations]
    valid = [value for value in values if value is not None]
    if not valid or min(valid) == max(valid):
        return None
    return (max(valid) - min(valid)) / 8


def breakdown(result, field, width=None):
    """Rows partition all operations once; continuous ranges are [lower, upper)."""
    operations = result['operations']
    if width is None:
        width = DEFAULT_WIDTHS.get(field)
        if field.startswith('indicator:'):
            width = _indicator_width(operations, field)
    groups = defaultdict(list)
    order = {}
    for op in operations:
        sort_key, label = _bucket(op, field, width)
        groups[label].append(op)
        order[label] = sort_key
    rows = []
    for label in sorted(groups, key=order.get):
        group = groups[label]
        row = {'label': label, 'operations': len(group), **_summary(group)}
        value = _field(group[0], field)
        if width is not None and _number(value) is not None:
            lower = order[label][1]
            row.update({'lower': float(lower), 'upper': float(lower + Decimal(str(width)))})
            row['filter'] = {'min': row['lower'], 'max': row['upper']}
        else:
            row['value'] = value
            row['filter'] = {'values': [value]}
        rows.append(row)
    return rows


def _month_count(config, operations):
    if not operations and not (config.get('start_date') and config.get('end_date')):
        return 0
    times = [_time(op) for op in operations]
    start = config.get('start_date') or min(times).date().isoformat()
    end = config.get('end_date') or max(times).date().isoformat()
    first, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
    return max(1, (last.year - first.year) * 12 + last.month - first.month + 1)


def _anniversary(start, years):
    year = start.year + years
    return start.replace(year=year, day=min(start.day, monthrange(year, start.month)[1]))


def _period_blocks(config, operations):
    if not operations:
        return [], None
    dates = [_time(op).date() for op in operations]
    start = date.fromisoformat(config.get('start_date') or min(dates).isoformat())
    end = date.fromisoformat(config.get('end_date') or max(dates).isoformat())
    # Anchor on the requested period, but retain settlements extending beyond its end.
    start = min(start, min(dates))
    end = max(end, max(dates))
    blocks = []
    year = 0
    while _anniversary(start, year) <= end:
        lower, upper = _anniversary(start, year), _anniversary(start, year + 1)
        selected = [op for op in operations if lower <= _time(op).date() < upper]
        blocks.append({'label': f'Ano {year + 1}', 'start_date': lower.isoformat(),
                       'end_date_exclusive': upper.isoformat(), **_summary(selected)})
        year += 1
    month_idx = end.year * 12 + end.month - 1 - 5
    lower = date(month_idx // 12, month_idx % 12 + 1, 1)
    recent = [op for op in operations if lower <= _time(op).date() <= end]
    return blocks, {'start_date': lower.isoformat(), 'end_date': end.isoformat(), **_summary(recent)}


def report(result):
    operations = _ordered(result['operations'])
    config = result.get('config', {})
    coverage = result.get('coverage', {})
    bank = config.get('initial_bank', 0)
    indicators = set(config.get('indicators', {}))
    for op in operations:
        indicators.update(op.get('indicators', {}))
    fields = (*DIMENSIONS, *(f'indicator:{name}' for name in sorted(indicators)))
    blocks, recent = _period_blocks(config, operations)
    return {**result, 'config': config, 'coverage': coverage, 'operations': operations,
            'summary': _summary(operations, bank, coverage, _month_count(config, operations),
                                config.get('order_type')),
            'equity': _equity(operations, bank),
            'breakdowns': {field: breakdown(result, field) for field in fields},
            'monthly': breakdown(result, 'month'), 'yearly': breakdown(result, 'year'),
            'year_blocks': blocks, 'recent_6_months': recent}


def _matches(value, condition):
    if isinstance(condition, dict):
        if 'values' in condition and value not in condition['values']:
            return False
        if 'min' in condition or 'max' in condition:
            numeric = _number(value)
            if numeric is None:
                return False
            if 'min' in condition and numeric < condition['min']:
                return False
            if 'max' in condition and numeric >= condition['max']:
                return False
        return True
    if isinstance(condition, list):
        return value in condition
    return value == condition


def preview(result, filters):
    """Retrospective subset of operations; filter max is exclusive like breakdown ranges."""
    if isinstance(filters, list):
        def passes(op):
            return all(_matches_rule(_field(op, rule['field']), rule) for rule in filters)
    else:
        def passes(op):
            return all(_matches(_field(op, field), condition) for field, condition in filters.items())
    selected = [op for op in result['operations'] if passes(op)]
    new_result = {**result, 'operations': selected, 'preview_filters': filters,
                  'coverage': {**result.get('coverage', {}), 'preview_selected': len(selected),
                               'preview_original_operations': len(result['operations'])},
                  'limitations': [*result.get('limitations', []),
                                  'Prévia retrospectiva: banca, sinais e execuções não recalculados.']}
    return report(new_result)


def _matches_rule(actual, rule):
    operator = rule.get('op')
    value = rule.get('value')
    if operator is None:
        return _matches(actual, value if 'value' in rule else rule)
    if actual is None:
        return False
    if operator == '==':
        return actual == value
    if operator == '!=':
        return actual != value
    if operator == 'between':
        return _number(actual) is not None and value[0] <= actual <= value[1]
    if _number(actual) is None or _number(value) is None:
        return False
    comparisons = {'>': actual > value, '>=': actual >= value,
                   '<': actual < value, '<=': actual <= value}
    if operator not in comparisons:
        raise ValueError(f'Operador de prévia inválido: {operator}')
    return comparisons[operator]


def cross(result, field1, field2, width1=None, width2=None):
    operations = result['operations']
    widths = []
    for field, width in ((field1, width1), (field2, width2)):
        if width is None:
            width = DEFAULT_WIDTHS.get(field)
            if field.startswith('indicator:'):
                width = _indicator_width(operations, field)
        widths.append(width)
    groups = defaultdict(list)
    rows, columns = {}, {}
    for op in operations:
        row_sort, row = _bucket(op, field1, widths[0])
        col_sort, col = _bucket(op, field2, widths[1])
        rows[row] = row_sort
        columns[col] = col_sort
        groups[row, col].append(op)
    row_labels = sorted(rows, key=rows.get)
    col_labels = sorted(columns, key=columns.get)
    cells = [{'row': row, 'column': col, 'operations': len(ops), **_summary(ops)}
             for (row, col), ops in groups.items()]
    return {'field1': field1, 'field2': field2, 'rows': row_labels, 'columns': col_labels,
            'cells': cells, 'total_operations': len(operations),
            'total_profit_usdc': sum(op['profit'] for op in operations)}


AUDIT_PROMPT = (
    'Atue como auditor cético de um backtest esportivo. Examine cobertura, custos, número de '
    'operações, estabilidade temporal, concentração por liga, time, placar, odd e minuto, '
    'sensibilidade a execução e ilhas de lucro. Separe dados observados de execução hipotética. '
    'Procure vazamentos temporais e seleção retrospectiva. Não prometa lucro. Proponha testes '
    'fora da amostra e critérios objetivos para rejeitar a estratégia.'
)


def audit_payload(result, sensitivity=None):
    from backend.app.stability import stability_report

    full = report(result)
    return {'config': full['config'], 'summary': full['summary'], 'coverage': full['coverage'],
            'source': full.get('source'), 'monthly': full['monthly'], 'yearly': full['yearly'],
            'year_blocks': full['year_blocks'], 'recent_6_months': full['recent_6_months'],
            'breakdowns': full['breakdowns'], 'sensitivity': sensitivity or [],
            'stability': stability_report(result['operations']),
            'limitations': full.get('limitations', []), 'prompt': AUDIT_PROMPT}


def _correlation(a, b):
    if len(a) < 2:
        return None
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    centered_a, centered_b = [v - mean_a for v in a], [v - mean_b for v in b]
    denominator = sqrt(sum(v * v for v in centered_a) * sum(v * v for v in centered_b))
    return sum(x * y for x, y in zip(centered_a, centered_b, strict=True)) / denominator if denominator else None


def portfolio(results, shared_bank=None):
    """Combine independent bankroll scenarios; no shared-capital execution is implied."""
    from backend.app.risk_analytics import portfolio_risk, shared_bank_replay

    operations, comparisons, daily = [], [], []
    bank = 0.0
    for index, result in enumerate(results):
        name = result.get('config', {}).get('name', f'Bot {index + 1}')
        bank += result.get('config', {}).get('initial_bank', 0)
        comparisons.append({'id': index, 'name': name, **report(result)['summary']})
        days = defaultdict(float)
        for op in result['operations']:
            operations.append({**op, 'strategy_index': index, 'strategy': name})
            days[_time(op).date().isoformat()] += op['profit']
        daily.append(days)
    dates = sorted({date for days in daily for date in days})
    series = [[days.get(date, 0.0) for date in dates] for days in daily]
    combined = report({'operations': operations, 'config': {'initial_bank': bank}, 'coverage': {},
                       'limitations': ['Portfólio de bancas independentes. Correlação de P/L diário realizado.']})
    shared = shared_bank_replay(results, shared_bank) if shared_bank is not None else None
    return {**combined, 'strategies': comparisons, 'risk': portfolio_risk(results), 'shared_bank': shared,
            'correlation': [[_correlation(a, b) for b in series] for a in series],
            'correlation_days': len(dates)}
