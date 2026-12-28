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

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, FiniteFloat
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.app.coverage import strategy_coverage
from backend.app.dataset import load_archive
from backend.app.expectation import evaluate_expectations
from backend.app.form_capabilities import get_form_capabilities
from backend.app.market_archive import summary as market_evidence_summary
from backend.app.pregame import PregameConfig, simulate_pregame
from backend.app.pregame import inventory as pregame_inventory
from backend.app.presets import presets
from backend.app.realized import import_history
from backend.app.realized_history import load_operations, save_operations
from backend.app.reports import audit_payload, breakdown, cross, portfolio, preview, report
from backend.app.robot_capabilities import check_strategy, load_profiles
from backend.app.simulator import ARCHIVE_LEAGUE, Strategy, _eligible_games, simulate
from backend.app.source_registry import SOURCES, fixture_detail, list_fixtures, registry_summary
from backend.app.version import RUNTIME_REVISION
from backend.app.walk_forward import (
    SWEEP_FIELDS,
    scoped_archive,
    training_archive,
    validate_walk_forward,
)

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data'
RUNS = DATA / 'runs'
STRATEGIES = DATA / 'strategies'
REALIZED = DATA / 'realized'
app = FastAPI(title='PolyFootball Backtest Studio', version='0.1.0')


@app.get('/api/market-evidence')
def market_evidence():
    return market_evidence_summary(DATA / 'market_evidence.sqlite')


@app.get('/api/pregame/inventory')
def pregame_coverage():
    return pregame_inventory(DATA / 'backtest.duckdb')


@app.post('/api/pregame/backtest')
def pregame_backtest(config: PregameConfig):
    try:
        return simulate_pregame(DATA / 'backtest.duckdb', config)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', '[::1]'])


class RobotCheckRequest(BaseModel):
    strategy: Strategy
    profile_id: str | None = None


@app.get('/api/source-registry')
def source_registry():
    return {'catalog': SOURCES, 'summary': registry_summary(DATA / 'source_registry.sqlite')}


