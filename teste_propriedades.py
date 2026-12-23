from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from teste_execucao import compra


@given(
    centavos=st.integers(min_value=0, max_value=100),
    disponivel=st.integers(min_value=0, max_value=1000),
    pedido=st.integers(min_value=0, max_value=1000),
)
def test_conservacao_do_pedido(centavos, disponivel, pedido):
    preco = Decimal(centavos) / 100
    quantidade, cancelada, debito = compra(preco, disponivel, pedido=pedido)
    assert 0 <= quantidade <= min(pedido, disponivel)
    assert cancelada >= 0
    assert quantidade + cancelada == pedido
    assert debito >= preco * quantidade
    if preco > Decimal("0.50") or disponivel == 0 or pedido == 0:
        assert quantidade == 0
        assert debito == 0
