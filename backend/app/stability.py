"""Descriptive stability checks for simulated operations, grouped chronologically."""

from datetime import datetime
from math import isfinite


def stability_report(operations, window=30, minimum=20):
    """Describe recent performance and chronological blocks without predicting returns."""
    if window < 1 or minimum < 1:
        raise ValueError('Janela e amostra mínima devem ser positivas.')
    rows = sorted(operations, key=lambda op: datetime.fromisoformat(op['exit_at']))

    def summarize(items):
        profit = sum(op['profit'] for op in items)
        stake = sum(op['stake'] for op in items)
        cumulative = peak = drawdown = 0.0
        settlements = {}
        for op in items:
            timestamp = datetime.fromisoformat(op['exit_at'])
            settlements[timestamp] = settlements.get(timestamp, 0) + op['profit']
        for timestamp in sorted(settlements):
            cumulative += settlements[timestamp]
            peak = max(peak, cumulative)
            drawdown = max(drawdown, peak - cumulative)
        return {'count': len(items), 'profit': profit, 'stake': stake,
                'yield_pct': 100 * profit / stake if stake else None,
                'max_drawdown': drawdown, 'current_drawdown': peak - cumulative,
                'sufficient_sample': len(items) >= minimum}

    # Keep simultaneous settlements together when splitting into chronological thirds.
    batches = {}
    for op in rows:
        batches.setdefault(datetime.fromisoformat(op['exit_at']), []).append(op)
    groups = list(batches.values())
    blocks = [summarize([op for group in groups[i * len(groups) // 3:(i + 1) * len(groups) // 3]
                         for op in group]) for i in range(3)]
    boundary = datetime.fromisoformat(rows[-window]['exit_at']) if len(rows) >= window else None
    recent_rows = [op for op in rows if boundary is None or datetime.fromisoformat(op['exit_at']) >= boundary]
    recent = summarize(recent_rows)
    total = summarize(rows)
    alerts = []
    if not recent['sufficient_sample']:
        alerts.append('A janela recente tem poucas operações para comparação.')
    elif (recent['yield_pct'] is not None and total['yield_pct'] is not None
          and isfinite(recent['yield_pct']) and recent['yield_pct'] < total['yield_pct']):
        alerts.append('O yield recente está abaixo do yield total. Investigue por período.')
    if all(b['sufficient_sample'] and b['yield_pct'] is not None and b['yield_pct'] > 0 for b in blocks):
        alerts.append('Os três blocos tiveram yield positivo nesta amostra.')
    return {'total': total, 'recent': recent, 'blocks': blocks, 'alerts': alerts,
            'window': window, 'minimum': minimum,
            'limitations': ['Análise descritiva da simulação. Blocos por liquidação podem ter tamanhos diferentes.',
                            'Os alertas não demonstram vantagem futura.']}
