import json

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.robot_capabilities import RobotProfile, check_strategy, load_profiles
from backend.app.simulator import Strategy
from backend.app.source_registry import Fixture, import_rows


def test_unknown_robot_never_approved_and_profile_checks_values():
    strategy = Strategy(rules=[{'field': 'minute', 'op': '>=', 'value': 20}])
    assert check_strategy(strategy)['status'] == 'unverified'
    profile = RobotProfile(name='Teste', evidence='Manual de teste', checked_on='2026-01-01',
                           settings={'market': {'values': ['OTHER']}, 'min_minute': {'minimum': 10}},
                           conditions={'minute': ['>=']})
    result = check_strategy(strategy, profile)
    items = {row['item']: row['status'] for row in result['items']}
    assert result['status'] == 'unsupported'
    assert items['market'] == 'unsupported'
    assert items['min_minute'] == 'supported'
    assert items['rule:0:minute'] == 'supported'
    assert items['latency_seconds'] == 'simulation'


def test_formula_and_group_require_explicit_evidence(tmp_path):
    strategy = Strategy(indicators={'custom': 'score_total + 1'},
                        rule_groups=[[{'field': 'custom', 'op': '>', 'value': 2}]])
    profile = RobotProfile(name='Teste', evidence='Manual', checked_on='2026-01-01',
                           formulas=['score_total + 1'], conditions={'custom': ['>']}, groups_or=False)
    result = check_strategy(strategy, profile)
    assert result['status'] == 'unsupported'
    assert any(row['item'] == 'rule:0:custom' and row['status'] == 'supported' for row in result['items'])
    path = tmp_path / 'profiles.json'
    path.write_text(json.dumps({'test': profile.model_dump()}), encoding='utf-8')
    assert load_profiles(path)['test'].name == 'Teste'
    path.write_text('{"bad": {}}', encoding='utf-8')
    with pytest.raises(ValueError):
        load_profiles(path)


def test_local_endpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DATA', tmp_path)
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    assert client.get('/api/source-registry').json()['summary']['fixtures'] == 0
    assert client.get('/api/robot-profiles').json() == {}
    assert client.post('/api/robot-check', json={'strategy': {}}).json()['status'] == 'unverified'
    assert client.post('/api/robot-check', json={'strategy': {}, 'profile_id': 'missing'}).status_code == 404
    import_rows(tmp_path / 'source_registry.sqlite', 'openfootball', 'X', '2024',
                [Fixture('a', '2024-01-01', 'A', 'B', 1, 0, 'regulation')], 'hash')
    rows = client.get('/api/source-registry/fixtures?limit=1').json()
    detail = client.get(f"/api/source-registry/fixtures/{rows[0]['id']}").json()
    assert detail['quality'][0]['status'] == 'single_source'
    assert detail['observations'][0]['sha256'] == 'hash'
    assert client.get('/api/source-registry/fixtures?limit=101').status_code == 422
    assert client.get('/api/source-registry/fixtures/999').status_code == 404
