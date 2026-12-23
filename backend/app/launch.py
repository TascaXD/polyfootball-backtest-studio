"""Start the local server and open the browser when its health check responds."""

import threading
import time
import webbrowser

import httpx
import uvicorn

URL = 'http://127.0.0.1:8000'


def _open_when_ready():
    for _ in range(40):
        try:
            response = httpx.get(URL + '/api/health', timeout=1, trust_env=False)
            if response.status_code == 200 and response.json().get('mode') == 'offline_research':
                webbrowser.open(URL)
                return
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(.25)


if __name__ == '__main__':
    threading.Thread(target=_open_when_ready, daemon=True).start()
    uvicorn.run('backend.app.main:app', host='127.0.0.1', port=8000)
