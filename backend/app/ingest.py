"""Complementary historical imports. Football results and public market observations only."""

import argparse
import csv
import hashlib
import io
import json
import math
import time
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from backend.app.db import connect

FOOTBALL_BASE = "https://www.football-data.co.uk"
GAMMA = "https://gamma-api.polymarket.com/markets"
PRICE_HISTORY = "https://data-api.polymarket.com/v2/prices-history"
LEAGUES = {
    "E0": "Premier League",
    "D1": "Bundesliga",
    "I1": "Serie A (Itália)",
    "SP1": "La Liga",
    "F1": "Ligue 1",
    "BRA": "Brasileirão Série A",
}
EURO_SEASONS = ("2324", "2425", "2526")
BRAZIL_SEASONS = ("2023", "2024", "2025")


def get_bytes(client, url, *, params=None, max_bytes=8_000_000, attempts=3):
    """Bound each response and retry only transient transport/rate/server failures."""
    if attempts < 1 or max_bytes < 1:
        raise ValueError("Limites de download inválidos")
    for attempt in range(attempts):
        try:
            with client.stream("GET", url, params=params, timeout=20) as response:
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_bytes():
                    if len(content) + len(chunk) > max_bytes:
                        raise ValueError("Resposta excedeu o limite de bytes")
                    content.extend(chunk)
                return bytes(content)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (425, 429, 500, 502, 503, 504):
                raise
            if attempt == attempts - 1:
                raise
        except httpx.TransportError:
            if attempt == attempts - 1:
                raise
        time.sleep(2**attempt)
    raise RuntimeError("Falha inesperada de download")


