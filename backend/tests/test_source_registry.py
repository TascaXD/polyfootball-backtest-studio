import json
import sqlite3

import pytest

from backend.app.source_registry import (
    Fixture,
    import_rows,
    parse_football_data,
    parse_json,
    quality,
    read_source,
    registry_summary,
)


def test_local_sources_reconcile_and_preserve_revisions(tmp_path):
    db = tmp_path / 'registry.sqlite'
    open_rows = parse_json(json.dumps({'matches': [{'date': '2024-01-01', 'team1': 'São Paulo',
        'team2': 'Santos', 'score': {'ft': [2, 1]}}]}).encode(), 'openfootball')
    assert import_rows(db, 'openfootball', 'BRA', '2024', open_rows, 'a')['created'] == 1
    other = [Fixture('42', '2024-01-01', 'Sao Paulo', 'Santos', 2, 1, 'regulation', {'shots_home': 10})]
    assert import_rows(db, 'football_data_uk', 'BRA', '2024', other, 'b')['linked'] == 1
    assert import_rows(db, 'football_data_uk', 'BRA', '2024', other, 'b')['unchanged'] == 1
    revised = [Fixture('42', '2024-01-01', 'Sao Paulo', 'Santos', 1, 1, 'regulation')]
    import_rows(db, 'football_data_uk', 'BRA', '2024', revised, 'c')
    assert next(r for r in quality(db) if r['score_kind'] == 'regulation')['status'] == 'divergent'
    assert registry_summary(db)['fixtures'] == 1
    changed_id = [Fixture('99', '2024-01-01', 'Sao Paulo', 'Santos', 2, 1, 'regulation')]
    assert import_rows(db, 'football_data_uk', 'BRA', '2024', changed_id, 'd')['conflict'] == 1
    assert registry_summary(db)['unresolved'] == 1


def test_no_implicit_score_type_comparison_and_aliases(tmp_path):
    db = tmp_path / 'r.sqlite'
    a = [Fixture('1', '2024-01-01', 'A FC', 'B', 1, 0, 'regulation')]
    b = [Fixture('2', '2024-01-01', 'A', 'B', 2, 0, 'reported')]
    import_rows(db, 'openfootball', 'X', '1', a, 'a')
    assert import_rows(db, 'statsbomb', 'X', '1', b, 'b', {'A FC': 'A'})['linked'] == 0
    # Aliases must be established before the first import.
    with sqlite3.connect(':memory:') as con:
        import_rows(con, 'openfootball', 'X', '1', a, 'a', {'A FC': 'A'})
        import_rows(con, 'statsbomb', 'X', '1', b, 'b', {'A FC': 'A'})
        assert con.execute('SELECT count(*) FROM fixtures').fetchone()[0] == 1


def test_csv_and_invalid_inputs(tmp_path):
    rows = parse_football_data(b'Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS\n01/01/2024,A,B,2,1,9,8\n')
    assert rows[0].metrics == {'shots_home': 9, 'shots_away': 8}
    with pytest.raises(ValueError):
        Fixture('x', '2024-01-01', 'A', 'B', -1, 0, 'regulation')
    path = tmp_path / 'x.json'
    path.write_text('{"matches": []}', encoding='utf-8')
    with pytest.raises(ValueError):
        read_source(path, 'api_football')


def test_wyscout_uses_sides_and_team_ids():
    matches = [{'wyId': 12, 'dateutc': '2018-01-01 12:00:00', 'competitionId': 1, 'seasonId': 2,
                'teamsData': {'2': {'side': 'away', 'teamId': 2, 'score': 1},
                              '1': {'side': 'home', 'teamId': 1, 'score': 2}}}]
    teams = [{'wyId': 2, 'name': 'B'}, {'wyId': 1, 'name': 'A'}]
    row = parse_json(json.dumps(matches).encode(), 'wyscout', teams)[0]
    assert (row.home, row.away, row.home_score, row.away_score, row.score_kind) == ('A', 'B', 2, 1, 'reported')
    with pytest.raises(ValueError):
        parse_json(json.dumps(matches).encode(), 'wyscout')


def test_multiseason_csv_requires_explicit_scope():
    raw = b'Season,Date,Home,Away,HG,AG\n2020,01/01/2021,A,B,2,1\n2021,01/02/2021,C,D,0,0\n'
    with pytest.raises(ValueError):
        parse_football_data(raw)
    assert len(parse_football_data(raw, '2020')) == 1
