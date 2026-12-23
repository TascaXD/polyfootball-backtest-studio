from unittest.mock import Mock

from backend.app import launch


def test_health_requires_application_identity(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {'status': 'ok', 'mode': 'offline_research'}
    monkeypatch.setattr(launch.httpx, 'get', Mock(return_value=response))
    assert not launch._is_polyfootball()
    response.json.return_value['app_id'] = 'polyfootball-studio'
    assert not launch._is_polyfootball()
    response.json.return_value['revision'] = launch.RUNTIME_REVISION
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


def test_busy_port_uses_next_available_without_stopping_service(monkeypatch):
    listener = Mock()
    listener.getsockname.return_value = (launch.HOST, launch.PORT + 1)
    bind = Mock(side_effect=[OSError('occupied'), listener])
    monkeypatch.setattr(launch, '_bind_socket', bind)
    monkeypatch.setattr(launch, '_is_polyfootball', Mock(return_value=False))
    monkeypatch.setattr(launch.time, 'sleep', Mock())
    thread = Mock()
    monkeypatch.setattr(launch.threading, 'Thread', thread)
    server = Mock(started=True)
    monkeypatch.setattr(launch.uvicorn, 'Server', Mock(return_value=server))
    assert launch.main() == 0
    assert [call.args[0] for call in bind.call_args_list] == [launch.PORT, launch.PORT + 1]
    thread.assert_called_once_with(target=launch._open_when_ready,
                                   args=(f'http://{launch.HOST}:{launch.PORT + 1}',), daemon=True)
    server.run.assert_called_once_with(sockets=[listener])
    listener.close.assert_called_once()


def test_reopens_existing_alternate_instance(monkeypatch):
    monkeypatch.setattr(launch, '_bind_socket', Mock(side_effect=OSError('occupied')))
    monkeypatch.setattr(launch, '_is_polyfootball',
                        Mock(side_effect=lambda url: url.endswith(':8001')))
    monkeypatch.setattr(launch.time, 'sleep', Mock())
    browser = Mock()
    monkeypatch.setattr(launch.webbrowser, 'open', browser)
    assert launch.main() == 0
    browser.assert_called_once_with(f'http://{launch.HOST}:{launch.PORT + 1}')


def test_free_port_starts_server(monkeypatch):
    listener = Mock()
    listener.getsockname.return_value = (launch.HOST, launch.PORT)
    server = Mock(started=True)
    monkeypatch.setattr(launch, '_bind_socket', Mock(return_value=listener))
    monkeypatch.setattr(launch.threading, 'Thread', Mock())
    monkeypatch.setattr(launch.uvicorn, 'Server', Mock(return_value=server))
    assert launch.main() == 0
    server.run.assert_called_once_with(sockets=[listener])
    listener.close.assert_called_once()
