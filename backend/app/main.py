"""Local research API for PolyFootball Backtest Studio."""

import csv
import io
import json
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zipfile import BadZipFile

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.app.coverage import strategy_coverage
from backend.app.dataset import Archive, load_archive
from backend.app.expectation import evaluate_expectations
from backend.app.presets import presets
from backend.app.realized import import_history
from backend.app.realized_history import load_operations, save_operations
from backend.app.reports import audit_payload, breakdown, cross, portfolio, preview, report
from backend.app.simulator import Strategy, _eligible_games, simulate
from backend.app.walk_forward import bounded_config, expanding_windows

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data'
RUNS = DATA / 'runs'
STRATEGIES = DATA / 'strategies'
REALIZED = DATA / 'realized'
app = FastAPI(title='PolyFootball Backtest Studio', version='0.1.0')
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', '[::1]'])


@app.post('/api/strategy-coverage')
def coverage_for_strategy(config: Strategy):
    archive = _archive()
    games = {game.game_id for game in _eligible_games(archive, config)}
    return strategy_coverage(config, [s for s in archive.statistics if s.match_id in games], games)


@app.middleware('http')
async def restrict_browser_origin(request: Request, call_next):
    origin = request.headers.get('origin')
    allowed = {'http://localhost:8000', 'http://127.0.0.1:8000',
               'http://localhost:5173', 'http://127.0.0.1:5173'}
    if origin and origin not in allowed:
        return JSONResponse({'detail': 'Origem não autorizada'}, status_code=403)
    return await call_next(request)


@lru_cache(maxsize=1)
def archive():
    return load_archive(DATA)


def _archive():
    try:
        return archive()
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc


def _read(directory: Path, identifier: UUID):
    path = directory / f'{identifier}.json'
    if not path.is_file():
        raise HTTPException(404, 'Registro não encontrado')
    return json.loads(path.read_text(encoding='utf-8'))


def _save(directory: Path, identifier: UUID, payload: dict):
    directory.mkdir(parents=True, exist_ok=True)
    temp = directory / f'{identifier}.tmp'
    temp.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    temp.replace(directory / f'{identifier}.json')


@app.get('/api/health')
def health():
    return {'status': 'ok', 'mode': 'offline_research', 'app_id': 'polyfootball-studio'}


class ExpectationRequest(BaseModel):
    operations: list[dict] = Field(max_length=10000)


@app.post('/api/expectations')
def expectations(request: ExpectationRequest):
    try:
        return evaluate_expectations(request.operations)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get('/api/catalog')
def catalog():
    a = _archive()
    football = []
    database = DATA / 'backtest.duckdb'
    if database.exists():
        import duckdb

        with duckdb.connect(str(database), read_only=True) as conn:
            football = [{'league': league, 'matches': count, 'missing_ht': missing} for league, count, missing in
                        conn.execute('SELECT league_name, count(*), count(*) FILTER (WHERE ht_home IS NULL) '
                                     'FROM matches GROUP BY league_name ORDER BY league_name').fetchall()]
    return {'source': a.source, 'statistics_providers': sorted({s.provider for s in a.statistics}),
            'games': len(a.games), 'contracts': len(a.contracts),
            'candles': sum(len(b) for b in a.candles.values()), 'markets': sorted({c.market for c in a.contracts}),
            'teams': sorted({name for game in a.games.values() for name in game.title.split(' vs. ')}),
            'period': [min(g.start for g in a.games.values()).date().isoformat(),
                       max(g.start for g in a.games.values()).date().isoformat()],
            'available_stats': ['minute', 'score_h', 'score_a', 'score_total', 'odd_decimal', 'liquidity'],
            'football_results': football,
            'price_source': 'POLYMARKET_TAPE_1M', 'execution': 'HYPOTHETICAL'}


@app.get('/api/strategies')
def strategies():
    return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(STRATEGIES.glob('*.json'))]


@app.get('/api/presets')
def strategy_presets():
    return presets()


@app.post('/api/strategies')
def save_strategy(config: Strategy):
    identifier = uuid4()
    item = {'id': str(identifier), 'config': config.model_dump(), 'created_at': datetime.now(UTC).isoformat()}
    _save(STRATEGIES, identifier, item)
    return item


