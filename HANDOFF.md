# Repasse do projeto

- Objetivo atual do usuário é um backtest simples, com opções próximas dos criadores de robôs.
- Interface principal reduzida a Novo backtest e Relatórios.
- Formulário segue entrada, gestão, saída, filtros e período. Premissas técnicas ficam recolhidas.
- Relatórios preservam gráficos, faixas, cruzamentos, operações, exportações e replay.
- Polymarket usa barras históricas e execução hipotética. Layback ainda sem odds históricas integradas.
- Paridade integral com o robô depende de dados e suporte a gap, ticks, livro, parciais e saídas compostas.
- Fontes e histórico anterior estão em ia/retomada/PLAN.md e ia/retomada/HANDOFF.md local.
- Validação inclui pytest, Ruff, testes de renderização e build do frontend.
- Navegador integrado não alcançou o servidor local durante esta sessão. Validação visual pendente.
- Corrigida a validação de origem para a porta local alternativa. JS e CSS retornaram HTTP 200 em teste.
- Inicializador agora reutiliza instâncias identificadas e procura outra porta se 8000 estiver ocupada.
- Testes de conflito de porta e reabertura passaram. Nenhum serviço desconhecido é encerrado.
