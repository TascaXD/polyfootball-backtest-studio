# Dados de mercado

## Copa 2026 e relógio de jogo

O arquivo opcional [OpenFootball](https://raw.githubusercontent.com/openfootball/worldcup.json/master/2026/worldcup.json)
em `data/wc_open.json` complementa a Copa quando faltam estados esportivos. Exige
mandante, visitante, início UTC coincidente e gols compatíveis com HT e FT.
O relógio reconstruído presume intervalo de 15 minutos, ignora o tempo extra
e não comprova quando cada gol foi recebido. Use o filtro de relógio observado
para excluir essas partidas. As barras de preço continuam vindo do mercado.

`python -m backend.app.worldcup_finals` retoma até dez páginas por mercado
1X2 dos dois últimos jogos. Os preços são parciais. O contador de jogos
indica presença de preços em algum mercado, sem garantir uma entrada.

`python -m backend.app.book_depth livro.json BUY 10 0.55` calcula o consumo
hipotético de até dez contratos ao limite de 0,55 num snapshot de bids/asks.
Informe listas de níveis com price e size. O cálculo bruto não inclui taxas,
fila ou latência e não transforma deltas ou barras em livro histórico.

Execute os comandos no `cmd.exe` na raiz do projeto. Substitua os identificadores e datas pelos valores públicos desejados. Os arquivos ficam em `data/`, fora do Git.

## Polymarket

```cmd
.venv\Scripts\python.exe -m backend.app.market_archive probe
.venv\Scripts\python.exe -m backend.app.market_archive fetch-prices TOKEN_PUBLICO 2026-06-01T00:00:00Z 2026-06-02T00:00:00Z
.venv\Scripts\python.exe -m backend.app.market_archive book TOKEN_PUBLICO
.venv\Scripts\python.exe -m backend.app.market_archive trades CONDITION_ID --pages 3 --limit 100
.venv\Scripts\python.exe -m backend.app.market_archive status
```

`probe` consulta Gamma, livro, histórico de uma hora e negócios, sem gravar. O histórico pode retornar vazio. `trades` limita a paginação e informa se há mais páginas. A disponibilidade e os limites dependem da API.

Para registrar o livro e as atualizações ao vivo durante um período limitado

```cmd
.venv\Scripts\python.exe -m backend.app.ws_collector market --token TOKEN_PUBLICO --seconds 300 --output data\market_stream.jsonl
.venv\Scripts\python.exe -m backend.app.ws_collector sports --seconds 300 --output data\sports_stream.jsonl
.venv\Scripts\python.exe -m backend.app.market_archive import-stream data\market_stream.jsonl
.venv\Scripts\python.exe -m backend.app.market_archive import-stream data\sports_stream.jsonl
```

O arquivo preserva mensagens e desconexões. Deltas exigem reconstrução e validação de sequência antes de representar um livro executável. O canal esportivo pode atrasar ou omitir eventos. O histórico de preços não contém o livro passado. Hashes de transação dos negócios são preservados para auditoria externa. A documentação oficial descreve outras opções de dados on-chain, que podem ter custos próprios.

## Betfair e Layback

```cmd
.venv\Scripts\python.exe -m backend.app.market_archive import-betfair ARQUIVO_AUTORIZADO.bz2
.venv\Scripts\python.exe -m backend.app.market_archive import-layback ARQUIVO_AUTORIZADO.json
```

Betfair aceita mensagens históricas JSON por linha, compactadas em BZ2 ou em texto. Confira a licença e o preço na conta antes de obter arquivos. A Betfair lista períodos e amostras gratuitos na [documentação](https://support.developer.betfair.com/hc/en-us/articles/31953038006556-What-free-historical-data-packages-are-available). O importador preserva alterações de mercado, incluindo deltas.

Para Layback, converta apenas dados autorizados ao formato local

```json
{"source":"LAYBACK_AUTHORIZED","observations":[{"market_id":"id-local","timestamp":"2026-06-01T12:00:00Z","back":2.1,"lay":2.2}]}
```

Não há conexão automática ou licença de histórico Layback incluída.

## Uso e limites

O catálogo de fontes do aplicativo mostra as contagens de evidências. Negócios públicos com tamanho e horário podem complementar barras da Polymarket quando o token já está ligado a um contrato do arquivo de partidas. O simulador mantém a execução hipotética. Fontes de preços sem volume, livro, eventos esportivos e odds Betfair/Layback ficam arquivados para auditoria e ainda exigem conciliação temporal e de partidas antes de alimentar outras simulações. Reinicie o servidor após importar para recarregar o arquivo em memória. Nenhum comando envia ordens ou compra dados.