@app.post('/api/backtests')
def run(config: Strategy):
    identifier = uuid4()
    try:
        result = simulate(_archive(), config)
        result['id'] = str(identifier)
        result['created_at'] = datetime.now(UTC).isoformat()
        response = report(result)
        _save(RUNS, identifier, result)
        return {'id': str(identifier), **response}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get('/api/backtests')
def list_runs():
    records = []
    for path in RUNS.glob('*.json'):
        item = json.loads(path.read_text(encoding='utf-8'))
        records.append({'id': item['id'], 'name': item['config']['name'], 'created_at': item['created_at'],
                        'summary': report(item)['summary']})
    return sorted(records, key=lambda item: item['created_at'], reverse=True)


@app.get('/api/backtests/{identifier}')
def get_run(identifier: UUID):
    return {'id': str(identifier), **report(_read(RUNS, identifier))}


@app.post('/api/backtests/{identifier}/preview')
def preview_run(identifier: UUID, filters: dict):
    try:
        return preview(_read(RUNS, identifier), filters)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get('/api/backtests/{identifier}/cross')
def cross_run(identifier: UUID, field1: str, field2: str):
    try:
        return cross(_read(RUNS, identifier), field1, field2)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get('/api/backtests/{identifier}/breakdown')
def custom_breakdown(identifier: UUID, field: str, width: float | None = None, filters: str | None = None):
    try:
        if width is not None and (not 0 < width <= 10000):
            raise ValueError('Largura de faixa inválida')
        result = _read(RUNS, identifier)
        if filters:
            conditions = json.loads(filters)
            if not isinstance(conditions, (dict, list)):
                raise ValueError('Filtros inválidos')
            result = preview(result, conditions)
        return {'field': field, 'width': width, 'rows': breakdown(result, field, width)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/backtests/{identifier}/audit-payload')
def audit_run(identifier: UUID):
    result = _read(RUNS, identifier)
    base = Strategy.model_validate(result['config'])
    variations = [('Maker base', {'order_type': 'MAKER', 'maker_adverse_pct': 0}),
                  ('Maker adverso 20%', {'order_type': 'MAKER', 'maker_adverse_pct': 20}),
                  ('Taker', {'order_type': 'TAKER', 'maker_adverse_pct': 0})]
    sensitivity = {name: report(simulate(_archive(), base.model_copy(update=changes)))['summary']
                   for name, changes in variations}
    return audit_payload(result, sensitivity)


@app.get('/api/backtests/{identifier}/export')
def export_run(identifier: UUID, format: str = 'csv'):
    result = _read(RUNS, identifier)
    if format == 'json':
        return JSONResponse(result, headers={'Content-Disposition': f'attachment; filename="{identifier}.json"'})
    if format == 'xlsx':
        from openpyxl import Workbook

        full = report(result)
        workbook = Workbook(write_only=True)
        summary = workbook.create_sheet('Resumo')
        summary.append(['Métrica', 'Valor'])
        for key, value in full['summary'].items():
            summary.append([key, _spreadsheet_value(value)])
        operations = workbook.create_sheet('Operações')
        keys = list(result['operations'][0]) if result['operations'] else ['game', 'stake', 'profit']
        operations.append(keys)
        for op in result['operations']:
            operations.append([_spreadsheet_value(op.get(key)) for key in keys])
        groups = workbook.create_sheet('Segmentações')
        groups.append(['Dimensão', 'Faixa', 'Operações', 'Lucro', 'Stake', 'Yield %'])
        for field, rows in full['breakdowns'].items():
            for row in rows:
                groups.append([field, _spreadsheet_value(row['label']), row['operations'], row['profit'],
                               row['stake'], row['yield_pct']])
        buffer = io.BytesIO()
        workbook.save(buffer)
        buffer.seek(0)
        return StreamingResponse(buffer, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                 headers={'Content-Disposition': f'attachment; filename="{identifier}.xlsx"'})
    if format != 'csv':
        raise HTTPException(400, 'Formato disponível: CSV, Excel ou JSON')
    out = io.StringIO()
    operations = result['operations']
    keys = list(operations[0]) if operations else ['game', 'entry_at', 'stake', 'profit']
    writer = csv.DictWriter(out, fieldnames=keys, delimiter=';')
    writer.writeheader()
    writer.writerows({key: _spreadsheet_value(value) for key, value in op.items()} for op in operations)
    return StreamingResponse(iter(['\ufeff' + out.getvalue()]), media_type='text/csv; charset=utf-8',
                             headers={'Content-Disposition': f'attachment; filename="{identifier}.csv"'})


def _spreadsheet_value(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


@app.post('/api/realized/import')
async def upload_realized(request: Request, currency: str = 'UNKNOWN',
                          source: str = 'layback', version: str | None = None):
    payload = bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload) > 25_000_000:
            raise HTTPException(413, 'Arquivo acima de 25 MB')
    try:
        result = import_history(bytes(payload), currency)
        result['registry'] = save_operations(REALIZED / 'operations.sqlite', bytes(payload),
                                             currency, source, version)
    except (ValueError, OSError, UnicodeError, csv.Error, BadZipFile) as exc:
        raise HTTPException(422, str(exc)) from exc
    identifier = uuid5(NAMESPACE_URL, json.dumps(
        [sha256(payload).hexdigest(), currency, source, version], ensure_ascii=False))
    result['id'] = str(identifier)
    result['created_at'] = datetime.now(UTC).isoformat()
    try:
        if not (REALIZED / f'{identifier}.json').exists():
            _save(REALIZED, identifier, result)
    except OSError as exc:
        raise HTTPException(503, 'Registro preservado. Repita a importação para recuperar o resumo.') from exc
    return result


@app.get('/api/realized')
def realized_list():
    return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(REALIZED.glob('*.json'))]


