import pytest

from backend.app.book_depth import quote


def test_depth_partial_and_limit():
    book = {'asks': [{'price': '.6', 'size': 2}, {'price': '.5', 'size': 3}],
            'bids': [{'price': '.4', 'size': 4}]}
    result = quote(book, 'BUY', 6, '.6')
    assert (result['filled'], result['remaining'], result['average_price']) == ('5', '1', '0.54')
    assert quote(book, 'BUY', 6, '.5')['filled'] == '3'
    assert quote(book, 'SELL', 4, '.45')['average_price'] is None
    book['bids'][0]['price'] = '.51'
    with pytest.raises(ValueError):
        quote(book, 'SELL', 4, '.45')
