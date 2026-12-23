# Índice do projeto
- **PolyFootball Backtest Studio local**. Abrir `iniciar.cmd`; ler README.md, ia/f1/HANDOFF.md e ia/f1/PILOTO.md antes de retomar.
- ia/f1/VIABILIDADE.md — EXP-003, fontes públicas da Copa, cruzamento medido de 43 partidas e 86 contratos, decisão sobre motores e próximo piloto.
- ia/f1/PILOTO.md — EXP-004, motor com dados observados, 65 partidas vinculadas, 18 tipos de mercados, backtest piloto e limitações.
- AGENTS.md — regras vigentes e coordenação.
- AUDITORIA.md — evidências e limitações da pesquisa, incluindo EXP-001 v1.
- ia/retomada/PLAN.md — fases e direção aprovada. Consultar repasse local ia/retomada/HANDOFF.md.
- teste_execucao.py — FAK sintética, EXP-001 v2.
- reconciliar_dados.py — reconciliação offline por ID exato, exemplo sintético.
- teste_reconciliacao.py — regressões de um-para-muitos, lacunas, vazio e duplicidades.
- ia/ambiente/PLAN.md — escopo desta etapa.

A rotina não valida lucro ou identidades históricas e não consulta plataformas. Dados privados permanecem excluídos do Git.

Ambiente Python 3.14.4: criar com `python -m uv venv .venv`, instalar com `python -m uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt`. Testar com `.venv\Scripts\python.exe -B -m pytest -q`. Rodar exemplo com `.venv\Scripts\python.exe -B reconciliar_dados.py`.
