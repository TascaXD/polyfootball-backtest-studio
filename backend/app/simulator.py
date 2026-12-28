"""Causal, scenario-based backtests on observed public trade bars."""

import re
from bisect import bisect_right
from datetime import date, timedelta
from heapq import heappop, heappush
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.app.dataset import MARKETS, Archive, Candle, Contract, Game, Snapshot
from backend.app.formula_eval import evaluate, validate
from backend.app.polymarket_fees import quote_order, trade_fee
from backend.app.statsbomb_adapter import PROVIDER as STATSBOMB_RECONSTRUCTED
from backend.app.temporal_stats import as_of

MINUTE = timedelta(minutes=1)
ARCHIVE_LEAGUE = 'Copa do Mundo 2026'


class Rule(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    field: str
    op: Literal['==', '!=', '>', '>=', '<', '<=', 'between']
    value: float | list[float]

    @model_validator(mode='after')
    def valid_range(self):
        if self.op == 'between':
            if not isinstance(self.value, list) or len(self.value) != 2 or self.value[0] > self.value[1]:
                raise ValueError('A faixa precisa de dois limites ordenados')
        elif isinstance(self.value, list):
            raise ValueError('O operador precisa de um valor único')
        return self


class Strategy(BaseModel):
    statistics_provider: str | None = None
    model_config = ConfigDict(allow_inf_nan=False, extra='forbid')
    name: str = 'Over 0.5 HT · controle'
    market: str = 'OVER_0_5_HT'
    observed_clock_only: bool = False
    side: Literal['BACK', 'LAY'] = 'BACK'
    min_minute: int = Field(15, ge=1, le=90)
    max_minute: int = Field(30, ge=1, le=90)
    score: str = '0-0'
    min_odd: float = Field(1.01, ge=1.01, le=100)
    max_odd: float = Field(100, ge=1.01, le=100)
    start_date: str = ''
    end_date: str = ''
    teams: list[str] = Field(default_factory=list)
    exclude_teams: list[str] = Field(default_factory=list)
    include_leagues: list[str] = Field(default_factory=list)
    exclude_leagues: list[str] = Field(default_factory=list)
    limit_games: int | None = Field(None, ge=1)
    order_type: Literal['MAKER', 'TAKER'] = 'TAKER'
    ttl_min: int = Field(3, ge=1, le=15)
    latency_seconds: int = Field(5, ge=0, le=120)
    max_price_age_min: int = Field(3, ge=1, le=15)
    max_state_age_min: int = Field(3, ge=1, le=15)
    spread_pct: float = Field(1, ge=0, le=50)
    maker_adverse_pct: float = Field(0, ge=0, le=100)
    min_policy: Literal['REJECT', 'ADJUST'] = 'REJECT'
    builder_fee_pct: float = Field(0, ge=0, le=100)
    fee_rate: float = Field(0.05, ge=0, le=1)
    initial_bank: float = Field(100, gt=0)
    stake: float = Field(5, gt=0)
    stake_mode: Literal['FIXED_USDC', 'PCT_BANK'] = 'FIXED_USDC'
    stop_red_daily: float | None = Field(None, gt=0)
    exit_mode: Literal['SETTLEMENT', 'MINUTE', 'GOAL', 'STOP'] = 'SETTLEMENT'
    exit_minute: int = Field(40, ge=1, le=90)
    stop_loss_pct: float = Field(30, ge=0, le=100)
    take_profit_pct: float = Field(30, ge=0)
    indicators: dict[str, str] = Field(default_factory=dict)
    rules: list[Rule] = Field(default_factory=list)
    rule_groups: list[list[Rule]] = Field(default_factory=list)

    @field_validator('market')
    @classmethod
    def valid_market(cls, value):
        if value not in MARKETS:
            raise ValueError('Mercado não suportado pelo adaptador de dados')
        return value

    @model_validator(mode='after')
    def ordered(self):
        if self.min_minute > self.max_minute or self.min_odd > self.max_odd:
            raise ValueError('Os limites precisam estar em ordem crescente')
        if self.stake_mode == 'PCT_BANK' and self.stake > 100:
            raise ValueError('Stake percentual acima de 100%')
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError('Período invertido')
        for value in (self.start_date, self.end_date):
            if value:
                date.fromisoformat(value)
        for expression in self.indicators.values():
            validate(expression, self.indicators)
        for rule in [*self.rules, *(rule for group in self.rule_groups for rule in group)]:
            if not rule.field.isidentifier():
                raise ValueError('O campo da regra precisa ser um identificador')
            validate(rule.field, self.indicators)
        if self.score and not all(re.fullmatch(r'\d+[-xX]\d+', score.strip())
                                  for score in self.score.split(',')):
            raise ValueError('Use placares como 0-0 ou 0-0,1-1; vazio significa todos')
        if any(not group for group in self.rule_groups):
            raise ValueError('Grupos de condições precisam ter ao menos uma regra')
        return self


def _state_values(state: Snapshot, odd: float, volume: float, statistics=(), game_id=None,
                  provider=None, max_age=3, decision_at=None) -> dict:
    row = {'minute': state.minute, 'score_h': state.score_h, 'score_a': state.score_a,
            'score_total': state.score_h + state.score_a, 'odd_decimal': odd,
            'liquidity': volume, 'volume_contracts': volume}
    if statistics and provider:
        from backend.app.temporal_stats import as_of

        observed = as_of(statistics, game_id, provider, decision_at or state.ts, max_age)
        row.update({name: item.value for name, item in observed.items() if name not in row})
        row['has_live_stats'] = bool(observed)
    return row


def _matches_rule(actual, rule: Rule) -> bool:
    if actual is None:
        return False
    if rule.op == 'between':
        return rule.value[0] <= actual <= rule.value[1]
    return {'==': lambda: actual == rule.value, '!=': lambda: actual != rule.value,
            '>': lambda: actual > rule.value, '>=': lambda: actual >= rule.value,
            '<': lambda: actual < rule.value, '<=': lambda: actual <= rule.value}[rule.op]()


def _conditions(row, history, config):
    values = {name: evaluate(expr, row, history, config.indicators)
              for name, expr in config.indicators.items()}
    fields = {**values, **row}
    for rule in [*config.rules, *(rule for group in config.rule_groups for rule in group)]:
        if rule.field not in fields:
            fields[rule.field] = evaluate(rule.field, row, history, config.indicators)
    passed = all(_matches_rule(fields.get(rule.field), rule) for rule in config.rules) and (
        not config.rule_groups or any(all(_matches_rule(fields.get(rule.field), rule) for rule in group)
                                      for group in config.rule_groups)
    )
    return passed, values


def _phase(state: Snapshot, market: str) -> bool:
    return state.live and state.period in (('1H',) if market.endswith('_HT') else ('1H', '2H'))


def _reference(bars: list[Candle], ends: list, ts, age: int):
    i = bisect_right(ends, ts) - 1
    if i < 0 or ts - ends[i] > timedelta(minutes=age):
        return None
    return bars[i]


def _eligible_games(archive: Archive, config: Strategy):
    games = []
    league = ARCHIVE_LEAGUE
    if (config.include_leagues and league not in config.include_leagues) or league in config.exclude_leagues:
        return games
    for game in sorted(archive.games.values(), key=lambda g: (g.start, g.game_id)):
        if config.observed_clock_only and game.game_id.startswith('-'):
            continue
        date = game.start.date().isoformat()
        if (config.start_date and date < config.start_date) or (config.end_date and date > config.end_date):
            continue
        teams = game.title.lower().split(' vs. ')
        if config.teams and not any(t.lower() in teams for t in config.teams):
            continue
        if any(t.lower() in teams for t in config.exclude_teams):
            continue
        games.append(game)
    return games[:config.limit_games]


def _find_signal(game: Game, contract: Contract, bars: list[Candle], config: Strategy,
                 market_bars: list[Candle], statistics=()):
    ends = [bar.ts + MINUTE for bar in bars]
    market_ends = [bar.ts + MINUTE for bar in market_bars]
    history = {}
    for state in game.snapshots:
        if not _phase(state, contract.market) or state.minute is None or None in (state.score_h, state.score_a):
            continue
        bar = _reference(bars, ends, state.ts, config.max_price_age_min)
        market_bar = _reference(market_bars, market_ends, state.ts, config.max_price_age_min)
        if bar is None or market_bar is None:
            continue
        row = _state_values(state, 1 / market_bar.close, bar.volume, statistics,
                            game.game_id, config.statistics_provider, config.max_state_age_min)
        history[state.minute] = row
        if not config.min_minute <= state.minute <= config.max_minute:
            continue
        scores = {score.strip().lower().replace('x', '-') for score in config.score.split(',') if score.strip()}
        if scores and f'{state.score_h}-{state.score_a}' not in scores:
            continue
        if not config.min_odd <= row['odd_decimal'] <= config.max_odd:
            continue
        passed, values = _conditions(row, history, config)
        if passed:
            return state, bar, values, row['odd_decimal']
    return None


def _fill(game: Game, signal: Snapshot, reference: Candle, bars: list[Candle], config: Strategy,
          market_bars: list[Candle], statistics=()):
    arrival = signal.ts + timedelta(seconds=config.latency_seconds)
    deadline = arrival + timedelta(minutes=config.ttl_min)
    # Future changes invalidate pending entries, including changes within a tape bucket.
    invalid_at = next((s.ts for s in game.snapshots if s.ts > signal.ts and
                       (not _phase(s, config.market) or s.minute is None or s.minute > config.max_minute or
                        (s.score_h, s.score_a) != (signal.score_h, signal.score_a))), None)
    if invalid_at is not None:
        deadline = min(deadline, invalid_at)
    market_ends = [bar.ts + MINUTE for bar in market_bars]
    for bar in bars:
        end = bar.ts + MINUTE
        if bar.ts < arrival or end > deadline or (invalid_at is not None and end >= invalid_at):
            continue
        if config.order_type == 'MAKER' and bar.low > reference.close:
            continue
        price = reference.close if config.order_type == 'MAKER' else bar.close * (1 + config.spread_pct / 100)
        if not .01 <= price <= .99:
            continue
        market_bar = _reference(market_bars, market_ends, end, config.max_price_age_min)
        if market_bar is None:
            continue
        entry_odd = 1 / market_bar.close if config.side == 'LAY' else 1 / price
        current = next((s for s in reversed(game.snapshots) if s.ts <= end), None)
        if (current is None or current.minute is None or None in (current.score_h, current.score_a)
                or end - current.ts > timedelta(minutes=config.max_state_age_min)):
            continue
        if not config.min_odd <= entry_odd <= config.max_odd:
            continue
        history = {}
        for snapshot in game.snapshots:
            if snapshot.ts > end:
                break
            if snapshot.minute is None or None in (snapshot.score_h, snapshot.score_a):
                continue
            observed = _reference(market_bars, market_ends, snapshot.ts, config.max_price_age_min)
            if observed:
                history[snapshot.minute] = _state_values(snapshot, 1 / observed.close, observed.volume,
                                                          statistics, game.game_id, config.statistics_provider,
                                                          config.max_state_age_min)
        row = _state_values(current, entry_odd, bar.volume, statistics, game.game_id,
                            config.statistics_provider, config.max_state_age_min, end)
        history[current.minute] = row
        passed, entry_indicators = _conditions(row, history, config)
        if passed:
            return end, price, bar.volume, entry_odd, current, entry_indicators
    return None


def _exit(game, bars, contract, entry, config):
    time, price, _, _, _, _ = entry
    if config.exit_mode == 'SETTLEMENT':
        return None, False
    ends = [b.ts + MINUTE for b in bars]
    start_score = next((s for s in reversed(game.snapshots) if s.ts <= time), None)
    attempted = False
    for s in game.snapshots:
        if s.ts <= time or s.minute is None or not _phase(s, contract.market):
            continue
        ref = _reference(bars, ends, s.ts, config.max_price_age_min)
        if not ref:
            continue
        change = (ref.close / price - 1) * 100
        trigger = ((config.exit_mode == 'MINUTE' and s.minute >= config.exit_minute)
                   or (config.exit_mode == 'GOAL' and start_score and
                       (s.score_h, s.score_a) != (start_score.score_h, start_score.score_a))
                   or (config.exit_mode == 'STOP' and
                       (change <= -config.stop_loss_pct or change >= config.take_profit_pct)))
        if trigger:
            attempted = True
            arrival = s.ts + timedelta(seconds=config.latency_seconds)
            invalid_at = next((later.ts for later in game.snapshots
                               if later.ts > s.ts and not _phase(later, contract.market)),
                              contract.resolved_at)
            for bar in bars:
                if (arrival <= bar.ts and bar.ts + MINUTE <= arrival + timedelta(minutes=config.ttl_min)
                        and bar.ts + MINUTE < invalid_at):
                    px = bar.close * (1 - config.spread_pct / 100)
                    if .01 <= px <= .99:
                        return (bar.ts + MINUTE, px, bar.volume), attempted
    return None, attempted


def simulate(archive: Archive, config: Strategy) -> dict:
    games = _eligible_games(archive, config)
    by_game = {c.game_id: c for c in archive.contracts if c.market == config.market}
    counts = {'games': len(games), 'contracts': 0, 'signals': 0, 'unfilled': 0, 'exit_unfilled': 0,
              'min_rejected': 0, 'bank_rejected': 0, 'volume_rejected': 0, 'adverse_rejected': 0}
    pending = []
    for game in games:
        contract = by_game.get(game.game_id)
        if not contract:
            continue
        counts['contracts'] += 1
        index = 0 if config.side == 'BACK' else 1
        token = contract.token_first if index == 0 else contract.token_second
        bars = archive.candles.get(token, [])
        signal = _find_signal(game, contract, bars, config, archive.candles.get(contract.token_first, []),
                              archive.statistics)
        if not signal:
            continue
        counts['signals'] += 1
        state, reference, indicators, market_odd = signal
        entry = _fill(game, state, reference, bars, config, archive.candles.get(contract.token_first, []),
                      archive.statistics)
        if not entry:
            counts['unfilled'] += 1
            continue
        pending.append((entry[0], game, contract, index, state, reference, indicators, entry, bars, market_odd))

    bankroll = config.initial_bank
    opened = []
    operations = []
    daily = {}

    def settle_until(timestamp):
        nonlocal bankroll
        while opened and opened[0][0] <= timestamp:
            _, _, op = heappop(opened)
            bankroll += op['payout']
            day = op['exit_at'][:10]
            daily[day] = daily.get(day, 0) + op['profit']

    for _, game, contract, index, state, reference, indicators, entry, bars, market_odd in sorted(pending, key=lambda p: (p[0], p[1].game_id)):
        ts, price, volume, entry_odd, entry_state, entry_indicators = entry
        settle_until(ts)
        if config.stop_red_daily and daily.get(ts.date().isoformat(), 0) <= -config.stop_red_daily:
            counts['bank_rejected'] += 1
            continue
        stake = config.stake if config.stake_mode == 'FIXED_USDC' else bankroll * config.stake / 100
        if stake <= 0:
            counts['bank_rejected'] += 1
            continue
        order = quote_order(stake, price, config.order_type, config.min_policy,
                            config.builder_fee_pct, exchange_fee_rate=config.fee_rate)
        if order is None:
            counts['min_rejected'] += 1
            continue
        if order.shares > volume:
            counts['volume_rejected'] += 1
            continue
        cost = order.stake + order.fee
        if cost > bankroll:
            counts['bank_rejected'] += 1
            continue
        exit_fill, exit_attempted = _exit(game, bars, contract, entry, config)
        exit_fee = 0.0
        exit_price = float(contract.winning_index == index)
        exit_at = contract.resolved_at
        exit_reason = 'SETTLEMENT'
        if exit_fill and order.shares <= exit_fill[2] and exit_fill[0] < exit_at:
            exit_at, exit_price, _ = exit_fill
            exit_fee = trade_fee(order.shares, exit_price, 'TAKER', config.builder_fee_pct,
                                 exchange_fee_rate=config.fee_rate)
            exit_reason = config.exit_mode
        elif exit_attempted:
            exit_reason = 'SETTLEMENT_EXIT_NOT_EXECUTED'
        elif config.exit_mode != 'SETTLEMENT':
            exit_reason = 'SETTLEMENT_RULE_NOT_TRIGGERED'
        if exit_at < ts:
            continue
        payout = order.shares * exit_price - exit_fee
        if config.order_type == 'MAKER' and config.maker_adverse_pct and payout > cost:
            # Retrospective adverse-selection sensitivity, removing profitable hypothetical fills.
            import hashlib
            bucket = int(hashlib.sha256(contract.market_id.encode()).hexdigest()[:8], 16) / 2**32
            if bucket < config.maker_adverse_pct / 100:
                counts['adverse_rejected'] += 1
                continue
        if exit_reason == 'SETTLEMENT_EXIT_NOT_EXECUTED':
            counts['exit_unfilled'] += 1
        bankroll -= cost
        observed_stats = (as_of(archive.statistics, game.game_id, config.statistics_provider,
                                ts, config.max_state_age_min)
                          if config.statistics_provider else {})
        op = {'game_id': game.game_id, 'game': game.title, 'league': ARCHIVE_LEAGUE,
              'market_id': contract.market_id, 'condition_id': contract.condition_id,
              'market': contract.market, 'selection': contract.label_first if index == 0 else contract.label_second,
              'minute': entry_state.minute, 'signal_minute': state.minute,
              'score': f'{entry_state.score_h}-{entry_state.score_a}',
              'signal_at': state.ts.isoformat(), 'entry_at': ts.isoformat(), 'exit_at': exit_at.isoformat(),
              'observed_price': reference.close, 'price': price, 'odd': entry_odd,
              'selection_odd': 1 / price, 'market_odd_at_signal': market_odd,
              'lay_equivalent_odd': 1 / (1-price) if config.side == 'LAY' else None,
              'volume_contracts': volume, 'signal_volume_contracts': reference.volume,
              'exit_price': exit_price, 'exit_reason': exit_reason, 'stake': order.stake, 'shares': order.shares,
              'fees': order.fee + exit_fee, 'payout': payout, 'profit': payout - cost,
              'price_source': ('POLYMARKET_PUBLIC_TRADES' if reference.source == 'POLYMARKET_PUBLIC_TRADES'
                               else 'POLYMARKET_TAPE_1M'), 'execution': 'HYPOTHETICAL',
              'clock_source': 'OpenFootball' if game.game_id.startswith('-') else 'observed',
              'archive_source': reference.source, 'indicators': entry_indicators,
              'signal_indicators': indicators, 'has_live_stats': bool(observed_stats),
              'statistics_provider': config.statistics_provider if observed_stats else None,
              'statistics_availability': ('MODELED' if config.statistics_provider == STATSBOMB_RECONSTRUCTED
                                          else 'DECLARED') if observed_stats else None,
              'statistics_fields': sorted(observed_stats)}
        operations.append(op)
        heappush(opened, (exit_at, len(operations), op))
    limitations = ['Preços de negociações agregados por minuto; fila e livro não observados.',
                   'Execuções hipotéticas. Volume agregado não garante disponibilidade de liquidez.',
                   'Liquidez no filtro representa volume negociado na barra, não profundidade do livro.']
    if not config.statistics_provider or not archive.statistics:
        limitations.append('Nenhum provedor de estatísticas temporais selecionado com dados disponíveis.')
    else:
        limitations.append('Estatísticas dependem da cobertura e disponibilidade temporal do provedor selecionado.')
    source = archive.source
    if any(g.game_id.startswith('-') for g in games):
        source += ' · inclui relógios estimados OpenFootball'
    return {'config': config.model_dump(), 'source': source, 'coverage': counts,
            'operations': sorted(operations, key=lambda op: (op['exit_at'], op['game_id'])),
            'limitations': limitations}
