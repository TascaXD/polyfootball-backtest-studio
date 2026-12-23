"""Compatibilidade de fórmulas com os campos emitidos pelo adaptador atual."""

from backend.app.formula_eval import dependencies

CURRENT_FIELDS = frozenset({
    'minute', 'score_h', 'score_a', 'score_total', 'odd_decimal',
    'liquidity', 'volume_contracts',
})


def strategy_coverage(config, statistics=(), game_ids=()):
    available = CURRENT_FIELDS | {item.field for item in statistics
                                  if item.provider == config.statistics_provider}
    expressions = {**config.indicators}
    for rule in [*config.rules, *(r for group in config.rule_groups for r in group)]:
        expressions.setdefault(rule.field, rule.field)
    result = {}
    for name, expression in expressions.items():
        required = dependencies(expression, config.indicators)
        missing = sorted(set(required['fields']) - available)
        counts = {field: len({item.match_id for item in statistics
                              if item.provider == config.statistics_provider and item.field == field})
                  for field in required['fields'] if field not in CURRENT_FIELDS}
        result[name] = {**required, 'missing_fields': missing, 'games_with_field': counts,
                        'status': 'missing_fields' if missing else 'history_required'
                        if required['history_minutes'] else 'partial_coverage'
                        if game_ids and any(count < len(game_ids) for count in counts.values())
                        else 'supported_fields'}
    return {'expressions': result, 'eligible_games': len(game_ids),
            'scope': 'Contagem de partidas com campo. Disponibilidade no minuto exige consulta temporal.'}