def _reader(raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    return csv.DictReader(io.StringIO(text))


def _match_date(value):
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Data inválida: {value!r}")


def _kickoff(day, clock, timezone):
    if not clock:
        return None
    local = datetime.combine(day, datetime.strptime(clock, "%H:%M").time())
    tz = ZoneInfo(timezone)
    first = local.replace(tzinfo=tz, fold=0)
    second = local.replace(tzinfo=tz, fold=1)
    if first.utcoffset() != second.utcoffset():
        # Preserve the source clock and mark the uncertain UTC timestamp absent.
        return None
    return first.astimezone(UTC).replace(tzinfo=None)


def _integer(text):
    if text is None or not text.strip():
        return None
    value = int(text)
    if value < 0:
        raise ValueError("Contagem de gols negativa")
    return value


def _odd(text):
    if text is None or not text.strip():
        return None
    value = float(text)
    return value if math.isfinite(value) and value > 1 else None


def _odds(row, league):
    # Extra leagues document the unsuffixed average odds as closing odds.
    groups = [("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA")]
    if league == "BRA":
        groups.append(("AvgH", "AvgD", "AvgA"))
    for keys in groups:
        values = tuple(_odd(row.get(key)) for key in keys)
        if all(value is not None for value in values):
            return values, "/".join(keys)
    return (None, None, None), None


def normalize_football(raw, league, season, timezone="Europe/London"):
    """Return completed results, closing prices and provenance; absent values remain NULL."""
    if league not in LEAGUES:
        raise ValueError("Liga não suportada")
    if league != "BRA" and season not in EURO_SEASONS:
        raise ValueError("Temporada europeia fora das três temporadas configuradas")
    if league == "BRA" and season not in BRAZIL_SEASONS:
        raise ValueError("Temporada brasileira fora de 2023–2025")
    ZoneInfo(timezone)
    reader = _reader(raw)
    required = {"Date", "Home", "Away", "HG", "AG"} if league == "BRA" else {
        "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Div",
    }
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError("Colunas de resultados Football-data ausentes")
    result = {}
    for line, row in enumerate(reader, start=2):
        if not row.get("Date"):
            continue
        day = _match_date(row["Date"].strip())
        year = int(season[:2]) + 2000 if league != "BRA" else int(season)
        first = date(year, 7, 1) if league != "BRA" else date(year, 1, 1)
        last = date(year + 1, 7, 1) if league != "BRA" else date(year + 1, 1, 1)
        if not first <= day < last:
            continue
        if league != "BRA" and row.get("Div") != league:
            raise ValueError(f"Linha {line}: divisão divergente")
        home = (row.get("Home") or row.get("HomeTeam") or "").strip()
        away = (row.get("Away") or row.get("AwayTeam") or "").strip()
        ft = (_integer(row.get("HG") if league == "BRA" else row.get("FTHG")),
              _integer(row.get("AG") if league == "BRA" else row.get("FTAG")))
        if None in ft:
            continue
        if not home or not away or home == away:
            raise ValueError(f"Linha {line}: times inválidos")
        ht = (_integer(row.get("HTHG")), _integer(row.get("HTAG")))
        if any(h is not None and h > f for h, f in zip(ht, ft, strict=True)):
            raise ValueError(f"Linha {line}: gols do intervalo excedem total")
        source_clock = (row.get("Time") or "").strip()
        kickoff = _kickoff(day, source_clock, timezone)
        odds, odds_columns = _odds(row, league)
        ou = (_odd(row.get("AvgC>2.5")), _odd(row.get("AvgC<2.5")))
        p_home = favorite = None
        if odds_columns:
            weights = [1 / odd for odd in odds]
            p_home = weights[0] / sum(weights)
            favorite = "HOME" if odds[0] < odds[2] else "AWAY" if odds[2] < odds[0] else "EVEN"
        key = json.dumps([league, season, day.isoformat(), home, away], ensure_ascii=False)
        match_id = "fd-" + hashlib.sha256(key.encode()).hexdigest()[:32]
        match = (match_id, "football_data", league, LEAGUES[league], season, kickoff, home,
                 away, *ht, *ft, *odds, *ou, None, p_home, favorite)
        provenance = (match_id, day, timezone, odds_columns, line, source_clock or None)
        prior = result.get(match_id)
        if prior and prior[0] != match:
            raise ValueError(f"Partida duplicada com valores divergentes: {key}")
        result[match_id] = (match, provenance)
    return list(result.values())


def import_football(con, raw, league, season, timezone="Europe/London", source_ref="local"):
    records = normalize_football(raw, league, season, timezone)
    checksum = hashlib.sha256(raw).hexdigest()
    con.execute("BEGIN")
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS football_data_provenance (
            match_id VARCHAR PRIMARY KEY, source_date DATE, source_timezone VARCHAR,
            closing_columns VARCHAR, source_line INTEGER, source_ref VARCHAR, sha256 VARCHAR)""")
        con.execute("ALTER TABLE football_data_provenance ADD COLUMN IF NOT EXISTS source_clock VARCHAR")
        if records:
            con.executemany("INSERT OR REPLACE INTO matches VALUES (" + ",".join(["?"] * 20) + ")",
                            [match for match, _ in records])
            con.executemany("INSERT OR REPLACE INTO football_data_provenance "
                            "(match_id,source_date,source_timezone,closing_columns,source_line,source_clock,source_ref,sha256) "
                            "VALUES (?,?,?,?,?,?,?,?)",
                            [(*provenance, source_ref, checksum) for _, provenance in records])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"matches": len(records), "kickoff_missing": sum(m[5] is None for m, _ in records),
            "ht_missing": sum(None in m[8:10] for m, _ in records),
            "closing_odds_missing": sum(m[12] is None for m, _ in records), "sha256": checksum}


def import_events(con, raw, source_ref):
    """Import explicitly mapped match events. A file is idempotent; identical-minute goals survive."""
    if not source_ref.strip():
        raise ValueError("Origem dos eventos obrigatória")
    reader = _reader(raw)
    mandatory = {"match_id", "minute", "event_type", "team_side"}
    if not mandatory.issubset(reader.fieldnames or ()):
        raise ValueError("CSV precisa de match_id,minute,event_type,team_side")
    known = {row[0] for row in con.execute("SELECT match_id FROM matches").fetchall()}
    records = []
    for row in reader:
        match_id = row["match_id"].strip()
        minute = int(row["minute"])
        extra = int(row.get("extra_minute") or 0)
        event_type, side = row["event_type"].upper().strip(), row["team_side"].upper().strip()
        if (match_id not in known or not 1 <= minute <= 90 or not 0 <= extra <= 30
                or (extra and minute not in (45, 90))
                or event_type not in ("GOAL", "RED_CARD") or side not in ("HOME", "AWAY")):
            raise ValueError(f"Evento inválido/sem vínculo: {row}")
        records.append((match_id, minute, extra, event_type, side))
    checksum = hashlib.sha256(raw).hexdigest()
    con.execute("BEGIN")
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS event_import_batches (
            sha256 VARCHAR PRIMARY KEY, source_ref VARCHAR, event_count INTEGER)""")
        con.execute("""CREATE TABLE IF NOT EXISTS match_event_provenance (
            match_id VARCHAR PRIMARY KEY, batch_sha256 VARCHAR, event_count INTEGER)""")
        exists = con.execute("SELECT 1 FROM event_import_batches WHERE sha256=?", [checksum]).fetchone()
        if exists:
            con.execute("COMMIT")
            return {"events": 0, "already_imported": True, "sha256": checksum}
        # Without intrinsic source event IDs two overlapping files cannot be safely deduplicated.
        existing = {row[0] for row in con.execute("SELECT DISTINCT match_id FROM match_events").fetchall()}
        if existing.intersection(row[0] for row in records):
            raise ValueError("Já existem eventos para partida(s) deste lote; reconcilie a origem primeiro")
        if records:
            con.executemany("INSERT INTO match_events VALUES (?,?,?,?,?)", records)
            con.executemany("INSERT INTO match_event_provenance VALUES (?,?,?)",
                            [(match_id, checksum, count)
                             for match_id, count in Counter(row[0] for row in records).items()])
        con.execute("INSERT INTO event_import_batches VALUES (?,?,?)", [checksum, source_ref, len(records)])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"events": len(records), "already_imported": False, "sha256": checksum}


