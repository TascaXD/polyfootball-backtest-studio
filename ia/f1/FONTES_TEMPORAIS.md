# Fontes temporais

## Avaliação

- [StatsBomb Open Data](https://github.com/hudl/open-data) disponibiliza eventos de competições selecionadas. Consultar a licença no repositório. Eventos permitem reconstruir algumas contagens. A disponibilidade histórica da informação exige hipótese explícita. Nenhuma partida foi conciliada nesta etapa.
- [Football-Data](https://football-data.co.uk/data) oferece resultados, estatísticas finais e odds em CSV. Não fornece, nesta avaliação, snapshots por minuto para preencher a fórmula original.
- [API-Football](https://www.api-football.com/documentation-v3) documenta estatísticas e eventos de partidas. Cobertura histórica por minuto, licenciamento e custo precisam de confirmação por plano.
- [Sportmonks](https://docs.sportmonks.com/v3) documenta endpoints e odds. Confirmar cobertura, acesso histórico e condições comerciais antes da integração.

## Importação local

O importador recebe JSONL com `match_id`, `provider`, `provider_match_id`,
`field`, `value`, `event_at`, `observed_at`, `available_at`,
`ingested_at` e `revision`. Datas exigem fuso. O vínculo de IDs e a
disponibilidade devem ser verificados na origem antes de importar.

Execute `.venv\\Scripts\\python.exe -m backend.app.import_statistics caminho.jsonl`
com a aplicação encerrada. Reinicie para carregar a base. Os registros são
locais em `data/statistics.sqlite`. A cobertura exibida indica campos conhecidos
do adaptador e da fonte selecionada. A cobertura efetiva por minuto depende da consulta.
