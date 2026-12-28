"""Simulação pontual de uma ordem limitada contra um livro completo observado."""

import argparse
import json
from decimal import Decimal
from pathlib import Path


def quote(book, side, quantity, limit):
    quantity, limit = Decimal(str(quantity)), Decimal(str(limit))
    if side not in ('BUY', 'SELL') or not quantity.is_finite() or not limit.is_finite():
        raise ValueError('Parâmetros inválidos')
    if quantity <= 0 or not 0 < limit < 1:
        raise ValueError('Quantidade ou preço inválido')
    levels = {}
    for name in ('bids', 'asks'):
        values = {}
        for row in book[name]:
            price, size = Decimal(str(row['price'])), Decimal(str(row['size']))
            if (not price.is_finite() or not size.is_finite() or not 0 < price < 1
                    or size <= 0 or price in values):
                raise ValueError('Nível inválido ou duplicado')
            values[price] = size
        levels[name] = sorted(values.items(), reverse=name == 'bids')
    if not levels['asks'] or not levels['bids']:
        raise ValueError('Livro incompleto')
    spread = levels['asks'][0][0] - levels['bids'][0][0]
    if spread <= 0:
        raise ValueError('Livro cruzado')
    remaining, total = quantity, Decimal(0)
    for price, size in levels['asks' if side == 'BUY' else 'bids']:
        if remaining == 0 or (price > limit if side == 'BUY' else price < limit):
            break
        taken = min(remaining, size)
        total += taken * price
        remaining -= taken
    filled = quantity - remaining
    return {'filled': str(filled), 'remaining': str(remaining), 'spread': str(spread),
            'average_price': str(total / filled) if filled else None,
            'gross_value': str(total), 'hypothetical': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('side', choices=['BUY', 'SELL'])
    parser.add_argument('quantity')
    parser.add_argument('limit')
    args = parser.parse_args()
    print(json.dumps(quote(json.loads(args.file.read_bytes()), args.side, args.quantity, args.limit)))
