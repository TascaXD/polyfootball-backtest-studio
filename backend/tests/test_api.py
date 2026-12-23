from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.app import main
from backend.tests.test_simulator import fixture


def test_local_origin_on_fallback_port_is_allowed():
    client = TestClient(main.app, base_url='http://127.0.0.1:8001')
    assert client.get('/api/health', headers={'Origin': 'http://127.0.0.1:8001'}).status_code == 200
    assert client.get('/api/health', headers={'Origin': 'http://127.0.0.1:8002'}).status_code == 403
    assert client.get('/api/health', headers={'Origin': 'https://example.org'}).status_code == 403
    assert client.get('http://example.org/api/health', headers={'Origin': 'http://example.org'}).status_code == 400


def test_equity_preview_preserves_endpoints_and_capabilities():
    points = [{'cumulative_profit': i} for i in range(100)]
    preview = main._equity_preview(points)
    assert len(preview) == 48
    assert preview[0] == 0 and preview[-1] == 99
    assert main._equity_preview([]) == []
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    assert client.get('/api/form-capabilities').json()['platform'] == 'polymarket'


def test_catalog_exposes_only_identifier_statistics_by_provider(tmp_path, monkeypatch):
    archive = replace(fixture(), statistics=(
        SimpleNamespace(provider='fonte', field='shots'),
        SimpleNamespace(provider='fonte', field='shots'),
        SimpleNamespace(provider='fonte', field='invalid field'),
    ))
    monkeypatch.setattr(main, 'DATA', tmp_path)
    monkeypatch.setattr(main, '_archive', lambda: archive)
    response = TestClient(main.app, base_url='http://127.0.0.1:8000').get('/api/catalog')
    assert response.status_code == 200
    assert response.json()['statistics_fields'] == {'fonte': ['shots']}


def test_run_reports_exports_and_import(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'RUNS', tmp_path / 'runs')
    monkeypatch.setattr(main, 'STRATEGIES', tmp_path / 'strategies')
    monkeypatch.setattr(main, 'REALIZED', tmp_path / 'realized')
    monkeypatch.setattr(main, '_archive', fixture)
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    result = client.post('/api/backtests', json={'spread_pct': 0})
    assert result.status_code == 200, result.text
    body = result.json()
    identifier = body['id']
    assert body['summary']['total_bets'] == 1
    assert client.get(f'/api/backtests/{identifier}').json()['summary'] == body['summary']
    listed = client.get('/api/backtests').json()[0]
    assert listed['id'] == identifier
    assert listed['equity_preview'][-1] == body['equity'][-1]['cumulative_profit']
    preview = client.post(f'/api/backtests/{identifier}/preview', json={'minute': {'min': 50}})
    assert preview.status_code == 200
    assert preview.json()['summary']['total_bets'] == 0
    assert client.get(f'/api/backtests/{identifier}/cross?field1=minute&field2=score').status_code == 200
    bands = client.get(f'/api/backtests/{identifier}/breakdown?field=odd&width=0.1').json()['rows']
    assert bands[0]['filter'] == {'min': 2.0, 'max': 2.1}
    assert client.post(f'/api/backtests/{identifier}/audit-payload').status_code == 200
    assert client.post('/api/portfolio', json={'ids': [identifier]}).status_code == 200
    excel = client.get(f'/api/backtests/{identifier}/export?format=xlsx')
    assert excel.status_code == 200
    book = load_workbook(BytesIO(excel.content), read_only=True)
    assert book.sheetnames == ['Resumo', 'Operações', 'Segmentações']
    book.close()
    assert client.get(f'/api/backtests/{identifier}/export?format=csv').status_code == 200
    item = client.post('/api/strategies', json={'name': 'Teste'}).json()
    assert client.get('/api/strategies').json()[0] == item
    upload = client.post('/api/realized/import?currency=BRL',
                         content=b'bot;stake;netPl;PL;commission\nA;10;2;3;1\n')
    assert upload.status_code == 200, upload.text
    assert upload.json()['summary']['profit'] == 2
    assert client.get(f"/api/realized/{upload.json()['id']}").status_code == 200
    assert client.post('/api/backtests', json={}, headers={'Origin': 'https://example.org'}).status_code == 403
    assert main._spreadsheet_value('  =1+1').startswith("'")
