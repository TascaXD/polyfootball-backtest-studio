from datetime import datetime

import httpx
import pytest

from backend.app.db import connect
from backend.app.ingest import (
    closed_markets,
    get_bytes,
    import_events,
    import_football,
    normalize_football,
    price_history,
)

EURO = (b"Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5\n"
        b"E0,01/08/25,15:00,Home,Away,2,1,0,1,2,3,4,1.9,2.0\n"
        b"E0,01/03/26,,Other,Visitor,1,0,,,2,,4,,\n")


def test_football_preserves_null_and_converts_utc():
    with connect(":memory:") as con:
        stats = import_football(con, EURO, "E0", "2526")
        assert stats["matches"] == 2
        assert stats["kickoff_missing"] == stats["ht_missing"] == stats["closing_odds_missing"] == 1
        row = con.execute("SELECT kickoff_utc,home_win_prob_pre,close_goal_line, favorite_side "
                          "FROM matches WHERE home_team='Home'").fetchone()
        assert row == (datetime(2025, 8, 1, 14), pytest.approx(6 / 13), None, "HOME")
        assert con.execute("SELECT kickoff_utc,ht_home,close_odd_home FROM matches "
                           "WHERE home_team='Other'").fetchone() == (None, None, None)
        import_football(con, EURO, "E0", "2526")
        assert con.execute("SELECT count(*) FROM matches").fetchone()[0] == 2


def test_brazil_filters_season_and_preserves_absent_ht():
    data = (b"Date,Season,Home,Away,HG,AG,AvgH,AvgD,AvgA\n"
            b"01/05/2023,2023,Home,Away,2,1,2,3,4\n"
            b"01/05/2024,2024,Home,Away,1,1,2,3,4\n")
    rows = normalize_football(data, "BRA", "2024")
    assert len(rows) == 1
    match, provenance = rows[0]
    assert match[8:12] == (None, None, 1, 1)
    assert match[12:15] == (2, 3, 4)
    assert provenance[3] == "AvgH/AvgD/AvgA"


def test_events_idempotent_and_overlap_rejected():
    with connect(":memory:") as con:
        import_football(con, EURO, "E0", "2526")
        match_id = con.execute("SELECT match_id FROM matches WHERE home_team='Home'").fetchone()[0]
        content = (f"match_id,minute,extra_minute,event_type,team_side\n"
                   f"{match_id},45,2,GOAL,HOME\n{match_id},45,2,GOAL,HOME\n").encode()
        assert import_events(con, content, "test")["events"] == 2
        assert con.execute("SELECT event_count FROM match_event_provenance").fetchone() == (2,)
        assert import_events(con, content, "test")["already_imported"]
        with pytest.raises(ValueError, match="Já existem"):
            import_events(con, content + f"{match_id},90,0,GOAL,HOME\n".encode(), "other")
        assert con.execute("SELECT count(*) FROM match_events").fetchone()[0] == 2


def test_public_clients_use_windows_and_exclude_settlement(monkeypatch):
    monkeypatch.setattr("backend.app.ingest.time.sleep", lambda _: None)
    start, end = "2026-01-01T00:00:00Z", "2026-01-01T00:05:00Z"
    stamp = 1767225600

    def handler(request):
        params = request.url.params
        if request.url.path == "/markets":
            assert params["closed"] == "true" and params["tag_id"] == "1"
            assert "end_date_min" in params and "end_date_max" in params
            return httpx.Response(200, json=[{"id": "42"}])
        assert request.url.path == "/v2/prices-history"
        assert params["bucket_seconds"] == "60" and "interval" not in params
        assert int(params["end"]) - int(params["start"]) == 300
        if "cursor" not in params:
            return httpx.Response(200, json={"data": [
                {"timestamp": stamp + 60, "price": .5, "resolution_seconds": 60}],
                "pagination": {"next_cursor": "more"}})
        return httpx.Response(200, json={"data": [
            {"timestamp": stamp + 120, "price": 1, "resolution_seconds": 0}],
            "pagination": {"next_cursor": None}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert closed_markets(client, start, end, 1) == [{"id": "42"}]
        result = price_history(client, "12345", start, end)
        assert result["observations"] == [{"timestamp": stamp + 60, "price": .5}]
        assert result["settlement"][0]["price"] == 1
        assert not result["execution_evidence"]


def test_downloader_retries_and_bounds(monkeypatch):
    monkeypatch.setattr("backend.app.ingest.time.sleep", lambda _: None)
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(429 if calls == 1 else 200, content=b"1234")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert get_bytes(client, "https://example.invalid", max_bytes=4) == b"1234"
        assert calls == 2
        with pytest.raises(ValueError, match="limite"):
            get_bytes(client, "https://example.invalid", max_bytes=3)
