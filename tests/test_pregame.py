import duckdb
import pytest
from pydantic import ValidationError

from backend.app.pregame import PregameConfig, inventory, simulate_pregame


def test_pregame_uses_real_closing_odds_and_filters(tmp_path):
    path = tmp_path / 'football.duckdb'
    with duckdb.connect(str(path)) as con:
        con.execute('''CREATE TABLE matches (match_id VARCHAR, kickoff_utc TIMESTAMP,
            league_name VARCHAR, home_team VARCHAR, away_team VARCHAR, ft_home INTEGER,
            ft_away INTEGER, close_odd_home DOUBLE, close_odd_draw DOUBLE,
            close_odd_away DOUBLE, source VARCHAR)''')
        con.execute("""INSERT INTO matches VALUES
            ('1','2024-01-01','Liga','A','B',2,0,2,3,4,'football_data'),
            ('2','2024-01-02','Liga','C','D',0,1,2.5,3,3,'football_data'),
            ('3','2024-01-03','Liga','E','F',0,0,NULL,3,3,'football_data')""")
    assert inventory(path)['games'] == 2
    result = simulate_pregame(path, PregameConfig(stake=10))
    assert result['count'] == 2 and result['profit'] == 0 and result['wins'] == 1
    assert simulate_pregame(path, PregameConfig(selection='AWAY', start='2024-01-02', stake=10))['profit'] == 20
    assert simulate_pregame(path, PregameConfig(league='Outra'))['yield_pct'] is None


def test_invalid_pregame_configuration():
    with pytest.raises(ValidationError):
        PregameConfig(min_odd=4, max_odd=2)
    with pytest.raises(ValidationError):
        PregameConfig(selection='LAY')


def test_launcher_rejects_stale_server(monkeypatch):
    from backend.app import launch

    class Response:
        status_code = 200

        def json(self):
            return {'app_id': 'polyfootball-studio', 'mode': 'offline_research', 'status': 'ok'}

    monkeypatch.setattr(launch.httpx, 'get', lambda *args, **kwargs: Response())
    assert not launch._is_polyfootball()
