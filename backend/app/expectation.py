"""Expectativa binária com probabilidades fornecidas antes da entrada."""

from datetime import datetime
from math import isfinite


def _time(value):
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed
    except ValueError as error:
        raise ValueError('Datas devem incluir fuso horário') from error


def _number(value, name):
    try:
        if isinstance(value, bool):
            raise TypeError
        number = float(value)
    except (ValueError, TypeError) as error:
        raise ValueError(f'{name} inválido') from error
    if not isfinite(number):
        raise ValueError(f'{name} inválido')
    return number


def evaluate_expectations(operations):
    """Exige payoffs líquidos em moeda e previsão registrada antes da entrada.

    outcome é 0 ou 1 para operação liquidada. A probabilidade corresponde ao
    resultado 1, inclusive em LAY. Os payoffs já incluem todos os custos.
    """
    rows = []
    for operation in operations:
        probability = _number(operation.get('probability'), 'probability')
        if not 0 <= probability <= 1:
            raise ValueError('probability deve estar entre 0 e 1')
        forecast = _time(operation.get('forecast_at'))
        if _time(operation.get('training_cutoff')) >= forecast:
            raise ValueError('Treinamento deve terminar antes da previsão')
        if forecast >= _time(operation.get('entry_at')):
            raise ValueError('Previsão deve preceder a entrada')
        win = _number(operation.get('payoff_1'), 'payoff_1')
        loss = _number(operation.get('payoff_0'), 'payoff_0')
        if win <= loss:
            raise ValueError('payoff_1 deve superar payoff_0')
        expected = probability * win + (1 - probability) * loss
        outcome = operation.get('outcome')
        if outcome is not None and (type(outcome) is not int or outcome not in (0, 1)):
            raise ValueError('outcome deve ser 0, 1 ou ausente')
        realized = win if outcome == 1 else loss if outcome == 0 else None
        rows.append({'expected': expected, 'realized': realized,
                     'variance': probability * (1 - probability) * (win - loss) ** 2,
                     'brier': (probability - outcome) ** 2 if outcome is not None else None,
                     'probability': probability, 'outcome': outcome})
    settled = [row for row in rows if row['realized'] is not None]
    bins = []
    for index in range(10):
        members = [row for row in settled if min(int(row['probability'] * 10), 9) == index]
        bins.append({'lower': index / 10, 'upper': (index + 1) / 10, 'count': len(members),
                     'mean_probability': sum(row['probability'] for row in members) / len(members) if members else None,
                     'frequency': sum(row['outcome'] for row in members) / len(members) if members else None})
    return {'operations': rows, 'calibration_bins': bins, 'count': len(rows), 'settled_count': len(settled),
            'expected': sum(row['expected'] for row in rows),
            'settled_expected': sum(row['expected'] for row in settled),
            'realized': sum(row['realized'] for row in settled),
            'brier': sum(row['brier'] for row in settled) / len(settled) if settled else None}
