"""Coleta contínua de estados esportivos e livros CLOB públicos."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .league_expansion import load_catalog
from .market_archive import save, stream_records
from .ws_collector import collect


def tokens(root):
    return sorted({m[field] for game in load_catalog(root) for m in game['markets']
                   for field in ('token', 'other_token') if m.get(field)})


def collect_once(root, channel, duration):
    path = root / 'streams' / f'{channel}-{datetime.now(UTC):%Y%m%d}.jsonl'
    count = collect(channel, [] if channel == 'sports' else tokens(root), path, duration)
    with path.open(encoding='utf8') as rows:
        inserted = save(root / 'market_evidence.sqlite', stream_records(rows))
    return count, inserted


def run(root, duration):
    root.mkdir(parents=True, exist_ok=True)
    while True:
        ids = tokens(root)
        groups = [ids[i:i + 400] for i in range(0, len(ids), 400)]
        with ThreadPoolExecutor(max_workers=len(groups) + 1) as pool:
            jobs = [pool.submit(collect_once, root, 'sports', duration)]
            jobs.extend(pool.submit(collect_market, root, group, duration, number)
                        for number, group in enumerate(groups))
            for job in jobs:
                try:
                    print(job.result(), flush=True)
                except (httpx.HTTPError, OSError, TimeoutError, RuntimeError, ValueError) as exc:
                    print(type(exc).__name__, flush=True)


def collect_market(root, ids, duration, number):
    path = root / 'streams' / f'market-{number}-{datetime.now(UTC):%Y%m%d}.jsonl'
    count = collect('market', ids, path, duration)
    with path.open(encoding='utf8') as rows:
        inserted = save(root / 'market_evidence.sqlite', stream_records(rows))
    return 'market', number, count, inserted


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('data'))
    parser.add_argument('--session-seconds', type=int, default=3600)
    args = parser.parse_args()
    if not 10 <= args.session_seconds <= 86_400:
        parser.error('A sessão deve ter de 10 segundos a 24 horas')
    run(args.root, args.session_seconds)
