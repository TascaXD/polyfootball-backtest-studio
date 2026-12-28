"""Damir Devetak, Football Charts, DOI 10.5281/zenodo.23348754, CC BY 4.0."""

import hashlib
from pathlib import Path

import duckdb


def prepare(root: Path):
    source = root / 'charts.csv'
    if hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest() != '0b0a72c2c316e6b7a3f522d2e3fb258f':
        raise ValueError('O arquivo diverge da versão publicada no Zenodo')
    target = root / 'charts_23348754.parquet'
    temp = target.with_suffix('.tmp')
    with duckdb.connect() as db:
        db.read_csv(str(source), all_varchar=True).create_view('raw_charts')
        data = db.sql("""
            WITH parsed AS (
                SELECT *, coalesce(string_split(all_goal_times, ','), []) AS minutes,
                    count(*) OVER (PARTITION BY league, match_date, home_team, away_team) AS copies
                FROM raw_charts
            )
            SELECT *, copies = 1 AND len(minutes) = total_goals::INTEGER
                AND home_goals::INTEGER + away_goals::INTEGER = total_goals::INTEGER
                AND len(list_filter(minutes, lambda x: NOT regexp_full_match(x, '[0-9]+'))) = 0
                AS usable_count, '10.5281/zenodo.23348754' AS source_doi
            FROM parsed
        """)
        data.write_parquet(str(temp), compression='zstd')
        counts = db.read_parquet(str(temp)).aggregate(
            'count(*), count(*) filter(where usable_count), count(distinct league)'
        ).fetchall()[0]
    temp.replace(target)
    return counts


if __name__ == '__main__':
    print(prepare(Path('data')))
