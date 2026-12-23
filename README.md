# PolyFootball Backtest Studio

Aplicativo local de backtest de futebol com dados históricos da Polymarket e relatórios inspirados no Backtest Layback. Mantém configurações e resultados no computador.

## Prévia

![PolyFootball Backtest Studio](docs/screenshots/polyfootball-studio.png)

## Abrir

Execute `iniciar.cmd` na raiz. A interface abre em `http://127.0.0.1:8000`. Para encerrar, use Ctrl+C na janela do servidor.

Para preparar uma nova cópia do ambiente:

```cmd
python -m uv sync
cd frontend
npm ci
npm run build
cd ..
iniciar.cmd
```

Os arquivos históricos ficam em `data/`, excluídos do Git. Consulte [viabilidade](ia/f1/VIABILIDADE.md) e [piloto](ia/f1/PILOTO.md) para fontes, hashes e condições de uso. A base da Copa requer os seis arquivos com nomes definidos em `backend/app/dataset.py`. A importação complementar Football-data pode ser executada individualmente ou pelo comando `python -m backend.app.ingest download-football`; ela reúne resultados e odds de fechamento, sem reconstruir negociações Polymarket. Uso pessoal compatível com os termos das fontes. Não redistribuir dados de terceiros.

## Recursos disponíveis

A interface principal tem duas áreas, **Novo backtest** e **Relatórios**. O formulário
organiza entrada, gestão, placar, estatísticas, histórico, times e ligas, saída e configurações
em abas com resumo lateral. A disponibilidade de cada campo está descrita na aba correspondente.
Após executar, o relatório abre automaticamente. É possível editar a configuração e testar
outra versão. A lista de relatórios mostra cartões com métricas e a curva acumulada.

O formulário segue a organização do [manual do Layback Bot para Polymarket](https://bot-polymarket.layback.trade/guia).
A equivalência é parcial. Não há histórico de odds de exchange Layback ligado ao simulador.
Gap real, ticks, liquidez de livro, correspondência parcial e filtros compostos de saída
exigem dados ou implementação adicionais. Volume na barra não representa liquidez de livro.
Os módulos anteriores de análise e importação continuam disponíveis pela API ou pelos
comandos documentados, fora da navegação principal.

O catálogo local de fontes e a verificação declarativa de opções dos robôs estão descritos em
[Base de fontes](ia/f1/BASE_FONTES.md). A importação é local e não altera a base do simulador.

- Construtor com mercados 1X2, totais de gols HT/FT/2H, condições, indicadores aritméticos, grupos AND/OR, placares, times, períodos, banca, taxas, risco e regras de saída.
- Cenários de execução com preços históricos observados por minuto, limites, TTL, atraso, Maker/Taker e sensibilidade adversa. A posição LAY é representada pela compra do token oposto, usando responsabilidade em USDC.
- Relatórios de curva acumulada por operação, dia, semana ou mês, em USDC ou stakes.
  Incluem drawdown, períodos, faixas, combinações, prévia retrospectiva e operações individuais.
  Exportações Excel, CSV e JSON.
- Replay acessível pelas operações do relatório. A API também mantém recursos de varredura, portfólio e auditoria.
- Importação de relatórios CSV/XLSX históricos com reconciliação de P/L, comissão e responsabilidade. Moeda e caráter real/simulado ficam explícitos.
- Módulos opcionais de ingestão pública, Poisson matemático e coleta WebSocket limitada. A coleta só roda quando invocada explicitamente pelo CLI.

## Validar

```cmd
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check .
cd frontend
node --test tests\backtest-form.test.mjs tests\report-cards.test.mjs tests\performance.test.mjs
npm run build
```

## Limitações da versão

Os preços da Copa provêm de barras de negociações. Liquidez de livro, prioridade de fila, preço executável, taxas históricas exatas por contrato e instante real de liberação de capital precisam de cobertura adicional. Os fills são cenários hipotéticos. O modelo Poisson é uma ferramenta matemática isolada; preço reconstruído não entra silenciosamente na simulação de preços observados.

O conjunto atual de partidas ligadas à Polymarket é de um torneio. A base complementar de três anos não contém os estados ao vivo nem preços Polymarket necessários para um backtest comparável. A fórmula LAY CASA original foi preservada, mas faltam seus indicadores temporais, como xG, cruzamentos certos e posse. Os controles de placar são variantes de pesquisa. O uso de portfólio agrega bancas independentes; a prévia filtra operações existentes sem recalcular banca ou decisões. A plataforma é local, de pesquisa offline, e não inclui ordens reais. A [restrição geográfica oficial](https://docs.polymarket.com/api-reference/geoblock) deve ser reavaliada antes de qualquer proposta operacional.
# Análises de risco e histórico pela API

O endpoint de portfólio permite selecionar backtests para consultar sobreposição de partidas,
simultaneidade, cenários de pesos e bootstrap empírico por partida. Os pesos
escalam resultados já simulados de bancas independentes.
Informe uma banca compartilhada opcional para reaplicar a restrição de caixa
às operações existentes. O cenário mantém os valores originais e não refaz
os sinais ou a liquidez.

O endpoint de histórico aceita CSV/XLSX compatível com as colunas do relatório
Layback e informe origem, moeda e versão quando conhecidas. O registro SQLite
local mantém revisões e deduplica operações. Arquivos sem ID único usam uma
identidade composta sujeita a ambiguidades. Relatórios antigos resumidos
precisam ser reimportados para preencher o registro individual.

O endpoint de auditoria consulta a estabilidade por blocos e a janela recente.
Para Real × esperado, importe JSON com uma lista de objetos contendo
`probability`, `training_cutoff`, `forecast_at`, `entry_at`, `payoff_1`,
`payoff_0` e, quando liquidado, `outcome` igual a 0 ou 1. Datas exigem fuso.
Payoffs devem incluir custos na mesma moeda. A validação temporal depende
das datas declaradas. Os resultados incluem Brier e faixas de calibração.
O Monte Carlo usa os payoffs declarados e resultados binários independentes,
com semente fixa. Correlação e capital simultâneo ficam fora desse cenário.

Na API de otimização, a seleção walk-forward escolhe a variante no treino e
avalia apenas a escolhida na janela seguinte. Resultados ainda não resolvidos
no corte são excluídos do treino. O diagnóstico por blocos compara o maior
P/L médio diário entre variantes elegíveis e é exploratório. A seleção usa
yield, portanto o diagnóstico não testa diretamente o critério de seleção.

A reconstrução local de eventos StatsBomb e suas limitações estão em
[fontes temporais](ia/f1/FONTES_TEMPORAIS.md). O atraso de disponibilidade é
uma hipótese explícita e o vínculo entre partidas exige revisão.

Os relatórios oferecem dimensões de entrada por dia, hora e dia da semana
em BRT. Dados e registros privados permanecem em `data/`.
