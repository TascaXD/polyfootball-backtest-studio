"""Concilia temporadas europeias por calendário, sem usar o resultado para vincular."""

import argparse
import hashlib
import json
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import duckdb
import httpx

from .ingest import EURO_SEASONS, get_bytes
from .source_registry import Fixture, import_rows, parse_json, registry_summary

LEAGUES = {'E0': 'en', 'D1': 'de', 'SP1': 'es', 'I1': 'it', 'F1': 'fr'}


def calendars(rows):
    result = defaultdict(set)
    for row in rows:
        result[row.home].add((row.day, 'home'))
        result[row.away].add((row.day, 'away'))
    return result


def aliases_for(reference, incoming):
    """Exige calendário quase idêntico e correspondência única nos dois sentidos."""
    base = calendars(reference)
    candidates = defaultdict(list)
    reverse = defaultdict(list)
    for name, days in calendars(incoming).items():
        for team, other in base.items():
            if len(days & other) >= max(25, max(len(days), len(other)) - 3):
                candidates[name].append(team)
                reverse[team].append(name)
    return {name: teams[0] for name, teams in candidates.items()
            if len(teams) == 1 and len(reverse[teams[0]]) == 1}


def reconcile(con, registry, league, season, path):
    source = con.execute("""
        SELECT match_id, cast(kickoff_utc AS DATE), home_team, away_team, ft_home, ft_away
        FROM matches WHERE source='football_data' AND league_id=? AND season=?
        AND kickoff_utc IS NOT NULL ORDER BY match_id
    """, [league, season]).fetchall()
    if not source:
        raise ValueError('Sem referência Football-Data para esta temporada')
    reference = [Fixture(mid, day.isoformat(), home, away, h, a, 'regulation')
                 for mid, day, home, away, h, a in source]
    raw = path.read_bytes()
    checksum = hashlib.sha256(raw).hexdigest()
    document = json.loads(raw)
    for item in document['matches']:
        if isinstance(item.get('score'), list):
            item['score'] = {'ft': item['score']}
    incoming = parse_json(json.dumps(document).encode(), 'openfootball')
    aliases = aliases_for(reference, incoming)
    valid = [row for row in incoming if row.home in aliases and row.away in aliases]
    digest = hashlib.sha256(json.dumps(source, default=str).encode()).hexdigest()
    import_rows(registry, 'football_data_uk', league, season, reference, digest)
    counts = import_rows(registry, 'openfootball', league, season, valid, checksum, aliases)
    return {'competition': league, 'season': season, 'rows': len(incoming),
            'excluded': len(incoming) - len(valid), 'aliases': aliases, **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true', help='Baixa somente arquivos ausentes')
    parser.add_argument('--write', action='store_true', help='Grava no catálogo local')
    args = parser.parse_args()
    root = Path('data')
    db = root / 'source_registry.sqlite'
    results = []
    with (duckdb.connect(str(root / 'backtest.duckdb'), read_only=True) as con,
          closing(sqlite3.connect(db if args.write else ':memory:')) as registry,
          httpx.Client(trust_env=False) as client):
        if not args.write and db.exists():
            with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as original:
                original.backup(registry)
        for season in EURO_SEASONS:
            for league, code in LEAGUES.items():
                path = root / f'openfootball_{code}_{season}.json'
                if not path.exists() and args.download:
                    url = ('https://raw.githubusercontent.com/openfootball/football.json/'
                           f'master/20{season[:2]}-{season[2:]}/{code}.1.json')
                    try:
                        raw = get_bytes(client, url, attempts=1)
                        if not json.loads(raw).get('matches'):
                            raise ValueError('Calendário ausente')
                        with path.open('xb') as stream:
                            stream.write(raw)
                    except httpx.HTTPError as error:
                        print(league, season, str(error))
                        if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429:
                            raise
                        continue
                    time.sleep(0.5)
                if path.exists():
                    result = reconcile(con, registry, league, season, path)
                    results.append(result)
                    print(league, season, {k: v for k, v in result.items() if k != 'aliases'})
    if args.write:
        (root / 'openfootball_calendar.json').write_text(json.dumps(results, indent=2), encoding='utf8')
        print(registry_summary(db))


if __name__ == '__main__':
    main()
