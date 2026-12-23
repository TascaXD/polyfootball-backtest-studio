"""Start the local server and open the browser when its health check responds."""

import socket
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

URL = 'http://127.0.0.1:8000'
HOST = '127.0.0.1'
PORT = 8000


def _is_polyfootball():
    """Identify the local application using its existing health contract."""
    try:
        response = httpx.get(URL + '/api/health', timeout=1, trust_env=False)
        if response.status_code != 200:
            return False
        health = response.json()
        return (health.get('app_id') == 'polyfootball-studio'
                and health.get('mode') == 'offline_research'
                and health.get('status') == 'ok')
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def _bind_socket():
    """Reserve the port before starting Uvicorn, including on Windows."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind((HOST, PORT))
        return listener
    except OSError:
        listener.close()
        raise


def _open_when_ready():
    for _ in range(40):
        if _is_polyfootball():
            webbrowser.open(URL)
            return
        time.sleep(.25)


def main():
    try:
        listener = _bind_socket()
    except OSError as exc:
        # Another instance may have reserved the port and still be starting.
        for _ in range(12):
            if _is_polyfootball():
                webbrowser.open(URL)
                return 0
            time.sleep(.25)
        print(f'Não foi possível reservar a porta {PORT}. Verifique se outro serviço a utiliza. ({exc})', file=sys.stderr)
        return 1

    try:
        threading.Thread(target=_open_when_ready, daemon=True).start()
        server = uvicorn.Server(uvicorn.Config('backend.app.main:app', host=HOST, port=PORT))
        server.run(sockets=[listener])
        return 0 if server.started else 1
    finally:
        listener.close()


if __name__ == '__main__':
    sys.exit(main())
