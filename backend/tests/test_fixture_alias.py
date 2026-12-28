import duckdb

from backend.app.dataset import _link_fixtures


def test_bosnia_alias_preserves_fixture_identity_and_window():
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE s AS SELECT * FROM (VALUES
              (1, 'Bosnia and Herzegovina', 'Qatar', 0),
              (2, 'Qatar', 'Bosnia and Herzegovina', 0),
              (3, 'France', 'England', 0),
              (4, 'France', 'England', 1),
              (5, 'Spain', 'Argentina', 0),
              (6, 'Spain', 'France', 0)
            ) t(game_id,home_team,away_team,ts_recv_ns);
            CREATE TABLE e AS SELECT * FROM (VALUES
              ('a', 'a', 'Bosnia-Herzegovina vs. Qatar', to_timestamp(30)),
              ('b', 'b', 'France vs. England', to_timestamp(30)),
              ('c', 'c', 'Spain vs. Argentina', to_timestamp(7200)),
              ('d', 'd', 'Spain vs. France', to_timestamp(0)),
              ('e', 'e', 'Spain vs. France', to_timestamp(60))
            ) t(event_id,slug,title,end_time)
        """)
        _link_fixtures(con)
        assert con.execute('SELECT game_id, event_id, title FROM linked').fetchall() == [
            (1, 'a', 'Bosnia and Herzegovina vs. Qatar')
        ]