def _utc(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Informe data/hora com fuso explícito")
    return parsed.astimezone(UTC)


def closed_markets(client, start, end, tag_id, max_pages=20):
    """Retrieve closed Gamma markets for a bounded window, with explicit truncation handling."""
    first, last = _utc(start), _utc(end)
    if not first < last or tag_id < 1 or max_pages < 1:
        raise ValueError("Janela, tag ou paginação inválida")
    records = {}
    for page in range(max_pages):
        params = {"closed": "true", "end_date_min": first.isoformat(),
                  "end_date_max": last.isoformat(), "tag_id": tag_id, "limit": 100,
                  "offset": page * 100, "order": "id", "ascending": "true"}
        result = json.loads(get_bytes(client, GAMMA, params=params))
        if not isinstance(result, list) or any(not row.get("id") for row in result):
            raise ValueError("Formato Gamma inesperado")
        records.update({row["id"]: row for row in result})
        if len(result) < 100:
            return list(records.values())
        time.sleep(.3)
    raise ValueError("Limite de páginas Gamma atingido; restrinja a janela")


def price_history(client, token, start, end, max_pages=20):
    """Current public Data API v2. Fine history may expire; terminal settlement is separate."""
    if not str(token).isdigit() or max_pages < 1:
        raise ValueError("Token ou limite inválido")
    first, last = int(_utc(start).timestamp()), int(_utc(end).timestamp())
    if first >= last or last - first > 15 * 86400:
        raise ValueError("Histórico requer janela explícita de até 15 dias")
    params = {"token_id": str(token), "start": first, "end": last,
              "bucket_seconds": 60, "limit": 1000}
    observations, settlement = {}, []
    cursors = set()
    for _ in range(max_pages):
        result = json.loads(get_bytes(client, PRICE_HISTORY, params=params))
        for row in result["data"]:
            ts, resolution, price = int(row["timestamp"]), int(row["resolution_seconds"]), float(row["price"])
            if not math.isfinite(price) or not 0 <= price <= 1:
                raise ValueError("Preço inválido na resposta")
            if resolution == 0:
                settlement.append(row)
                continue
            if resolution != 60 or not first <= ts < last:
                raise ValueError("Observação fora da granularidade/janela solicitada")
            if ts in observations and observations[ts] != price:
                raise ValueError("Preços divergentes para o mesmo timestamp")
            observations[ts] = price
        cursor = result["pagination"].get("next_cursor")
        if not cursor:
            return {"source": "POLYMARKET_DATA_API_V2", "token_id": str(token),
                    "start": first, "end": last, "resolution_seconds": 60,
                    "observations": [{"timestamp": ts, "price": p} for ts, p in sorted(observations.items())],
                    "settlement": settlement, "execution_evidence": False}
        if cursor in cursors:
            raise ValueError("Cursor repetido na paginação")
        cursors.add(cursor)
        params["cursor"] = cursor
        time.sleep(.3)
    raise ValueError("Limite de páginas de preços atingido; restrinja a janela")


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="data/backtest.duckdb")
    sub = parser.add_subparsers(dest="command", required=True)
    football = sub.add_parser("football", help="Importar CSV local de resultados")
    football.add_argument("league", choices=LEAGUES)
    football.add_argument("season")
    football.add_argument("file", type=Path)
    football.add_argument("--timezone", default="Europe/London")
    download = sub.add_parser("download-football", help="Importar três temporadas de seis ligas")
    download.add_argument("--timezone", default="Europe/London", help="Fuso das horas publicadas")
    events = sub.add_parser("events", help="Importar eventos com match_id já reconciliado")
    events.add_argument("file", type=Path)
    events.add_argument("--source", required=True)
    gamma = sub.add_parser("gamma")
    gamma.add_argument("start")
    gamma.add_argument("end")
    gamma.add_argument("tag_id", type=int)
    gamma.add_argument("output", type=Path)
    prices = sub.add_parser("prices")
    prices.add_argument("token")
    prices.add_argument("start")
    prices.add_argument("end")
    prices.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command in ("gamma", "prices"):
        with httpx.Client(follow_redirects=False, trust_env=False) as client:
            value = (closed_markets(client, args.start, args.end, args.tag_id)
                     if args.command == "gamma" else price_history(client, args.token, args.start, args.end))
        _write_json(args.output, value)
        print(f"Arquivo gravado: {args.output}")
        return
    with connect(args.db) as con:
        if args.command == "events":
            print(import_events(con, args.file.read_bytes(), args.source))
        elif args.command == "football":
            print(import_football(con, args.file.read_bytes(), args.league, args.season,
                                  args.timezone, args.file.name))
        else:
            with httpx.Client(follow_redirects=True, trust_env=False) as client:
                for league in LEAGUES:
                    if league == "BRA":
                        url = f"{FOOTBALL_BASE}/new/BRA.csv"
                        raw = get_bytes(client, url)
                        for season in BRAZIL_SEASONS:
                            print(league, season, import_football(con, raw, league, season, args.timezone, url))
                    else:
                        for season in EURO_SEASONS:
                            url = f"{FOOTBALL_BASE}/mmz4281/{season}/{league}.csv"
                            raw = get_bytes(client, url)
                            print(league, season, import_football(con, raw, league, season, args.timezone, url))
                            time.sleep(1)


if __name__ == "__main__":
    main()
