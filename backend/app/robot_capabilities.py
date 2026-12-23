"""Verificação conservadora de configurações frente a capacidades documentadas."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from backend.app.formula_eval import dependencies


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Setting(StrictModel):
    values: list[str | float | int | bool | None] | None = None
    minimum: float | None = None
    maximum: float | None = None

    def accepts(self, value):
        if self.values is not None and value not in self.values:
            return False
        if self.minimum is not None or self.maximum is not None:
            if isinstance(value, bool) or not isinstance(value, (float, int)):
                return False
            if self.minimum is not None and value < self.minimum:
                return False
            if self.maximum is not None and value > self.maximum:
                return False
        return True


class RobotProfile(StrictModel):
    name: str = Field(min_length=1)
    evidence: str = Field(min_length=1, description='Referência à documentação ou verificação manual')
    checked_on: str = Field(min_length=1)
    settings: dict[str, Setting] = Field(default_factory=dict)
    conditions: dict[str, list[str]] = Field(default_factory=dict)
    formulas: list[str] = Field(default_factory=list)
    groups_or: bool | None = None
    rules_and: bool | None = None


SIMULATION_ONLY = frozenset({'latency_seconds', 'max_price_age_min', 'max_state_age_min',
                             'spread_pct', 'maker_adverse_pct', 'min_policy', 'builder_fee_pct', 'fee_rate'})
ANALYSIS_ONLY = frozenset({'name', 'statistics_provider', 'start_date', 'end_date', 'limit_games'})
CONDITIONAL = {'ttl_min': ('order_type', 'MAKER'), 'exit_minute': ('exit_mode', 'MINUTE'),
               'stop_loss_pct': ('exit_mode', 'STOP'), 'take_profit_pct': ('exit_mode', 'STOP')}


def load_profiles(path):
    if not Path(path).is_file():
        return {}
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise TypeError('O arquivo de perfis precisa conter um objeto')
    return {key: RobotProfile.model_validate(value) for key, value in data.items()}


def check_strategy(config, profile=None):
    """Ausência de evidência permanece desconhecida. Nunca aprova por semelhança."""
    rows = []

    def add(name, status, detail):
        rows.append({'item': name, 'status': status, 'detail': detail})

    for key, value in config.model_dump().items():
        if key in ANALYSIS_ONLY or key in ('rules', 'rule_groups', 'indicators'):
            continue
        if key in CONDITIONAL and getattr(config, CONDITIONAL[key][0]) != CONDITIONAL[key][1]:
            continue
        if key in SIMULATION_ONLY:
            add(key, 'simulation', 'Premissa de simulação ou custo; validar no executor real.')
        elif profile is None or key not in profile.settings:
            add(key, 'unknown', 'Opção da plataforma sem evidência cadastrada.')
        elif profile.settings[key].accepts(value):
            add(key, 'supported', 'Valor contemplado pelo perfil informado.')
        else:
            add(key, 'unsupported', 'Valor fora dos limites do perfil informado.')
    for name, expression in config.indicators.items():
        status = 'supported' if profile and expression in profile.formulas else 'unknown'
        add(f'indicator:{name}', status, 'Fórmula exata cadastrada.' if status == 'supported'
            else 'Fórmula ainda sem equivalência documentada na plataforma.')
    for index, rule in enumerate([*config.rules, *(r for g in config.rule_groups for r in g)]):
        fields = dependencies(rule.field, config.indicators)['fields']
        if rule.field in config.indicators:
            status = ('supported' if profile and config.indicators[rule.field] in profile.formulas
                      and rule.op in profile.conditions.get(rule.field, []) else 'unknown')
        else:
            status = ('supported' if profile and rule.op in profile.conditions.get(rule.field, [])
                      else 'unsupported' if profile and rule.field in profile.conditions else 'unknown')
        add(f'rule:{index}:{rule.field}', status, f'Operador {rule.op}; campos {", ".join(fields)}.')
    if config.rule_groups:
        status = ('supported' if profile and profile.groups_or is True else 'unsupported'
                  if profile and profile.groups_or is False else 'unknown')
        add('rule_groups', status, 'Grupos alternativos exigem suporte a OU e às regras internas.')
    if len(config.rules) > 1 or any(len(group) > 1 for group in config.rule_groups) or (
        config.rules and config.rule_groups
    ):
        status = ('supported' if profile and profile.rules_and is True else 'unsupported'
                  if profile and profile.rules_and is False else 'unknown')
        add('rules_and', status, 'A combinação exige suporte a condições simultâneas.')
    statuses = {r['status'] for r in rows}
    verdict = ('unsupported' if 'unsupported' in statuses else 'unverified'
               if statuses & {'unknown', 'simulation'} else 'documented')
    return {'status': verdict, 'profile': profile.name if profile else None,
            'evidence': profile.evidence if profile else None, 'items': rows,
            'scope': 'Comparação declarativa. Não configura nem executa robôs.'}
