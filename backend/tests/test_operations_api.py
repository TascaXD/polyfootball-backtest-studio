from fastapi.testclient import TestClient

from backend.app import main


def test_operations_import_and_revisions(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'REALIZED', tmp_path)
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    report = b'bot;stake;netPl;PL;commission\nA;10;2;3;1\n'
    result = client.post('/api/realized/import?currency=BRL&version=v1', content=report)
    assert result.status_code == 200, result.text
    assert result.json()['registry']['inserted'] == 1
    again = client.post('/api/realized/import?currency=BRL&version=v1', content=report)
    assert again.json()['registry']['unchanged'] == 1
    operations = client.get('/api/operations?source=layback&limit=1').json()
    assert operations['total'] == 1
    assert operations['items'][0]['version'] == 'v1'
    assert client.get('/api/operations?limit=0').status_code == 422
