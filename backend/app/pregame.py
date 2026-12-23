"""Pesquisa pré-jogo com odds de fechamento Football-Data, sem livro de ofertas."""

from pathlib import Path
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PregameConfig(BaseModel):
    model_config = ConfigDict(extra='forbid')
    selection: Literal['HOME', 'DRAW', 'AWAY'] = 'HOME'
    min_odd: float = Field(1.01, ge=1.01, le=100, allow_inf_nan=False)
    max_odd: float = Field(100, ge=1.01, le=100, allow_inf_nan=False)
    stake: float = Field(5, gt=0, le=1_000_000, allow_inf_nan=False)
    league: str = Field('', max_length=100)
    start: str = ''
    end: str = ''

    @model_validator(mode='after')
    def valid(self):
        from datetime import date
        if self.min_odd > self.max_odd:
            raise ValueError('Faixa de odds invertida')
        for value in (self.start, self.end):
            if value:
                date.fromisoformat(value)
        if self.start and self.end and self.start > self.end:
            raise ValueError('Período invertido')
        return self


def _connect(path):
    return duckdb.connect(str(path), read_only=True)


def inventory(path: Path):
    if not path.exists():
        return {'games': 0, 'leagues': []}
    with _connect(path) as con:
        rows = con.execute('''SELECT league_name, count(*) FROM matches
            WHERE source='football_data' AND close_odd_home > 1 AND close_odd_draw > 1
            AND close_odd_away > 1 AND ft_home IS NOT NULL AND ft_away IS NOT NULL
            AND kickoff_utc IS NOT NULL GROUP BY league_name ORDER BY league_name''').fetchall()
    return {'games': sum(n for _, n in rows), 'leagues': [name for name, _ in rows if name]}


def simulate_pregame(path: Path, config: PregameConfig):
    if not path.exists():
        raise ValueError('Base pré-jogo indisponível')
    with _connect(path) as con:
        rows = con.execute('''SELECT match_id, kickoff_utc, league_name, home_team, away_team,
            ft_home, ft_away, close_odd_home, close_odd_draw, close_odd_away FROM matches
            WHERE source='football_data' AND kickoff_utc IS NOT NULL
            AND ft_home IS NOT NULL AND ft_away IS NOT NULL
            AND close_odd_home > 1 AND close_odd_draw > 1 AND close_odd_away > 1
            ORDER BY kickoff_utc, match_id''').fetchall()
    operations, curve = [], []
    total = 0.0
    index = {'HOME': 0, 'DRAW': 1, 'AWAY': 2}[config.selection]
    for mid, kickoff, league, home, away, h, a, *odds in rows:
        day = kickoff.date().isoformat()
        if ((config.league and league != config.league) or (config.start and day < config.start)
                or (config.end and day > config.end) or not config.min_odd <= odds[index] <= config.max_odd):
            continue
        outcome = 0 if h > a else 1 if h == a else 2
        profit = config.stake * (odds[index] - 1) if outcome == index else -config.stake
        total += profit
        operations.append({'id': mid, 'date': day, 'league': league, 'game': f'{home} × {away}',
                           'score': f'{h}-{a}', 'odd': odds[index], 'profit': round(profit, 4)})
        curve.append(round(total, 4))
    count = len(operations)
    wins = sum(op['profit'] > 0 for op in operations)
    stride = max(1, (count + 299) // 300)
    sampled = [{'operation': i + 1, 'profit': curve[i]} for i in range(0, count, stride)]
    if count and sampled[-1]['operation'] != count:
        sampled.append({'operation': count, 'profit': curve[-1]})
    return {'count': count, 'wins': wins, 'profit': round(total, 4),
            'yield_pct': round(total / (count * config.stake) * 100, 2) if count else None,
            'curve': sampled, 'operations': operations[-100:],
            'source': 'Football-Data · odds de fechamento',
            'limitations': 'Simulação indicativa de aposta BACK pré-jogo, sem comissão, liquidez ou execução comprovada. Não representa Polymarket ou Layback.'}
