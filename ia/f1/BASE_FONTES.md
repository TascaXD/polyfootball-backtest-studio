# Base local de fontes e compatibilidade de robôs

## Escopo

O registro SQLite reúne partidas de arquivos locais sem chamadas HTTP, chaves ou assinaturas. O banco fica em `data/source_registry.sqlite`, fora do Git. O simulador mantém sua base original. A nova base não alimenta automaticamente os backtests nem executa ordens.

O catálogo distingue importadores locais e APIs desativadas por cotas ou autenticação. Verifique os termos de cada fonte antes de importar ou compartilhar. Football-Data.co.uk permite uso privado conforme sua política e limita a automação. StatsBomb exige atribuição e possui restrições comerciais e de redistribuição. Confira a licença de cada item Wyscout.

## Importação

Os comandos abaixo não acessam a rede. Sem `--write`, a importação é ensaiada em memória, inclusive contra uma cópia do banco existente. Use uma competição e temporada canônicas iguais para todas as fontes.

```cmd
.venv\Scripts\python.exe -m backend.app.source_registry catalog
.venv\Scripts\python.exe -m backend.app.source_registry import football_data_uk BRA_SERIE_A 2024 data\football_data_bra.csv
.venv\Scripts\python.exe -m backend.app.source_registry import football_data_uk BRA_SERIE_A 2024 data\football_data_bra.csv --write
.venv\Scripts\python.exe -m backend.app.source_registry summary
```

OpenFootball recebe um JSON de temporada. StatsBomb recebe o arquivo de partidas de uma competição e temporada. Wyscout recebe o JSON de partidas e `--teams caminho.json` com a lista de equipes. `normalized_local` recebe uma lista de objetos com `external_id`, `day`, `home`, `away`, `home_score`, `away_score`, `score_kind` e `metrics` opcional. Use esse último para uma origem autorizada identificada separadamente, sem misturar fornecedores sob o mesmo identificador.

Datas são dias de calendário. O vínculo exige competição, temporada, dia e mando iguais. Para grafias diferentes, forneça `--aliases` com um JSON de nomes alternativos para nomes canônicos desde a primeira importação. Datas divergentes e IDs conflitantes ficam pendentes. Alterar aliases depois de importar não religa registros antigos. Revise em uma cópia nova do banco. O hash identifica o conteúdo e impede reimportação idêntica na mesma origem e escopo.

OpenFootball e Football-Data recebem IDs locais derivados de data e nomes. Uma remarcação pode criar outra partida e exige revisão manual. A conciliação não tenta corrigir nomes por semelhança. Consulte partidas e valores por origem no painel do catálogo ou use `quality --fixture ID`.

`quality` imprime valores por partida e campo. O placar `regulation` representa tempo regulamentar declarado pelo adaptador. `reported` preserva o placar fornecido sem pressupor o mesmo tratamento de prorrogação. Os tipos não são comparados entre si. Métricas com o mesmo nome só devem ser inseridas sob a mesma chave após confirmar definições e unidades. Revisões antigas são preservadas e podem gerar divergência. `corroborated` indica igualdade entre origens cadastradas, sem comprovar independência. `single_source` indica uma origem e `divergent` indica valores diferentes.

## Perfis de robôs

O aplicativo não fornece executor real nem presume opções de plataformas externas. O painel compara a configuração com um perfil declarativo local, opcional em `data/robot_profiles.json`. Sem perfil, as opções externas ficam não verificadas. A evidência deve vir da documentação ou de verificação manual da versão da plataforma.

Exemplo de formato fictício, sem comprovação de suporte a qualquer plataforma

```json
{
  "exemplo": {
    "name": "Exemplo fictício",
    "evidence": "Referência da documentação e versão",
    "checked_on": "2026-12-23",
    "settings": {
      "market": {"values": ["MATCH_ODDS_HOME"]},
      "min_minute": {"minimum": 1, "maximum": 90}
    },
    "conditions": {"minute": [">="]},
    "formulas": [],
    "groups_or": false,
    "rules_and": true
  }
}
```

Os nomes das opções seguem `Strategy` em `backend/app/simulator.py`. Uma fórmula só é marcada como documentada se a expressão exata estiver cadastrada. Regras de grupos exigem suporte explícito a OU e combinações exigem E. Parâmetros de latência, spread, taxas e idade dos dados são premissas da simulação. O perfil não verifica combinações complexas, equivalência de execução, limites por mercado ou a autenticidade da evidência. Confira esses pontos na plataforma antes de operar.

## Evidência pública consultada

- [Tradeball no suporte Sportmarket](https://help.sportmarket.com/en/articles/7181852-what-is-tradeball) cita pré-jogo/ao vivo, favorito e linhas de handicap. A página não especifica todos os operadores e limites. Nenhum perfil completo foi certificado.
- [Polymarket](https://docs.polymarket.com/trading/place-orders) documenta tipos de ordem e limites de preço. Uma estratégia de futebol exige um executor próprio para interpretar sinais. O projeto não possui esse executor.

## Verificação local

A amostra existente `football_data_bra.csv` foi importada em 15 temporadas de 2012 a 2026, com 5.700 registros. Um não tem placar. A base inicial contém somente Football-Data. Não há concordância entre fontes medida. Os adaptadores StatsBomb e Wyscout precisam de arquivos reais autorizados para validação de ponta a ponta.
