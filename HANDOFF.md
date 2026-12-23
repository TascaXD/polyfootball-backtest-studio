# Repasse do projeto

- Objetivo atual do usuário é um backtest simples, com opções próximas dos criadores de robôs.
- Interface principal reduzida a Novo backtest e Relatórios.
- Formulário usa oito abas e resumo lateral. A disponibilidade dos campos vem de /api/form-capabilities.
- Relatórios usam cartões com curvas reais amostradas e comparação de até três versões.
- Curva detalhada alterna operação, dia, semana ou mês, em USDC ou stakes.
- Polymarket usa barras históricas e execução hipotética. Layback ainda sem odds históricas integradas.
- Paridade integral com o robô depende de dados e suporte a gap, ticks, livro, parciais e saídas compostas.
- Fontes e histórico anterior estão em ia/retomada/PLAN.md e ia/retomada/HANDOFF.md local.
- Validação inclui pytest, Ruff, testes de renderização e build do frontend.
- Navegador integrado não alcançou o servidor local durante esta sessão. Validação visual pendente.
- Inicializador usa porta alternativa e a origem local é aceita para os arquivos da interface.
- Reiniciar o servidor local para carregar os novos endpoints após atualização.
- Arquivo de evidências de mercado em SQLite, com coleta pública Polymarket e importação autorizada Betfair/Layback. Comandos em MARKET_DATA.md.
- Negócios públicos conciliados por token podem complementar barras. Livro, esportes e odds externas ainda exigem conciliação antes de simulações.
- Consulta pública validada. Pré-jogo separado usa 6.393 partidas Football-Data com odds e horário; não representa Polymarket.
- Inicializador verifica revisão do servidor para evitar reabrir versões antigas.
