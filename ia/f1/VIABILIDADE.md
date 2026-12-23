# EXP-003 v1 — viabilidade histórica da Polymarket

## Decisão e escopo

Hipótese: uma amostra gratuita de futebol pode vincular estado da partida, mercado, tokens e resolução antes de ampliar o motor. Período: Copa de 2026, atualização esportiva de 21/06 a 19/07. Universo: 68 partidas com estado esportivo publicado. Pesquisa documental e consultas DuckDB locais, sem instalação, conta, ordens ou alteração do backend. Sem simulação financeira nesta versão.

## Fontes e evidências

- [TickFoundry](https://tickfoundry.com/research/polymarket-world-cup-dataset) e [Kaggle, versão 2](https://www.kaggle.com/datasets/madrading/polymarket-2026-fifa-world-cup-order-book). O fornecedor declara barras de midpoint e spread, negociações, estado de jogo e livro L2 detalhado para a final. Licenças por origem: pmxt CC BY 4.0 e TickFoundry CC BY-NC 4.0. Restringir o uso à pesquisa permitida e verificar termos antes de eventual uso comercial.
- Quatro arquivos públicos obtidos individualmente pela API do Kaggle, armazenados em `data/` (ignorado pelo Git). Cerca de 24 MB no total. O conjunto integral anunciado tem 2,8 GB. O endpoint Gamma direto falhou por DNS. A referência de mercados contém 38.689 linhas, enquanto a tabela de resoluções contém 39.497; tratar essa diferença antes de ampliar cobertura.

| Arquivo local | Bytes | SHA256 |
|---|---:|---|
| `copa2026_sports_state.parquet` | 245380 | `54abd49fbb8ea82621213e424527ca9a7d9893701f8c665c82d155b051b48bc5` |
| `copa2026_reference_events.csv` | 187752 | `80df46d6a01f123301d11c4457fe7aa24e112d55714d7eaefa9790450302f290` |
| `copa2026_reference_markets.csv` | 14965294 | `663292cefd87ae472aec6c4ba0bc4fdfb16b5a020699c5d5f587edc427fa03e4` |
| `copa2026_outcomes.csv` | 8335119 | `602eeb1b70ed4ad174c4c232d6f92ca5a182678c47a078db8c85fe87b12d7f9a` |

## Resultados medidos

Método: DuckDB, fuso UTC; título do evento igual, sem distinção de caixa, a `home_team || ' vs. ' || away_team`, data final do slug igual à data UTC do primeiro `ts_recv_ns`. Para cada vínculo, localizar evento `-more-markets`, selecionar pergunta exata com sufixo `: 1st Half O/U 0.5` ou `: O/U 1.5`, juntar resolução por `market_id` e `condition_id`. Ler referências de mercados e resoluções com `all_varchar=True` para preservar identificadores longos.

| Medição | Resultado |
|---|---:|
| Atualizações esportivas | 6.544 |
| Jogos com atualização ao vivo e encerramento | 68/68 |
| Placar nulo, timestamp de atualização nulo, duplicata `(game_id, ts_recv_ns)` | 0 / 0 / 0 |
| Vínculos exatos únicos | 43/68 |
| Jogos sem vínculo pelo critério inicial | 25/68 |
| Mercados Over 0.5 HT identificados e resolvidos | 43/43 |
| Mercados Over 1.5 FT identificados e resolvidos | 43/43 |
| Contratos com ambos os IDs de token preenchidos | 86/86 |
| Resultados Over/Under HT | 27/16 |
| Resultados Over/Under FT | 35/8 |

Exemplo confirmado: Spain vs. Saudi Arabia, evento 351751; mercados derivados no evento 511448, ambos Over com resolução marcada como verdadeira. Os rótulos de contratos são `Over` e `Under`, embora o arquivo de referência chame os campos de token de `yes_token_id` e `no_token_id`. Validar ordem dos rótulos antes de operar a representação. O cruzamento ainda requer validação manual; o critério de data usa primeira atualização recebida e é preliminar. As contagens de Over são resoluções do universo identificado, não resultados de estratégia. Preços e execução ainda não carregados.

## Dados complementares e motores

- `charts.csv` local tem 76.991 linhas, 2.268 Brasil, 57 partidas com gols sem minutos, 83 inconsistências entre contagem e minutos e 30 chaves compostas duplicadas. Origem/licença não confirmadas. Manter em quarentena. Avaliar [openplay](https://github.com/nlbair/openplay), [StatsBomb Open Data](https://github.com/hudl/open-data) e [football-data](https://football-data.co.uk/) após revisão de termos e cobertura; eventos retrospectivos não provam quando uma informação chegou ao bot.
- [PMXT](https://archive.pmxt.dev/) fornece arquivos horários de mercado; filtrar janelas específicas e avaliar lacunas. [SII-WANGZJ](https://huggingface.co/datasets/SII-WANGZJ/Polymarket_data) oferece histórico grande de transações on-chain; útil para extensão e reconciliação, sem reconstituir fila integral só com negócios.
- Python/DuckDB próprio como referência do piloto. [pm-hftbacktest](https://github.com/mileswangs/pm-hftbacktest) opcional com livro L2, fila e latência; licença MIT. A versão 1.0.12 exige NumPy <2.3, incompatível com o ambiente local Python 3.14.4/NumPy 2.5.5. Se necessário, teste isolado Python 3.13 após confirmar dependências. [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) é candidato posterior para múltiplos mercados e portfólio; maior custo de configuração. Não instalar agora.

## Próximo experimento

EXP-004: selecionar dez jogos dos 43 por critério cronológico pré-fixado. Confirmar IDs, rótulos, regras de resolução e consistência placar/mercado; medir lacunas e sincronização em UTC. Obter preços de uma fonte auditável (barras/tape ou recorte temporal), respeitar disponibilidade temporal, sem preencher artificialmente lacunas. Primeiro sinal simples Over 0.5 HT em 0x0, depois Over 1.5 FT. Usar resultado publicado e reportar separadamente estimativa de preço e execução hipotética com spread, taxa por contrato/data e atraso. Livro L2 necessário para teste aprofundado de liquidez/fila; comparar modelos de fill por cenários. Manter LAY CASA para etapa seguinte, estratificado por 0x0/1x1/2x2, preservando fórmula e responsabilidade. Sem alegação de lucro ou validação operacional. Revalidar restrição territorial antes de qualquer mudança de escopo.
