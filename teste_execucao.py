"""EXP-001 v2. Compra FAK sintética em um único nível, sem rede."""
from decimal import Decimal as D
import unittest


def compra(preco, disponivel, limite=D("0.50"), pedido=20):
    if disponivel < 0 or pedido < 0:
        raise ValueError("Disponibilidade e pedido não podem ser negativos")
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

    def test_preco_parcial_distinto(self):
        self.assertEqual(compra(D("0.30"), 8), (8, 12, D("2.48400")))

    def test_preco_integral_distinto(self):
        self.assertEqual(compra(D("0.42"), 30), (20, 0, D("8.64360")))

    def test_sem_disponibilidade(self):
        self.assertEqual(compra(D("0.30"), 0), (0, 20, D("0")))

    def test_disponibilidade_negativa(self):
        for preco in (D("0.30"), D("0.51")):
            with self.subTest(preco=preco), self.assertRaises(ValueError):
                compra(preco, -3)

    def test_pedido_negativo(self):
        with self.assertRaises(ValueError):
            compra(D("0.30"), 8, pedido=-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