@app.get('/api/operations')
def realized_operations(source: str | None = None, bot_id: str | None = None,
                        revisions: bool = False, offset: int = 0, limit: int = 100):
    if offset < 0 or not 1 <= limit <= 1000:
        raise HTTPException(422, 'Paginação inválida')
    operations = load_operations(REALIZED / 'operations.sqlite', revisions=revisions)
    if source is not None:
        operations = [item for item in operations if item['source'] == source]
    if bot_id is not None:
        operations = [item for item in operations if item['bot_id'] == bot_id]
    return {'total': len(operations), 'offset': offset, 'limit': limit,
            'items': operations[offset:offset + limit]}


@app.get('/api/realized/{identifier}')
def realized_get(identifier: UUID):
    return _read(REALIZED, identifier)


class PortfolioRequest(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=20)


@app.post('/api/portfolio')
def portfolio_runs(request: PortfolioRequest):
    return portfolio([_read(RUNS, identifier) for identifier in request.ids])


class OptimizeRequest(BaseModel):
    config: Strategy
    field: str
    values: list[float] = Field(min_length=2, max_length=30)


class WalkForwardRequest(BaseModel):
    config: Strategy
    folds: int = Field(default=3, ge=2, le=5)


@app.post('/api/walk-forward')
def walk_forward(request: WalkForwardRequest):
    archive = _archive()
    try:
        games = _eligible_games(archive, request.config)
        selected = {game.game_id: game for game in games}
        scoped = Archive(selected, [c for c in archive.contracts if c.game_id in selected],
                         archive.candles, archive.source, archive.statistics)
        windows = expanding_windows(games, request.folds)
        results = []
        for window in windows:
            train = bounded_config(request.config, window['train_start'], window['train_end'])
            test = bounded_config(request.config, window['test_start'], window['test_end'])
            results.append({**window, 'train': report(simulate(scoped, train))['summary'],
                            'test': report(simulate(scoped, test))['summary']})
        return {'windows': results, 'warning': 'Configuração fixa. Seleção de variantes exige validação adicional.'}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/optimize')
