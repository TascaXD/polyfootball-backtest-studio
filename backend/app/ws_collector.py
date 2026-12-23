"""Optional bounded, public market-data collector. Never sends trading commands."""

import argparse
import json
import time
from pathlib import Path
from uuid import uuid4

MARKET_WS = 'wss://ws-subscriptions-clob.polymarket.com/ws/market'
SPORTS_WS = 'wss://sports-api.polymarket.com/ws'


def _record(stream, session, kind, payload=None):
    stream.write(json.dumps({'session': session, 'received_ns': time.time_ns(),
                             'kind': kind, 'payload': payload}, ensure_ascii=False) + '\n')
    stream.flush()


def collect(channel: str, tokens: list[str], destination: Path, seconds: int = 60,
            max_messages: int = 10000):
    from websockets.sync.client import connect

    if channel not in ('market', 'sports') or seconds < 1 or max_messages < 1:
        raise ValueError('Parâmetros de coleta inválidos')
    if channel == 'market' and (not tokens or any(not token.isdecimal() for token in tokens)):
        raise ValueError('Forneça apenas identificadores públicos de tokens')
    endpoint = MARKET_WS if channel == 'market' else SPORTS_WS
    destination.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + seconds
    count = 0
    session = str(uuid4())
    with destination.open('a', encoding='utf-8') as stream:
        _record(stream, session, 'start', {'channel': channel, 'tokens': tokens})
        try:
            with connect(endpoint, open_timeout=10, close_timeout=3, max_size=8 * 1024 * 1024) as ws:
                if channel == 'market':
                    ws.send(json.dumps({'assets_ids': tokens, 'type': 'market'}))
                next_ping = time.monotonic() + 10
                while time.monotonic() < deadline and count < max_messages:
                    if channel == 'market' and time.monotonic() >= next_ping:
                        ws.send('PING')
                        next_ping = time.monotonic() + 10
                    try:
                        message = ws.recv(timeout=min(1, max(.01, deadline - time.monotonic())))
                    except TimeoutError:
                        continue
                    if message in ('ping', 'PING'):
                        ws.send('pong' if message == 'ping' else 'PONG')
                        continue
                    if message in ('pong', 'PONG'):
                        continue
                    try:
                        payload = json.loads(message)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        _record(stream, session, 'invalid_message')
                        continue
                    _record(stream, session, 'message', payload)
                    count += 1
        except Exception as exc:
            _record(stream, session, 'disconnect', type(exc).__name__)
            raise
        finally:
            _record(stream, session, 'end', {'messages': count})
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('channel', choices=['market', 'sports'])
    parser.add_argument('--token', action='append', default=[])
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--max-messages', type=int, default=10000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(collect(args.channel, args.token, args.output, args.seconds, args.max_messages))


if __name__ == '__main__':
    main()
