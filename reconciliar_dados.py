"""Reconciliação offline por ID exato, com dados sintéticos.

Uma operação pode ter várias ordens; cada entidade é contada separadamente.
"""
import json

import duckdb


def reconciliar(operacoes, ordens):
    """Recebe IDs de operações e pares (ID da ordem, ID da operação)."""
    operacoes = list(operacoes)
    ordens = list(ordens)
    if any(not isinstance(id_operacao, str) for id_operacao in operacoes):
        raise TypeError("IDs de operações devem ser texto")
    if any(not isinstance(id_ordem, str) or not isinstance(id_operacao, str)
           for id_ordem, id_operacao in ordens):
        raise TypeError("IDs de ordens e operações devem ser texto")
    with duckdb.connect(":memory:") as con:
        con.execute("CREATE TABLE operacoes (id VARCHAR PRIMARY KEY)")
        con.execute(
            "CREATE TABLE ordens (id VARCHAR PRIMARY KEY, operacao_id VARCHAR NOT NULL)"
        )
        operacoes = [(id_operacao,) for id_operacao in operacoes]
        if operacoes:
            con.executemany("INSERT INTO operacoes VALUES (?)", operacoes)
        if ordens:
            con.executemany("INSERT INTO ordens VALUES (?, ?)", ordens)
        totais = con.execute("""
            SELECT
                (SELECT count(*) FROM operacoes) AS operacoes,
                (SELECT count(*) FROM ordens) AS ordens,
                (SELECT count(*) FROM operacoes o WHERE EXISTS (
                    SELECT 1 FROM ordens r WHERE r.operacao_id = o.id
                )) AS operacoes_com_ordem,
                (SELECT count(*) FROM ordens r WHERE EXISTS (
                    SELECT 1 FROM operacoes o WHERE o.id = r.operacao_id
                )) AS ordens_com_operacao
        """).fetchone()
    operacoes, ordens, operacoes_com_ordem, ordens_com_operacao = totais
    return {
        "operacoes": operacoes,
        "ordens": ordens,
        "operacoes_com_ordem": operacoes_com_ordem,
        "operacoes_sem_ordem": operacoes - operacoes_com_ordem,
        "ordens_com_operacao": ordens_com_operacao,
        "ordens_sem_operacao": ordens - ordens_com_operacao,
    }


if __name__ == "__main__":
    resultado = reconciliar(
        ["A", "B", "C"],
        [("1", "A"), ("2", "A"), ("3", "B"), ("4", "D")],
    )
    print(json.dumps(resultado, indent=2))