@app.get('/api/source-registry/fixtures')
def source_fixtures(competition: str | None = None, season: str | None = None,
                    offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    return list_fixtures(DATA / 'source_registry.sqlite', competition, season, offset, limit)


@app.get('/api/source-registry/fixtures/{fixture_id}')
def source_fixture(fixture_id: int):
    result = fixture_detail(DATA / 'source_registry.sqlite', fixture_id)
    if result is None:
        raise HTTPException(404, 'Partida não encontrada.')
    return result


@app.get('/api/robot-profiles')
def robot_profiles():
    try:
        return {key: {'name': p.name, 'evidence': p.evidence, 'checked_on': p.checked_on}
                for key, p in load_profiles(DATA / 'robot_profiles.json').items()}
    except (ValueError, TypeError, OSError) as exc:
        raise HTTPException(422, 'Arquivo local de perfis inválido.') from exc


@app.post('/api/robot-check')
def robot_check(request: RobotCheckRequest):
    try:
        profiles = load_profiles(DATA / 'robot_profiles.json')
    except (ValueError, TypeError, OSError) as exc:
        raise HTTPException(422, 'Arquivo local de perfis inválido.') from exc
    if request.profile_id and request.profile_id not in profiles:
        raise HTTPException(404, 'Perfil não encontrado.')
    return check_strategy(request.strategy, profiles.get(request.profile_id))


@app.post('/api/strategy-coverage')
def coverage_for_strategy(config: Strategy):
    archive = _archive()
    games = {game.game_id for game in _eligible_games(archive, config)}
    return strategy_coverage(config, [s for s in archive.statistics if s.match_id in games], games)


@app.middleware('http')
async def restrict_browser_origin(request: Request, call_next):
    origin = request.headers.get('origin')
    # The launcher may select a different local port. Accept the request's own
    # origin, with TrustedHostMiddleware still validating the destination host.
    same_origin = f'{request.url.scheme}://{request.url.netloc}'
    dev_origins = {'http://localhost:5173', 'http://127.0.0.1:5173'}
    if origin and origin != same_origin and origin not in dev_origins:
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
    return {'status': 'ok', 'mode': 'offline_research', 'app_id': 'polyfootball-studio',
            'revision': RUNTIME_REVISION}


@app.get('/api/form-capabilities')
def form_capabilities():
    return get_form_capabilities()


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
    statistic_fields = {}
    for snapshot in a.statistics:
        if snapshot.field.isidentifier():
            statistic_fields.setdefault(snapshot.provider, set()).add(snapshot.field)
    return {'source': a.source, 'statistics_providers': sorted({s.provider for s in a.statistics}),
            'statistics_fields': {provider: sorted(fields) for provider, fields in statistic_fields.items()},
            'games': len(a.games), 'contracts': len(a.contracts),
            'modeled_games': sum(key.startswith('-') for key in a.games),
            'trade_bars': sum(bar.source == 'POLYMARKET_PUBLIC_TRADES'
                              for bars in a.candles.values() for bar in bars),
            'candles': sum(len(b) for b in a.candles.values()), 'markets': sorted({c.market for c in a.contracts}),
            'teams': sorted({name for game in a.games.values() for name in game.title.split(' vs. ')}),
            'leagues': [ARCHIVE_LEAGUE],
            'period': [min(g.start for g in a.games.values()).date().isoformat(),
                       max(g.start for g in a.games.values()).date().isoformat()],
            'available_stats': ['minute', 'score_h', 'score_a', 'score_total', 'odd_decimal', 'liquidity'],
            'football_results': football,
            'pregame': pregame_inventory(database),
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


def _equity_preview(points, limit=48):
    """Amostra a curva real, preservando o primeiro e o último ponto."""
    if len(points) <= limit:
        return [p['cumulative_profit'] for p in points]
    return [points[round(i * (len(points) - 1) / (limit - 1))]['cumulative_profit']
            for i in range(limit)]


@app.get('/api/backtests')
def list_runs():
    records = []
    for path in RUNS.glob('*.json'):
        item = json.loads(path.read_text(encoding='utf-8'))
        result = report(item)
        records.append({'id': item['id'], 'name': item['config']['name'], 'created_at': item['created_at'],
                        'summary': result['summary'], 'equity_preview': _equity_preview(result['equity'])})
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
    shared_bank: FiniteFloat | None = Field(default=None, gt=0)


@app.post('/api/portfolio')
def portfolio_runs(request: PortfolioRequest):
    try:
        return portfolio([_read(RUNS, identifier) for identifier in request.ids], request.shared_bank)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class OptimizeRequest(BaseModel):
    config: Strategy
    field: str
    values: list[FiniteFloat] = Field(min_length=2, max_length=30)


class WalkForwardRequest(BaseModel):
    config: Strategy
    folds: int = Field(default=3, ge=2, le=5)
    field: str | None = None
    values: list[FiniteFloat] | None = Field(default=None, min_length=2, max_length=30)
    min_train_operations: int = Field(default=5, ge=1)


@app.post('/api/walk-forward')
def walk_forward(request: WalkForwardRequest):
    try:
        return validate_walk_forward(_archive(), request.config, request.folds, request.field,
                                     request.values, request.min_train_operations)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/optimize')
def optimize(request: OptimizeRequest):
    if request.field not in SWEEP_FIELDS:
        raise HTTPException(422, 'Parâmetro não permitido para varredura')
    a = _archive()
    games = _eligible_games(a, request.config)
    if len(games) < 5 or len({g.start.date() for g in games}) < 2:
        raise HTTPException(422, 'Amostra insuficiente para divisão temporal')
    split = games[int(len(games) * 0.7)].start.date().isoformat()
    if split == games[0].start.date().isoformat():
        split = next(g.start.date().isoformat() for g in games if g.start.date() > games[0].start.date())
    scoped = scoped_archive(a, games)
    train_archive, purged = training_archive(scoped, request.config.market, split)
    results = []
    for value in request.values:
        try:
            config = Strategy.model_validate({**request.config.model_dump(), request.field: value})
            train = config.model_copy(update={'end_date': split, 'limit_games': None})
            test = config.model_copy(update={'start_date': split, 'limit_games': None})
            # Do not include the boundary date in training; keep fixtures grouped by date.
            from datetime import date, timedelta
            train = train.model_copy(update={'end_date': (date.fromisoformat(split) - timedelta(days=1)).isoformat()})
            results.append({'value': value, 'train': report(simulate(train_archive, train))['summary'],
                            'test': report(simulate(scoped, test))['summary']})
        except ValueError as exc:
            results.append({'value': value, 'error': str(exc)})
    return {'field': request.field, 'split_date': split, 'results': results, 'purged_train_games': purged,
            'warning': 'Varredura exploratória: consultar o teste de todas as variantes aumenta o risco de '
                       'sobreajuste. Use walk-forward para selecionar exclusivamente no treino.'}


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
