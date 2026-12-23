"""Start the local server and open the browser when its health check responds."""

import socket
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

from backend.app.version import RUNTIME_REVISION

URL = 'http://127.0.0.1:8000'
HOST = '127.0.0.1'
PORT = 8000


def _is_polyfootball(url=URL):
    """Identify the local application using its existing health contract."""
    try:
        response = httpx.get(url + '/api/health', timeout=1, trust_env=False)
        if response.status_code != 200:
            return False
        health = response.json()
        return (health.get('app_id') == 'polyfootball-studio'
                and health.get('mode') == 'offline_research'
                and health.get('revision') == RUNTIME_REVISION
                and health.get('status') == 'ok')
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def _bind_socket(port=PORT):
    """Reserve the port before starting Uvicorn, including on Windows."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind((HOST, port))
        return listener
    except OSError:
        listener.close()
        raise


def _open_when_ready(url=URL):
    for _ in range(40):
        if _is_polyfootball(url):
            webbrowser.open(url)
            return
        time.sleep(.25)


def main():
    listener = None
    url = URL
    # Prefer the standard port, then stable alternatives for reopening the same instance.
    for port in range(PORT, PORT + 6):
        url = f'http://{HOST}:{port}'
        try:
            listener = _bind_socket(port)
            break
        except OSError:
            # An instance may still be starting. Never terminate an unknown service.
            for attempt in range(2):
                if _is_polyfootball(url):
                    print(f'PolyFootball já está aberto em {url}', flush=True)
                    webbrowser.open(url)
                    return 0
                if attempt == 0:
                    time.sleep(.25)
    if listener is None:
        try:
            listener = _bind_socket(0)
            url = f'http://{HOST}:{listener.getsockname()[1]}'
        except OSError as exc:
            print(f'Não foi possível reservar uma porta local. ({exc})', file=sys.stderr)
            return 1

    try:
        print(f'PolyFootball disponível em {url}', flush=True)
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()
        server = uvicorn.Server(uvicorn.Config('backend.app.main:app', host=HOST,
                                               port=listener.getsockname()[1]))
        server.run(sockets=[listener])
        return 0 if server.started else 1
    finally:
        listener.close()


if __name__ == '__main__':
    sys.exit(main())
