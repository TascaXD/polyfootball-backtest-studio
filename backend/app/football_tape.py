"""Coleta seletiva dos contratos conciliados. Prévia offline por padrão."""

import argparse
import json
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .dataset import load_archive
from .market_archive import recent_trades, save


def collect(root, market, budget):
    archive = load_archive(root)
    contracts = {c.condition_id: c for c in archive.contracts if c.market == market}
    if not contracts:
        raise ValueError('Mercado ausente na base')
    db = root / 'market_evidence.sqlite'
    cursors = {}
    if db.exists():
        with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True) as con:
            for asset, cursor in con.execute(
                "SELECT asset,json_extract(payload,'$.pagination.next_cursor') FROM evidence "
                "WHERE kind='recent_trades_page' ORDER BY rowid"
            ):
                cursors[asset] = cursor
    queue = sorted((key for key in contracts if key not in cursors or cursors[key]),
                   key=lambda key: key in cursors)
    result = {'contracts': len(contracts), 'pending': len(queue), 'pages': 0, 'rows': 0}
    with httpx.Client(trust_env=False) as client:
        for key in queue[:budget]:
            contract = contracts[key]
            page = recent_trades(client, key, 500, cursors.get(key))
            pagination = page['pagination']
            cursor = pagination.get('next_cursor')
            if (pagination.get('has_more') and not cursor) or (cursor and cursor == cursors.get(key)):
                raise ValueError('Paginação inconsistente')
            for row in page['data']:
                if row.get('condition_id') != key or row.get('token_id') not in (
                    contract.token_first, contract.token_second
                ):
                    raise ValueError('Negócio incompatível com o contrato')
            save(db, [('polymarket', 'recent_trades_page', key, None,
                       datetime.now(UTC).isoformat(), page)])
            result['pages'] += 1
            result['rows'] += len(page['data'])
            result['pending'] -= int(not cursor)
            time.sleep(.4)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--market', default='MATCH_ODDS_AWAY')
    parser.add_argument('--pages', type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.pages <= 100:
        parser.error('Use de 0 a 100 páginas')
    print(json.dumps(collect(Path('data').resolve(), args.market, args.pages)))
