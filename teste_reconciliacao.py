"""Regressões da reconciliação de IDs em dados sintéticos."""
import unittest

import duckdb

from reconciliar_dados import reconciliar


class TesteReconciliacao(unittest.TestCase):
    def test_um_para_muitos_e_lacunas(self):
        self.assertEqual(
            reconciliar(["A", "B"], [("1", "A"), ("2", "A"), ("3", "C")]),
            {
                "operacoes": 2,
                "ordens": 3,
                "operacoes_com_ordem": 1,
                "operacoes_sem_ordem": 1,
                "ordens_com_operacao": 2,
                "ordens_sem_operacao": 1,
            },
        )

    def test_sem_registros(self):
        self.assertEqual(set(reconciliar([], []).values()), {0})

    def test_rejeita_operacao_duplicada(self):
        with self.assertRaises(duckdb.ConstraintException):
            reconciliar(["A", "A"], [])

    def test_rejeita_ordem_duplicada(self):
        with self.assertRaises(duckdb.ConstraintException):
            reconciliar(["A"], [("1", "A"), ("1", "A")])

    def test_rejeita_id_numerico(self):
        with self.assertRaises(TypeError):
            reconciliar([1], [])
        with self.assertRaises(TypeError):
            reconciliar(["1"], [("ordem", 1)])
        with self.assertRaises(TypeError):
            reconciliar(["1"], [(1, "1")])

    def test_preserva_zeros_a_esquerda(self):
        resultado = reconciliar(["01"], [("ordem", "1")])
        self.assertEqual(resultado["operacoes_sem_ordem"], 1)
        self.assertEqual(resultado["ordens_sem_operacao"], 1)
