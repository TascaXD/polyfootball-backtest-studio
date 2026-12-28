"""Arquivo local de evidências públicas. Não transforma preços em execuções."""

import argparse
import bz2
import hashlib
import json
import math
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from .ingest import get_bytes, price_history

SCHEMA = """CREATE TABLE IF NOT EXISTS evidence (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, kind TEXT NOT NULL,
 asset TEXT, observed_at TEXT, received_at TEXT NOT NULL, payload TEXT NOT NULL
); CREATE INDEX IF NOT EXISTS evidence_asset ON evidence(asset, kind, observed_at);"""


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))


def _timestamp(value):
    if value is None:
        return None
    try:
        number = float(value)
        if number > 10**11:
            number /= 1000
        return datetime.fromtimestamp(number, UTC).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _price(value):
    try:
        number = float(value)
        return number if math.isfinite(number) and 0 <= number <= 1 else None
    except (ValueError, TypeError):
        return None


def save(database, records):
    """Importação idempotente e transacional de observações com proveniência."""
    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    inserted = 0
    with sqlite3.connect(path) as con:
        con.executescript(SCHEMA)
        for source, kind, asset, observed, received, payload in records:
            content = _json(payload)
            identity = _json([source, kind, asset, observed, received if observed is None else None, payload])
            key = hashlib.sha256(identity.encode()).hexdigest()
            cursor = con.execute('INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?,?)',
                                 (key, source, kind, asset, observed, received, content))
            inserted += cursor.rowcount
    return inserted


def import_prices(database, document):
    if document.get('source') != 'POLYMARKET_DATA_API_V2':
        raise ValueError('Origem de preços desconhecida')
    asset = str(document.get('token_id', ''))
    if not asset.isdecimal():
        raise ValueError('Token inválido')
    rows = []
    received = datetime.now(UTC).isoformat()
    for item in document.get('observations', []):
        price, ts = _price(item.get('price')), _timestamp(item.get('timestamp'))
        if price is None or ts is None:
            raise ValueError('Observação de preço inválida')
        rows.append(('polymarket', 'price_history', asset, ts, received,
                     {'price': price, 'resolution_seconds': document.get('resolution_seconds'),
                      'execution_evidence': False}))
    return save(database, rows)


def stream_records(lines):
    """Preserva mensagens originais, incluindo deltas e interrupções."""
    for line in lines:
        envelope = json.loads(line)
        received_ns = envelope.get('received_ns')
        if not isinstance(received_ns, int):
            raise TypeError('Horário de recebimento inválido')
        received = datetime.fromtimestamp(received_ns / 1e9, UTC).isoformat()
        kind, payload = envelope.get('kind'), envelope.get('payload')
        if kind != 'message':
            yield 'polymarket', 'session_' + str(kind), None, None, received, envelope
            continue
        messages = payload if isinstance(payload, list) else [payload]
        for message in messages:
            if not isinstance(message, dict):
                continue
            event = message.get('event_type') or ('sports' if 'score' in message else 'unknown')
            asset = message.get('asset_id') or message.get('slug') or message.get('game_id') or message.get('gameId')
            yield ('polymarket', 'stream_' + str(event), str(asset) if asset else None,
                   _timestamp(message.get('timestamp')), received,
                   {'message': message, 'session': envelope.get('session'), 'received_ns': received_ns})


def betfair_records(lines):
    """Importa mensagens de arquivo histórico Betfair autorizado, preservando deltas."""
    received = datetime.now(UTC).isoformat()
    for line in lines:
        message = json.loads(line)
        if not isinstance(message, dict) or not isinstance(message.get('mc', []), list):
            raise TypeError('Mensagem Betfair inválida')
        observed = _timestamp(message.get('pt'))
        for change in message.get('mc', []):
            if not isinstance(change, dict) or not change.get('id'):
                raise ValueError('Mercado Betfair inválido')
            yield ('betfair', 'historical_market_change', str(change['id']), observed,
                   received, {'publish_time': message.get('pt'), 'change': change,
                              'execution_evidence': False})


