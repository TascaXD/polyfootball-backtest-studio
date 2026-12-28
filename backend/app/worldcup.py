"""Reconstrução retrospectiva com minutos do OpenFootball e intervalo estimado."""

import json
from datetime import UTC, datetime, timedelta

ALIASES = {'Bosnia & Herzegovina': 'Bosnia and Herzegovina', 'Ivory Coast': "Côte d'Ivoire",
           'Czech Republic': 'Czechia', 'Cape Verde': 'Cabo Verde', 'USA': 'United States',
           'Turkey': 'Türkiye', 'Iran': 'IR Iran', 'South Korea': 'Korea Republic'}


def timeline(match):
    clock, offset = match['time'].split(' UTC')
    start = datetime.fromisoformat(match['date'] + 'T' + clock).replace(tzinfo=UTC) - timedelta(hours=int(offset))
    goals = [[int(str(g['minute']).split('+')[0]) for g in match.get(f'goals{i}', [])] for i in (1, 2)]
    def score(minute):
        return [sum(t <= minute for t in side) for side in goals]
    if score(45) != match['score'].get('ht') or score(90) != match['score'].get('ft'):
        return []
    # Acréscimos não são sinais. O placar do intervalo só entra no segundo tempo.
    rows = []
    for minute in range(91):
        elapsed = minute + (15 if minute >= 46 else 0)
        at = start + timedelta(minutes=elapsed)
        phase = 'HT' if minute == 45 else 'FT' if minute == 90 else '1H' if minute < 45 else '2H'
        home, away = score(minute)
        rows.append((int(at.timestamp()) * 10**9, minute, phase, f'{home}-{away}'))
    return rows


def extend_fixtures(conn, root):
    conn.execute("""CREATE TEMP TABLE modeled(game_id BIGINT, ts_recv_ns BIGINT,
                  elapsed INTEGER, period VARCHAR, score VARCHAR)""")
    conn.execute("""CREATE TEMP VIEW combined_states AS
        SELECT game_id, ts_recv_ns, event_state_json, period, score, live FROM s
        UNION ALL SELECT game_id, ts_recv_ns, json_object('elapsed',elapsed)::VARCHAR,
        period, score, period IN ('1H','2H') FROM modeled""")
    path = root / 'wc_open.json'
    if not path.exists():
        return
    events = conn.execute("""SELECT event_id, slug, fixture_key(title),
        epoch(end_time::TIMESTAMPTZ)::BIGINT FROM e
        WHERE regexp_full_match(slug,'fifwc-[a-z]+-[a-z]+-2026-..-..')
        AND event_id NOT IN (SELECT event_id FROM linked)""").fetchall()
    used = set()
    for match in json.loads(path.read_text(encoding='utf8'))['matches']:
        teams = [ALIASES.get(match[k], match[k]) for k in ('team1', 'team2')]
        rows = timeline(match)
        if not rows:
            continue
        found = [e for e in events if e[2] == ' vs. '.join(teams) and e[3] == rows[0][0] // 10**9]
        if len(found) != 1 or found[0][0] in used:
            continue
        event, slug, title, _ = found[0]
        used.add(event)
        gid = -int(event)
        conn.execute("""INSERT INTO linked(game_id,home_team,away_team,first_ns,event_id,slug,title)
                        VALUES (?,?,?,?,?,?,?)""", [gid, *teams, rows[0][0], event, slug, title])
        conn.executemany("INSERT INTO modeled VALUES (?,?,?,?,?)", [(gid, *row) for row in rows])
