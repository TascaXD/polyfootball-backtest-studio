"""Catálogo incremental de futebol, com preços observados e calendário conciliado."""

import argparse
import json
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from .ingest import get_bytes, price_history

GAMMA = 'https://gamma-api.polymarket.com/markets/keyset'


def write(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
    tmp.replace(path)


def load_catalog(root):
    path = Path(root) / 'league_catalog.json'
    return json.loads(path.read_bytes()) if path.exists() else []


def observed_states(root, catalog):
    from .dataset import Snapshot

    path = Path(root) / 'market_evidence.sqlite'
    if not path.exists():
        return {}
    by_id = {g['game_id']: g for g in catalog}
    states = {}
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        rows = db.execute("SELECT received_at,payload FROM evidence WHERE source='polymarket' "
                          "AND kind='stream_sports' ORDER BY received_at")
        for received, raw in rows:
            message = json.loads(raw)['message']
            gid = str(message.get('gameId', message.get('game_id')))
            game = by_id.get(gid)
            if not game or message.get('slug') != game['slug']:
                continue
            if message.get('period') not in ('1H', '2H', 'HT', 'FT', 'VFT'):
                continue
            score = re.fullmatch(r'(\d+)-(\d+)', str(message.get('score')))
            minute = re.match(r'^(\d+)', str(message.get('elapsed')))
            ts = datetime.fromisoformat(received)
            start = datetime.fromisoformat(game['start'])
            if not score or not start - timedelta(minutes=5) <= ts <= start + timedelta(hours=4):
                continue
            period = message['period']
            live = message.get('live') is True and period in ('1H', '2H')
            if live and not minute:
                continue
            states.setdefault(gid, []).append(Snapshot(
                ts, int(minute[1]) if minute else None, period, int(score[1]), int(score[2]), live))
    return {gid: rows for gid, rows in states.items()
            if sum(s.live for s in rows) >= 2 and rows[-1].period in ('FT', 'VFT')
            and all(a.ts < b.ts for a, b in zip(rows, rows[1:]))}


def attach(root, games, contracts, candles):
    """Admite somente estados observados e negócios com volume, por token."""
    from .dataset import Contract, Game
    from .market_archive import trade_candles

    catalog = load_catalog(root)
    states = observed_states(root, catalog)
    if not states:
        return
    tape = trade_candles(Path(root) / 'market_evidence.sqlite')
    for game in catalog:
        gid = game['game_id']
        if gid in games or gid not in states:
            continue
        snapshots = states[gid]
        start = datetime.fromisoformat(game['start'])
        for m in game['markets']:
            tokens = (m['token'], m['other_token'])
            bars = {token: [b for b in tape.get(token, []) if start <= b.ts < snapshots[-1].ts]
                    for token in tokens}
            if not any(bars.values()):
                continue
            games[gid] = Game(gid, game['title'], start, tuple(snapshots))
            contracts.append(Contract(m['id'], gid, 'MATCH_ODDS_' + m['side'], m['question'],
                                      m['condition'], *tokens, 'Yes', 'No', m['winner'],
                                      datetime.fromisoformat(m['closed'])))
            candles.update(bars)


def inventory(root):
    catalog = load_catalog(root)
    priced = [g for g in catalog if any(m.get('bars') for m in g['markets'])]
    states = observed_states(root, catalog)
    return {'games': len(catalog), 'leagues': len({g['league'] for g in catalog}),
            'priced_games': len(priced), 'priced_leagues': len({g['league'] for g in priced}),
            'bars': sum(len(m.get('bars', [])) for g in catalog for m in g['markets']),
            'observed_games': len(states)}


def parse_market(row):
    if row.get('sportsMarketType') != 'moneyline' or not row.get('closed'):
        return None
    event = row['events'][0]
    title, slug = event['title'], event['slug']
    if not event.get('gameId') or title.count(' vs. ') != 1 or not event.get('startTime'):
        return None
    if not re.fullmatch(r'[a-z0-9]+-[a-z0-9]+-[a-z0-9]+-\d{4}-\d\d-\d\d', slug):
        return None
    home, away = title.split(' vs. ')
    labels = {f'Will {home} win on {slug[-10:]}?': 'HOME',
              f'Will {away} win on {slug[-10:]}?': 'AWAY',
              f'Will {title} end in a draw?': 'DRAW'}
    side = labels.get(row['question'])
    prices = json.loads(row['outcomePrices'])
    tokens = json.loads(row['clobTokenIds'])
    if not side or sorted(prices) != ['0', '1'] or json.loads(row['outcomes']) != ['Yes', 'No']:
        return None
    if len(tokens) != 2 or len(set(tokens)) != 2 or not all(t.isdecimal() for t in tokens):
        return None
    start = datetime.fromisoformat(event['startTime'])
    if start != datetime.fromisoformat(row['gameStartTime']):
        return None
    league = event['series'][0]['title']
    game = {'game_id': str(event['gameId']), 'title': title, 'start': start.isoformat(),
            'league': league, 'slug': slug, 'markets': []}
    market = {'side': side, 'token': tokens[0], 'other_token': tokens[1],
              'condition': row['conditionId'], 'winner': prices.index('1'),
              'id': str(row['id']), 'question': row['question'], 'closed': row['closedTime']}
    return game, market


def discover(root, client, pages):
    catalog = {g['game_id']: g for g in load_catalog(root)}
    cursor = None
    seen = set()
    for index in range(pages):
        params = {'tag_id': 100350, 'sports_market_types': 'moneyline', 'closed': 'true',
                  'limit': 100, 'order': 'endDate', 'ascending': 'false'}
        if cursor:
            params['after_cursor'] = cursor
        result = json.loads(get_bytes(client, GAMMA, params=params))
        for row in result['markets']:
            try:
                parsed = parse_market(row)
            except (KeyError, IndexError, TypeError, ValueError):
                continue
            if not parsed:
                continue
            game, market = parsed
            current = catalog.setdefault(game['game_id'], game)
            if current['slug'] != game['slug'] or current['start'] != game['start']:
                continue
            if not any(m['side'] == market['side'] for m in current['markets']):
                current['markets'].append(market)
        cursor = result.get('next_cursor')
        if not cursor or cursor in seen:
            break
        seen.add(cursor)
        if index % 5 == 0:
            write(root / 'league_catalog.json', list(catalog.values()))
        time.sleep(.25)
    write(root / 'league_catalog.json', list(catalog.values()))
    return list(catalog.values())


def prices(root, client, catalog, budget):
    ordered = sorted(catalog, key=lambda g: g['start'], reverse=True)
    counts = Counter()
    ranked = []
    for game in ordered:
        ranked.append((counts[game['league']], game))
        counts[game['league']] += 1
    for _, game in sorted(ranked, key=lambda item: item[0]):
        if len(game['markets']) != 3 or sum(m['winner'] == 0 for m in game['markets']) != 1:
            continue
        start = datetime.fromisoformat(game['start'])
        for market in game['markets']:
            if 'bars' in market or budget <= 0:
                continue
            budget -= 1
            try:
                data = price_history(client, market['token'], start.isoformat(),
                                     (start + timedelta(minutes=120)).isoformat())
            except (httpx.HTTPError, ValueError, KeyError):
                continue
            market['bars'] = [[p['timestamp'], p['price']] for p in data['observations']]
            if budget % 10 == 0:
                write(root / 'league_catalog.json', catalog)
            time.sleep(.2)
        if budget <= 0:
            break
    write(root / 'league_catalog.json', catalog)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pages', type=int, default=0)
    parser.add_argument('--prices', type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.pages <= 500 or not 0 <= args.prices <= 3000:
        parser.error('Limites de coleta excedidos')
    root = Path('data')
    with httpx.Client(trust_env=False) as client:
        catalog = discover(root, client, args.pages) if args.pages else load_catalog(root)
        if args.prices:
            prices(root, client, catalog, args.prices)
    print(json.dumps(inventory(root)))


if __name__ == '__main__':
    main()