def layback_records(document):
    """Formato local explícito para odds licenciadas. Campos ausentes ficam ausentes."""
    if not isinstance(document, dict) or document.get('source') != 'LAYBACK_AUTHORIZED':
        raise ValueError('Informe um arquivo Layback autorizado no formato documentado')
    received = datetime.now(UTC).isoformat()
    for item in document.get('observations', []):
        asset = item.get('market_id')
        stamp = item.get('timestamp')
        if not asset or not isinstance(stamp, str):
            raise ValueError('Mercado ou horário ausente')
        parsed = datetime.fromisoformat(stamp)
        if parsed.tzinfo is None:
            raise ValueError('Horário exige fuso')
        for side in ('back', 'lay'):
            value = item.get(side)
            if value is not None and (not isinstance(value, (int, float)) or
                                      not math.isfinite(value) or value <= 1):
                raise ValueError('Odd decimal inválida')
        yield ('layback', 'authorized_odds', str(asset), parsed.astimezone(UTC).isoformat(),
               received, {**item, 'execution_evidence': False})


def summary(database):
    path = Path(database)
    if not path.exists():
        return {'records': 0, 'assets': 0, 'kinds': {}, 'last_received': None}
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as con:
        count, assets, last = con.execute(
            'SELECT COUNT(*), COUNT(DISTINCT asset), MAX(received_at) FROM evidence').fetchone()
        kinds = dict(con.execute('SELECT kind, COUNT(*) FROM evidence GROUP BY kind'))
    return {'records': count, 'assets': assets, 'kinds': kinds, 'last_received': last}


def trade_candles(database):
    """Agrega negócios públicos em barras fechadas. Não infere ofertas nem fila."""
    from collections import defaultdict

    from .dataset import Candle

    path = Path(database)
    if not path.exists():
        return {}
    trades = {}
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as con:
        for (content,) in con.execute("SELECT payload FROM evidence WHERE kind='recent_trades_page'"):
            for row in json.loads(content)['data']:
                asset = row.get('token_id') or row.get('asset_id') or row.get('assetId')
                stamp = _timestamp(row.get('timestamp'))
                price = _price(row.get('price'))
                try:
                    size = float(row['size'])
                except (KeyError, ValueError, TypeError):
                    continue
                tx = row.get('transaction_hash') or row.get('transactionHash')
                if not asset or not stamp or not tx or price is None or not 0 < price < 1 or not math.isfinite(size) or size <= 0:
                    continue
                # Um hash pode conter múltiplos preenchimentos. Preserva preços e tamanhos distintos.
                key = _json([tx, asset, stamp, price, size, row.get('side'),
                             row.get('wallet') or row.get('proxy_wallet')])
                trades[key] = (str(asset), datetime.fromisoformat(stamp), price, size)
    groups = defaultdict(list)
    for asset, ts, price, size in trades.values():
        groups[(asset, ts.replace(second=0, microsecond=0))].append((ts, price, size))
    result = defaultdict(list)
    for (asset, minute), values in sorted(groups.items()):
        # Não há ordem verificável para preços diferentes no mesmo timestamp.
        values.sort()
        first_time, last_time = values[0][0], values[-1][0]
        if any(len({price for ts, price, _ in values if ts == edge}) > 1
               for edge in (first_time, last_time)):
            continue
        prices = [v[1] for v in values]
        result[asset].append(Candle(minute, prices[0], max(prices), min(prices), prices[-1],
                                    sum(v[2] for v in values), 'POLYMARKET_PUBLIC_TRADES'))
    return dict(result)


def snapshot_book(client, token):
    if not str(token).isdecimal():
        raise ValueError('Token inválido')
    book = json.loads(get_bytes(client, 'https://clob.polymarket.com/book',
                                params={'token_id': str(token)}))
    if not isinstance(book, dict) or 'bids' not in book or 'asks' not in book:
        raise ValueError('Livro inválido')
    return book


def recent_trades(client, condition, limit=100, cursor=None):
    if not condition.startswith('0x') or len(condition) != 66 or not 1 <= limit <= 500:
        raise ValueError('Condição ou limite inválido')
    params = {'condition': condition, 'limit': limit}
    if cursor:
        params['cursor'] = cursor
    data = json.loads(get_bytes(client, 'https://data-api.polymarket.com/v2/trades', params=params))
    if not isinstance(data, dict) or not isinstance(data.get('data'), list):
        raise TypeError('Negócios em formato inesperado')
    return data