def optimize(request: OptimizeRequest):
    allowed = {'min_minute', 'max_minute', 'min_odd', 'max_odd', 'ttl_min', 'spread_pct', 'stake'}
    if request.field not in allowed:
        raise HTTPException(422, 'Parâmetro não permitido para varredura')
    a = _archive()
    games = _eligible_games(a, request.config)
    if len(games) < 5 or len({g.start.date() for g in games}) < 2:
        raise HTTPException(422, 'Amostra insuficiente para divisão temporal')
    split = games[int(len(games) * 0.7)].start.date().isoformat()
    if split == games[0].start.date().isoformat():
        split = next(g.start.date().isoformat() for g in games if g.start.date() > games[0].start.date())
    selected = {game.game_id: game for game in games}
    scoped = Archive(selected, [c for c in a.contracts if c.game_id in selected], a.candles, a.source, a.statistics)
    results = []
    for value in request.values:
        try:
            config = Strategy.model_validate({**request.config.model_dump(), request.field: value})
            train = config.model_copy(update={'end_date': split, 'limit_games': None})
            test = config.model_copy(update={'start_date': split, 'limit_games': None})
            # Do not include the boundary date in training; keep fixtures grouped by date.
            from datetime import date, timedelta
            train = train.model_copy(update={'end_date': (date.fromisoformat(split) - timedelta(days=1)).isoformat()})
            results.append({'value': value, 'train': report(simulate(scoped, train))['summary'],
                            'test': report(simulate(scoped, test))['summary']})
        except ValueError as exc:
            results.append({'value': value, 'error': str(exc)})
    return {'field': request.field, 'split_date': split, 'results': results,
            'warning': 'Amostra pequena. A varredura aumenta o risco de sobreajuste.'}


@app.get('/api/replay/{game_id}')
def replay(game_id: str, market: str = 'OVER_0_5_HT'):
    a = _archive()
    game = a.games.get(game_id)
    if not game:
        raise HTTPException(404, 'Jogo não encontrado')
    contract = next((c for c in a.contracts if c.game_id == game_id and c.market == market), None)
    return {'game': game.title, 'game_id': game_id, 'snapshots': [s.__dict__ for s in game.snapshots],
            'contract': contract.__dict__ if contract else None,
            'prices': [bar.__dict__ for bar in a.candles.get(contract.token_first, [])] if contract else []}


@app.get('/api/replay/{game_id}/similar')
def similar_games(game_id: str, minute: int = 20, market: str = 'OVER_0_5_HT',
                  max_price_diff: float = .1, score_mode: str = 'exact'):
    if not 1 <= minute <= 90 or not 0 <= max_price_diff <= 1 or score_mode not in ('exact', 'total', 'any'):
        raise HTTPException(422, 'Minuto ou distância inválida')
    a = _archive()
    if game_id not in a.games:
        raise HTTPException(404, 'Jogo não encontrado')
    contracts = {c.game_id: c for c in a.contracts if c.market == market}

    def observation(game):
        state = next((s for s in game.snapshots if s.live and s.minute == minute
                      and s.score_h is not None and s.score_a is not None), None)
        contract = contracts.get(game.game_id)
        if state is None or contract is None:
            return None
        bar = next((b for b in reversed(a.candles.get(contract.token_first, []))
                    if b.ts + timedelta(minutes=1) <= state.ts
                    and state.ts - (b.ts + timedelta(minutes=1)) <= timedelta(minutes=3)), None)
        if bar is None:
            return None
        return state, bar.close, contract

    original = observation(a.games[game_id])
    if original is None:
        return {'matches': [], 'reason': 'Sem preço e placar observados para o minuto solicitado'}
    state, price, _ = original
    matches = []
    for game in a.games.values():
        if game.game_id == game_id:
            continue
        obs = observation(game)
        if not obs:
            continue
        other, other_price, contract = obs
        distance = abs(other_price - price)
        same_score = (other.score_h, other.score_a) == (state.score_h, state.score_a)
        same_total = other.score_h + other.score_a == state.score_h + state.score_a
        score_matches = score_mode == 'any' or same_score or (score_mode == 'total' and same_total)
        if score_matches and distance <= max_price_diff:
            matches.append({'game_id': game.game_id, 'game': game.title, 'minute': minute,
                            'score': f'{other.score_h}-{other.score_a}', 'price': other_price,
                            'distance': distance, 'outcome': contract.label_first if contract.winning_index == 0
                            else contract.label_second})
    return {'matches': sorted(matches, key=lambda item: item['distance']), 'reference_price': price,
            'warning': 'Comparação retrospectiva por placar, minuto e preço observado.'}


@app.get('/api/games')
def games():
    a = _archive()
    return [{'game_id': g.game_id, 'title': g.title, 'start': g.start.isoformat()}
            for g in sorted(a.games.values(), key=lambda g: g.start)]


frontend = ROOT / 'frontend' / 'dist'
if frontend.is_dir():
    app.mount('/', StaticFiles(directory=frontend, html=True), name='frontend')
