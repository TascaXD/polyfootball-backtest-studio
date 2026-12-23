from unittest.mock import Mock

from backend.app import launch


def test_health_requires_application_identity(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {'status': 'ok', 'mode': 'offline_research'}
    monkeypatch.setattr(launch.httpx, 'get', Mock(return_value=response))
    assert not launch._is_polyfootball()
    response.json.return_value['app_id'] = 'polyfootball-studio'
    assert launch._is_polyfootball()


def test_existing_instance_opens_browser(monkeypatch):
    monkeypatch.setattr(launch, '_bind_socket', Mock(side_effect=OSError('occupied')))
    monkeypatch.setattr(launch, '_is_polyfootball', Mock(return_value=True))
    browser = Mock()
    monkeypatch.setattr(launch.webbrowser, 'open', browser)
    assert launch.main() == 0
    browser.assert_called_once_with(launch.URL)


def test_unknown_service_is_preserved(monkeypatch):
    monkeypatch.setattr(launch, '_bind_socket', Mock(side_effect=OSError('occupied')))
    monkeypatch.setattr(launch, '_is_polyfootball', Mock(return_value=False))
    monkeypatch.setattr(launch.time, 'sleep', Mock())
    assert launch.main() == 1


def test_free_port_starts_server(monkeypatch):
    listener = Mock()
    server = Mock(started=True)
    monkeypatch.setattr(launch, '_bind_socket', Mock(return_value=listener))
    monkeypatch.setattr(launch.threading, 'Thread', Mock())
    monkeypatch.setattr(launch.uvicorn, 'Server', Mock(return_value=server))
    assert launch.main() == 0
    server.run.assert_called_once_with(sockets=[listener])
    listener.close.assert_called_once()