def fetch_trades(client, database, condition, limit=100, pages=1, cursor=None):
    if not 1 <= pages <= 20:
        raise ValueError('Use de 1 a 20 páginas por execução')
    seen, inserted = {cursor}, 0
    for index in range(pages):
        value = recent_trades(client, condition, limit, cursor)
        now = datetime.now(UTC).isoformat()
        inserted += save(database, [('polymarket', 'recent_trades_page', condition, None, now, value)])
        cursor = value.get('pagination', {}).get('next_cursor')
        if not cursor:
            break
        if cursor in seen:
            raise ValueError('Cursor repetido; páginas já coletadas foram preservadas')
        seen.add(cursor)
        if index + 1 < pages:
            time.sleep(.3)
    return {'pages_saved': inserted, 'more_available': bool(cursor)}


def probe(client):
    """Consulta mínima pública sem gravação ou credenciais."""
    markets = json.loads(get_bytes(client, 'https://gamma-api.polymarket.com/markets',
                                  params={'closed': 'false', 'limit': 1}))
    if not isinstance(markets, list) or not markets:
        return {'gamma': 'no_markets'}
    market = markets[0]
    tokens = market.get('clobTokenIds', [])
    if isinstance(tokens, str):
        tokens = json.loads(tokens)
    result = {'gamma': 'ok'}
    if tokens:
        book = snapshot_book(client, tokens[0])
        result['book'] = {'bids': len(book['bids']), 'asks': len(book['asks'])}
        end = datetime.now(UTC)
        history = price_history(client, tokens[0], (end - timedelta(hours=1)).isoformat(), end.isoformat())
        result['price_history'] = len(history['observations'])
    if market.get('conditionId'):
        trades = recent_trades(client, market['conditionId'], 1)
        result['trades'] = len(trades['data'])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', default='data/market_evidence.sqlite')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('status')
    sub.add_parser('probe')
    local = sub.add_parser('import-stream')
    local.add_argument('file', type=Path)
    prices = sub.add_parser('import-prices')
    prices.add_argument('file', type=Path)
    for name in ('import-betfair', 'import-layback'):
        sub.add_parser(name).add_argument('file', type=Path)
    fetch = sub.add_parser('fetch-prices')
    fetch.add_argument('token')
    fetch.add_argument('start')
    fetch.add_argument('end')
    book = sub.add_parser('book')
    book.add_argument('token')
    trades = sub.add_parser('trades')
    trades.add_argument('condition')
    trades.add_argument('--limit', type=int, default=100)
    trades.add_argument('--pages', type=int, default=1)
    args = parser.parse_args()
    if args.command == 'status':
        result = summary(args.db)
    elif args.command == 'probe':
        with httpx.Client(follow_redirects=False, trust_env=False) as client:
            result = probe(client)
    elif args.command == 'import-stream':
        with args.file.open(encoding='utf-8') as stream:
            result = save(args.db, stream_records(stream))
    elif args.command == 'import-prices':
        result = import_prices(args.db, json.loads(args.file.read_text(encoding='utf-8')))
    elif args.command == 'import-betfair':
        opener = bz2.open if args.file.suffix.lower() == '.bz2' else open
        with opener(args.file, 'rt', encoding='utf-8') as stream:
            result = save(args.db, betfair_records(stream))
    elif args.command == 'import-layback':
        result = save(args.db, layback_records(json.loads(args.file.read_text(encoding='utf-8'))))
    else:
        with httpx.Client(follow_redirects=False, trust_env=False) as client:
            if args.command == 'fetch-prices':
                result = import_prices(args.db, price_history(client, args.token, args.start, args.end))
            elif args.command == 'trades':
                result = fetch_trades(client, args.db, args.condition, args.limit, args.pages)
            else:
                now = datetime.now(UTC).isoformat()
                value = snapshot_book(client, args.token)
                rows = [('polymarket', 'book_snapshot', args.token, None, now, value)]
                result = save(args.db, rows)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
