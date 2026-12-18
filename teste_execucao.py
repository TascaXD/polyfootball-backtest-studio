"""EXP-001 v1. Compra FAK sintética em um único nível, sem rede."""
from decimal import Decimal as D
import unittest


def compra(preco, disponivel, limite=D("0.50"), pedido=20):
    quantidade = min(pedido, disponivel) if preco <= limite else 0
    taxa = (quantidade * D("0.05") * preco * (1 - preco)).quantize(D("0.00001"))
    return quantidade, pedido - quantidade, preco * quantidade + taxa


class TesteFAK(unittest.TestCase):
    def test_integral(self):
        self.assertEqual(compra(D("0.50"), 30), (20, 0, D("10.25")))

    def test_parcial(self):
        self.assertEqual(compra(D("0.50"), 8), (8, 12, D("4.10")))

    def test_fora_do_limite(self):
        self.assertEqual(compra(D("0.51"), 20), (0, 20, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
