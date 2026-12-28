"""Importação opcional dos dois jogos ausentes da referência da Copa."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import httpx

from .ingest import get_bytes
from .market_archive import fetch_trades

EVENTS = {'third': ('90087009', 'France vs. England', 'fifwc-fra-eng-2026-07-18'),
          'final': ('90087010', 'Spain vs. Argentina', 'fifwc-esp-arg-2026-07-19')}


def markets(event, key):
    gid, title, slug = EVENTS[key]
    if (str(event['gameId']), event['title'], event['slug']) != (gid, title, slug):
        raise ValueError('Evento divergente')
    home, away = title.split(' vs. ')
    labels = {f'Will {home} win on {slug[-10:]}?': 'HOME',
              f'Will {away} win on {slug[-10:]}?': 'AWAY',
              f'Will {title} end in a draw?': 'DRAW'}
    for m in event['markets']:
        if m['question'] not in labels or m.get('umaResolutionStatus') != 'resolved' or not m['closed']:
            continue
        prices = json.loads(m['outcomePrices'])
        if sorted(prices) != ['0', '1'] or json.loads(m['outcomes']) != ['Yes', 'No']:
            continue
        yield m, labels[m['question']], prices.index('1')


def attach(conn, root, games, contracts, candles, tape):
    from .dataset import Contract, Game, Snapshot

    for key, (gid, title, _) in EVENTS.items():
        path = root / f'wc_{key}_gamma.json'
        if gid in games or not path.exists():
            continue
        event = json.loads(path.read_bytes())
        rows = conn.execute("""SELECT to_timestamp(ts_recv_ns/1e9),
            try_cast(regexp_extract(json_extract_string(event_state_json,'$.elapsed'),'^[0-9]+') AS INTEGER),
            period,try_cast(split_part(score,'-',1) AS INTEGER),try_cast(split_part(score,'-',2) AS INTEGER),live
            FROM s WHERE game_id=? AND home_team || ' vs. ' || away_team=?
            ORDER BY ts_recv_ns""", [int(gid), title]).fetchall()
        if not rows or abs((rows[0][0] - datetime.fromisoformat(event['startTime'])).total_seconds()) >= 7200:
            continue
        end = max((r[0] for r in rows if r[2] in ('1H', '2H')), default=rows[0][0])
        for m, side, winner in markets(event, key):
            first, second = json.loads(m['clobTokenIds'])
            bars = {t: [b for b in tape.get(t, []) if rows[0][0] <= b.ts <= end]
                    for t in (first, second)}
            if not any(bars.values()):
                continue
            games[gid] = Game(gid, title, rows[0][0], tuple(Snapshot(*r) for r in rows))
            contracts.append(Contract(str(m['id']), gid, 'MATCH_ODDS_' + side, m['question'],
                                      m['conditionId'], first, second, 'Yes', 'No', winner,
                                      datetime.fromisoformat(m['closedTime'])))
            candles.update(bars)


def download(root):
    with httpx.Client(trust_env=False) as client:
        for key, (_, _, slug) in EVENTS.items():
            path = root / f'wc_{key}_gamma.json'
            if not path.exists():
                path.write_bytes(get_bytes(client, 'https://gamma-api.polymarket.com/events/slug/' + slug))
            event = json.loads(path.read_bytes())
            for m, side, _ in markets(event, key):
                db = root / 'market_evidence.sqlite'
                last = None
                if db.exists():
                    with sqlite3.connect(db) as con:
                        last = con.execute("SELECT payload FROM evidence WHERE kind='recent_trades_page' "
                                           "AND asset=? ORDER BY rowid DESC LIMIT 1",
                                           (m['conditionId'],)).fetchone()
                cursor = json.loads(last[0])['pagination'].get('next_cursor') if last else None
                if last and not cursor:
                    continue
                print(key, side, fetch_trades(client, db, m['conditionId'], 500, 10, cursor), flush=True)


if __name__ == '__main__':
    download(Path('data'))
