# Repasse do projeto

- Objetivo atual do usuário é um backtest simples, com opções próximas dos criadores de robôs.
- Interface principal reduzida a Novo backtest e Relatórios.
- Formulário usa oito abas e resumo lateral. A disponibilidade dos campos vem de /api/form-capabilities.
- Relatórios usam cartões com curvas reais amostradas e comparação de até três versões.
- Curva detalhada alterna operação, dia, semana ou mês, em USDC ou stakes.
- Negócios públicos conciliados por token podem complementar barras. Livro, esportes e odds externas ainda exigem conciliação antes de simulações.
- Consulta pública validada. Pré-jogo separado usa 6.393 partidas Football-Data com odds e horário; não representa Polymarket.
- Inicializador verifica revisão do servidor para evitar reabrir versões antigas.
- Gratuito por segundo/minuto autorizado. Perguntar antes de cotas diárias, mensais ou créditos.
- EXP-005 v1 Copa 2026, vitória visitante, 65 páginas, 32500 registros, 23 barras adicionais sem substituir originais. Todos com cursor. Sem custos. Buscar jogos novos e livro L2.
- openfootball_batch confirmou 5245 placares. charts_archive preparou 76991 partidas, 76845 com contagem consistente. Damir Devetak CC BY 4.0 DOI 10.5281/zenodo.23348754.
- EXP-006 v1 Copa 2026: 104 partidas, 68 relógios observados e 36 estimados pelo OpenFootball. Preços parciais. Ver MARKET_DATA.md.
- QA Chromium 1366 e 390 px, filtro observado e relatórios. Testes, Ruff e build aprovados.
- Retomar paginação por cursor, ampliar outras ligas, validar livro real e fontes históricas. book_depth é cálculo isolado.
