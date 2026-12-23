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


def test_summary_failure_can_be_recovered(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'REALIZED', tmp_path)
    client = TestClient(main.app, base_url='http://127.0.0.1:8000')
    report = b'bot;stake;netPl\nA;10;2\n'
    save = main._save

    def fail_save(*args):
        raise OSError('disk failure')

    monkeypatch.setattr(main, '_save', fail_save)
    assert client.post('/api/realized/import', content=report).status_code == 503
    monkeypatch.setattr(main, '_save', save)
    recovered = client.post('/api/realized/import', content=report)
    assert recovered.status_code == 200
    assert recovered.json()['registry']['unchanged'] == 1
    assert len(client.get('/api/realized').json()) == 1
