# EXP-004 v1 — piloto real de dados e simulação hipotética

## Hipótese e critérios

Testar se partidas reais, estados do jogo, contratos e barras históricas permitem reproduzir sinais simples de futebol com preços observados, sem antecipar informações no cálculo do sinal. Amostra cronológica de dez jogos vinculados; universo completo de 65 partidas da Copa 2026. Versão de dados Kaggle 2, [fonte TickFoundry](https://tickfoundry.com/research/polymarket-world-cup-dataset). O vínculo melhorado exige título exato e diferença entre primeira atualização esportiva e horário publicado de até duas horas, com unicidade. 65/68 vinculados; não forçar três casos restantes. Tokens validados pela tabela de referência, rótulos e índice de resolução. 1.169 contratos, 18 mercados, 147.693 barras de 2.314 tokens lidas durante os intervalos dos jogos. Sem preencher lacunas.

Arquivos adicionais (ver os outros hashes em VIABILIDADE.md):

| Arquivo | Bytes | SHA256 |
|---|---:|---|
| `copa2026_candles_1m_tape.parquet` | 108654552 | `0fc26227d2fba91f4f22f31e40674e79288a97c2b1245e02a89fcb90333d63c3` |
| `copa2026_reference_tokens.csv` | 12460825 | `51d240d9e6bcda68cec187f4054f622002875c4cb9554b57c3b5c33d3b1500e3` |

## Regras da comparação

Banca 100 USDC, stake/responsabilidade 5 USDC fixa, preço de sinal apenas barra encerrada, idade máxima 3 min do preço e estado, entrada simulada Taker com atraso de 5 s, TTL 3 min, acréscimo hipotético de 1% no preço, taxa esportiva 0,05 × cotas × preço × (1 − preço), sem Builder, liquidação segundo índice publicado. A taxa adotada é a referência vigente, sem confirmação histórica por contrato. Rejeitar preços inadmissíveis, falta de volume agregado, insuficiência de banca, mudança de placar ou fase e revalidar condições no fill. Negócios agregados nunca demonstram disponibilidade de livro. Contabilizar banca até o horário de encerramento publicado, que é proxy de liberação de capital.

| Estratégia | Janela | Placar | Odds | Sinais | Execuções hipotéticas | P/L líquido USDC | Yield |
|---|---|---|---|---:|---:|---:|---:|
| Over 0.5 HT | 15–30 | 0-0 | 1,01–100 | 7 | 6 | 3,28 | 10,94% |
| Over 1.5 FT | 45–70 | 0-0 | 1,01–100 | 2 | 2 | -10,24 | -102,37% |
| LAY CASA, controle | 45–70 | 0-0 | 1,01–2,20 da seleção original | 2 | 2 | 18,52 | 185,24% |

No universo de 65 jogos, o mesmo controle Over 0.5 HT gerou 47 sinais, 42 execuções hipotéticas e -21,82 USDC. As outras cinco entradas foram rejeitadas por janela/condições ou volume agregado. Os resultados piloto são descrição da amostra, sem inferência de vantagem ou promessa de retorno. A fórmula original LAY CASA, recuperada e cadastrada separadamente nos presets, gera zero sinais pelos indicadores ausentes; resultados do controle não são reproduções do histórico original.

Medição local única: leitura e vínculo da base completa 4,277 s; simulação e relatório Over HT, com base já em memória, 0,042 s. Não extrapolar para anos de dados. A revisão independente inicial executou 36 configurações dos 18 mercados × dois lados; corrigiu-se faixa de preço e odds, e revalidação avançada, janela temporal de estado, saída e sensibilidade Maker.

## Dados complementares e referência de interface

Football-data, uso privado pessoal ([termos](https://football-data.co.uk/contact.php)): 6.396 resultados completos, temporadas 2023/24–2025/26 para Inglaterra, Alemanha, Itália, Espanha e França, Brasileirão 2023–2025 (1.140). Três horários brasileiros ambíguos em Europe/London ficaram NULL; 1.140 HT brasileiros ausentes. Um HT alemão ausente. Fonte e hashes por linha no banco local. Ainda sem junção com preços Polymarket e sem minutos/estatísticas ao vivo; não usar agregados de fim de jogo como sinais.

Referência Layback: [landing](https://backtest.layback.trade/), [manual](https://bot-polymarket.layback.trade/guia), [notas de versão](https://www.layback.trade/ptBR/novidades), [imagem oficial](https://www.layback.trade/content/cms-assets/029-dbb17fcac69cabb43737c6f9f48cae89269acc01-673x484.svg). Telas autenticadas não foram acessadas. Confirmados recursos de construtor, condições agrupadas, métricas, curvas, faixas, cruzamentos e drilldown. Interface própria construída com esses recursos, e validada visualmente com execução, gráficos, cruzamento e prévia de odds (cinco de 42 operações e P/L 5,31 USDC consistente com a tabela). Próximo marco: ampliar amostra de jogo/mercado com dados temporais e livro, confirmar taxas por data, adaptar cenários para profundidade e comparar execução hipotética com histórico de fills observados.
