"""Read-only adapter for the public TickFoundry World Cup archive."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import duckdb


@dataclass(frozen=True)
class Snapshot:
    ts: datetime
    minute: int | None
    period: str
    score_h: int | None
    score_a: int | None
    live: bool


@dataclass(frozen=True)
class Candle:
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    source: str


@dataclass(frozen=True)
class Contract:
    market_id: str
    game_id: str
    market: str
    question: str
    condition_id: str
    token_first: str
    token_second: str
    label_first: str
    label_second: str
    winning_index: int
    resolved_at: datetime


@dataclass(frozen=True)
class Game:
    game_id: str
    title: str
    start: datetime
    snapshots: tuple[Snapshot, ...]


@dataclass
class Archive:
    games: dict[str, Game]
    contracts: list[Contract]
    candles: dict[str, list[Candle]]
    source: str = "TickFoundry/Kaggle World Cup 2026 v2"
    statistics: tuple = field(default_factory=tuple)


REQUIRED = {
    "s": "copa2026_sports_state.parquet",
    "e": "copa2026_reference_events.csv",
    "m": "copa2026_reference_markets.csv",
    "o": "copa2026_outcomes.csv",
    "t": "copa2026_reference_tokens.csv",
    "p": "copa2026_candles_1m_tape.parquet",
}

MARKETS = (
    'MATCH_ODDS_HOME', 'MATCH_ODDS_DRAW', 'MATCH_ODDS_AWAY',
    *(f'OVER_{line}_5_FT' for line in range(9)),
    *(f'OVER_{line}_5_HT' for line in range(3)),
    *(f'OVER_{line}_5_2H' for line in range(3)),
)


def _link_fixtures(conn):
    # The provider alternates both spellings even within a single event.
    # Keep the raw question for audit and normalize only the matching key.
    conn.execute("""
        CREATE TEMP MACRO fixture_key(label) AS
            replace(label, 'Bosnia-Herzegovina', 'Bosnia and Herzegovina')
    """)
    conn.execute("""
        CREATE TEMP TABLE linked AS
        WITH fixtures AS (
            SELECT game_id, home_team, away_team, min(ts_recv_ns) AS first_ns
            FROM s GROUP BY ALL
        ), candidates AS (
            SELECT f.*, e.event_id, e.slug, fixture_key(e.title) AS title,
                count(*) OVER (PARTITION BY f.game_id) AS n,
                count(*) OVER (PARTITION BY e.event_id) AS fixture_count
            FROM fixtures f JOIN e
              ON lower(fixture_key(e.title)) = lower(fixture_key(f.home_team || ' vs. ' || f.away_team))
             AND abs(epoch(try_cast(e.end_time AS timestamptz)) - first_ns / 1e9) < 7200
        ) SELECT * FROM candidates WHERE n=1 AND fixture_count=1 ORDER BY first_ns, game_id
    """)


def load_archive(directory: Path | str = "data", limit: int | None = None) -> Archive:
    """Link unambiguous exact fixtures; preserve source timestamps and token identifiers."""
    root = Path(directory)
    missing = [name for name in REQUIRED.values() if not (root / name).is_file()]
    if missing:
        raise FileNotFoundError("Arquivos públicos ausentes: " + ", ".join(missing))
    with duckdb.connect() as conn:
        conn.execute("SET TimeZone='UTC'")
        for alias, filename in REQUIRED.items():
            path = str(root / filename)
            relation = (
                conn.read_parquet(path) if filename.endswith(".parquet")
                else conn.read_csv(path, all_varchar=True)
            )
            relation.create_view(alias)
        _link_fixtures(conn)
        from .worldcup import extend_fixtures

        extend_fixtures(conn, root)
        if limit is not None:
            if limit < 1:
                raise ValueError("O limite deve ser positivo")
            conn.execute("DELETE FROM linked WHERE game_id NOT IN "
                         "(SELECT game_id FROM linked ORDER BY first_ns, game_id LIMIT ?)", [limit])
        rows = conn.execute("""
            SELECT cast(s.game_id AS varchar), l.title,
                to_timestamp(s.ts_recv_ns / 1e9),
                try_cast(regexp_extract(json_extract_string(event_state_json, '$.elapsed'),
                    '^[0-9]+') AS integer), s.period,
                try_cast(split_part(s.score, '-', 1) AS integer),
                try_cast(split_part(s.score, '-', 2) AS integer), s.live
            FROM combined_states s JOIN linked l USING(game_id)
            ORDER BY s.game_id, s.ts_recv_ns
        """).fetchall()
        grouped: dict[str, list[Snapshot]] = {}
        titles = {}
        for game_id, title, ts, minute, period, home, away, live in rows:
            titles[game_id] = title
            grouped.setdefault(game_id, []).append(Snapshot(ts, minute, period, home, away, live))
        games = {key: Game(key, titles[key], values[0].ts, tuple(values))
                 for key, values in grouped.items()}
        contracts = [Contract(*row) for row in conn.execute("""
            WITH market_keys AS (
                SELECT * EXCLUDE (question), question AS raw_question, fixture_key(question) AS question FROM m
            ), selected AS (
                SELECT cast(l.game_id AS varchar) AS game_id, m.*,
                    CASE
                      WHEN starts_with(m.question, l.title) AND regexp_full_match(
                            substr(m.question, length(l.title) + 1), ': 1st Half O/U [0-2]\\.5')
                          THEN 'OVER_' || regexp_extract(m.question, 'O/U ([0-2])\\.5$', 1) || '_5_HT'
                      WHEN starts_with(m.question, l.title) AND regexp_full_match(
                            substr(m.question, length(l.title) + 1), ': 2nd Half O/U [0-2]\\.5')
                          THEN 'OVER_' || regexp_extract(m.question, 'O/U ([0-2])\\.5$', 1) || '_5_2H'
                      WHEN starts_with(m.question, l.title) AND regexp_full_match(
                            substr(m.question, length(l.title) + 1), ': O/U [0-8]\\.5')
                          THEN 'OVER_' || regexp_extract(m.question, 'O/U ([0-8])\\.5$', 1) || '_5_FT'
                      WHEN m.question = 'Will ' || l.home_team || ' win on ' || right(l.slug,10) || '?'
                           THEN 'MATCH_ODDS_HOME'
                      WHEN m.question = 'Will ' || l.away_team || ' win on ' || right(l.slug,10) || '?'
                           THEN 'MATCH_ODDS_AWAY'
                      WHEN m.question = 'Will ' || l.title || ' end in a draw?' THEN 'MATCH_ODDS_DRAW'
                    END AS market
                FROM linked l JOIN e ON e.slug IN (l.slug, l.slug || '-more-markets')
                JOIN market_keys m ON m.event_id = e.event_id
            ) SELECT m.market_id, m.game_id, m.market, m.raw_question, m.condition_id,
                m.yes_token_id, m.no_token_id,
                json_extract_string(o.outcome_labels, '$[0]'),
                json_extract_string(o.outcome_labels, '$[1]'),
                try_cast(o.winning_index AS integer), try_cast(o.closed_time AS timestamptz)
            FROM selected m JOIN o USING(market_id, condition_id)
            JOIN t a ON a.token_id=m.yes_token_id AND a.condition_id=m.condition_id
                   AND a.outcome_code='YES'
            JOIN t b ON b.token_id=m.no_token_id AND b.condition_id=m.condition_id
                   AND b.outcome_code='NO'
            WHERE m.market IS NOT NULL AND o.is_resolved='True'
              AND try_cast(o.winning_index AS integer) IN (0,1)
              AND try_cast(o.closed_time AS timestamptz) IS NOT NULL
              AND ((starts_with(m.market,'MATCH_ODDS_') AND lower(json_extract_string(o.outcome_labels,'$[0]'))='yes'
                      AND lower(json_extract_string(o.outcome_labels,'$[1]'))='no')
                   OR (starts_with(m.market,'OVER_') AND lower(json_extract_string(o.outcome_labels,'$[0]'))='over'
                      AND lower(json_extract_string(o.outcome_labels,'$[1]'))='under'))
            ORDER BY m.game_id, m.market
        """).fetchall()]
        # Keep only the matched token tape during each observed fixture. No fabricated bars.
        conn.execute("CREATE TEMP TABLE wanted(token VARCHAR, start_at TIMESTAMPTZ, end_at TIMESTAMPTZ)")
        windows = []
        for contract in contracts:
            game = games[contract.game_id]
            for token in (contract.token_first, contract.token_second):
                windows.append((token, game.start, game.snapshots[-1].ts))
        if windows:
            conn.executemany("INSERT INTO wanted VALUES (?, ?, ?)", windows)
        candles: dict[str, list[Candle]] = {}
        for token, *bar in conn.execute("""
            SELECT p.token_id, p.ts, p.open, p.high, p.low, p.close, p.volume_contracts, p.source
            FROM p JOIN wanted w ON p.token_id=w.token
             AND p.ts >= w.start_at - INTERVAL '5 minutes' AND p.ts <= w.end_at
            WHERE p.open > 0 AND p.open < 1 AND p.close > 0 AND p.close < 1
               AND p.high <= 1 AND p.low >= 0 AND p.volume_contracts > 0
            ORDER BY p.token_id, p.ts
        """).fetchall():
            candles.setdefault(token, []).append(Candle(*bar))
    from backend.app.market_archive import trade_candles
    from backend.app.temporal_stats import load_snapshots

    # Só acrescenta minutos sem barra no arquivo original. Não inventa preços ou volume.
    wanted_tokens = {t: games[c.game_id] for c in contracts for t in (c.token_first, c.token_second)}
    tape = trade_candles(root / 'market_evidence.sqlite')
    if limit is None and tape:
        from .worldcup_finals import attach
        with duckdb.connect() as finals:
            finals.execute("SET TimeZone='UTC'")
            finals.read_parquet(str(root / REQUIRED['s'])).create_view('s')
            attach(finals, root, games, contracts, candles, tape)
    for token, extra in tape.items():
        if token not in wanted_tokens:
            continue
        existing = candles.setdefault(token, [])
        occupied = {bar.ts for bar in existing}
        game = wanted_tokens[token]
        existing.extend(bar for bar in extra if bar.ts not in occupied
                        and game.start <= bar.ts <= game.snapshots[-1].ts)
        existing.sort(key=lambda bar: bar.ts)

    return Archive(games, contracts, candles, statistics=load_snapshots(root / 'statistics.sqlite'))
