import json

import httpx
import pytest

from backend.app.market_archive import (
    betfair_records,
    import_prices,
    layback_records,
    recent_trades,
    save,
    snapshot_book,
    stream_records,
    summary,
    trade_candles,
)


def test_price_import_is_idempotent_and_not_execution(tmp_path):
    db = tmp_path / 'evidence.sqlite'
    doc = {'source': 'POLYMARKET_DATA_API_V2', 'token_id': '123',
           'resolution_seconds': 60, 'observations': [{'timestamp': 1700000000, 'price': .42}]}
    assert import_prices(db, doc) == 1
    assert import_prices(db, doc) == 0
    assert summary(db)['kinds'] == {'price_history': 1}
    doc['observations'].append({'timestamp': 1700000060, 'price': float('nan')})
    with pytest.raises(ValueError):
        import_prices(db, doc)
    assert summary(db)['records'] == 1


def test_stream_keeps_deltas_and_disconnects(tmp_path):
    lines = [json.dumps({'kind': 'message', 'received_ns': 1700000000000000000,
                         'payload': [{'event_type': 'price_change', 'price_changes': []}]}),
             json.dumps({'kind': 'disconnect', 'received_ns': 1700000001000000000})]
    db = tmp_path / 'stream.sqlite'
    assert save(db, stream_records(lines)) == 2
    assert save(db, stream_records(lines)) == 0
    assert summary(db)['kinds'] == {'session_disconnect': 1, 'stream_price_change': 1}


def test_betfair_and_authorized_layback(tmp_path):
    db = tmp_path / 'other.sqlite'
    lines = ['{"pt":1700000000000,"mc":[{"id":"1.123","rc":[{"ltp":2.1}]}]}']
    assert save(db, betfair_records(lines)) == 1
    assert save(db, betfair_records(lines)) == 0
    doc = {'source': 'LAYBACK_AUTHORIZED', 'observations': [
        {'market_id': 'x', 'timestamp': '2024-01-01T12:00:00Z', 'back': 2.1, 'lay': 2.2}]}
    assert save(db, layback_records(doc)) == 1
    assert save(db, layback_records(doc)) == 0
    doc['observations'][0]['back'] = 0
    with pytest.raises(ValueError):
        save(db, layback_records(doc))
    assert summary(db)['records'] == 2


def test_public_reads_and_validation():
    def respond(request):
        return httpx.Response(200, json={'bids': [], 'asks': []} if request.url.path == '/book'
                              else {'data': [], 'pagination': {}})
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert snapshot_book(client, '123')['bids'] == []
        assert recent_trades(client, '0x' + 'a' * 64)['data'] == []
        with pytest.raises(ValueError):
            snapshot_book(client, 'bad')
        with pytest.raises(ValueError):
            recent_trades(client, 'bad')


def test_public_trades_build_closed_bars_without_duplicate_pages(tmp_path):
    db = tmp_path / 'trades.sqlite'
    trades = [{'token_id': '123', 'timestamp': 1700000000, 'price': .4, 'size': 10,
               'transaction_hash': 'a'},
              {'token_id': '123', 'timestamp': 1700000010, 'price': .6, 'size': 5,
               'transaction_hash': 'b'}]
    save(db, [('polymarket', 'recent_trades_page', 'condition', None, str(i), {'data': trades})
              for i in range(2)])
    bar = trade_candles(db)['123'][0]
    assert (bar.open, bar.high, bar.low, bar.close, bar.volume) == (.4, .6, .4, .6, 15)
    assert bar.source == 'POLYMARKET_PUBLIC_TRADES'
