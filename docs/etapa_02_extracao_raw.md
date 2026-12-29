# Etapa 2 — Extração e carga Raw

Implementei o download automático do ZIP disponibilizado pelo professor e a
carga dos quatro CSVs nas tabelas Raw do banco `transparencia`. A etapa está
concluída e aprovada, com versionamento na branch `feat/02-extracao-raw` e
integração à `main` por pull request.

## Arquivos da etapa

| Arquivo | Função |
| --- | --- |
| `1_extrair.py` | Entrada da extração, parâmetros e tratamento de falhas |
| `extracao.py` | Download, preservação da fonte, carga e manifesto |
| `mapeamento_raw.py` | Correspondência dos 65 cabeçalhos com as colunas SQL |
| `scripts/verificar_raw.py` | Conferência completa dos CSVs contra o banco |
| `tests/test_extracao.py` | Testes da fonte, da carga e das falhas |

## Como a carga funciona

```mermaid
flowchart TD
    D[Download público do Drive] --> Z[ZIP e quatro CSVs preservados]
    Z --> V[Conferência de checksums e cabeçalhos]
    V --> T[Início da transação e TRUNCATE das quatro Raw]
    T --> C[Leitura em blocos de 50 mil e carga por COPY]
    C --> Q[Conferência das quatro contagens]
    Q --> F[COMMIT e manifesto da execução]
    C -->|Falha de leitura ou carga| R[ROLLBACK: carga anterior preservada]
```

O download utiliza `requests`, com validação TLS, leitura em streaming, tempos
limite de conexão e leitura e até três tentativas. Uma resposta HTML é
rejeitada. O ZIP precisa conter exatamente os quatro CSVs esperados.

Guardo os arquivos originais em `data/raw/<sha256-do-zip>/`. O ZIP é mantido
como `fonte.zip`; os CSVs preservam os nomes e os bytes originais. Uma nova
versão do ZIP recebe outra pasta. Se o conteúdo não mudou, a cópia existente
é conferida e reutilizada. Cada execução tem um manifesto próprio, mesmo
quando a fonte é a mesma.

Antes de alterar o banco, confiro os checksums, os cabeçalhos completos e a
estrutura das tabelas Raw. O mapeamento considera inclusive o espaço final no
primeiro cabeçalho de `2025_Trecho.csv`.

## Preservação do conteúdo

A leitura usa separador `;`, encoding `latin-1` e o módulo `csv` do Python.
Todos os campos permanecem texto. Preservo campos vazios como strings vazias,
zeros à esquerda, espaços, acentos, aspas, quebras de linha internas, vírgulas
decimais e datas no formato original. Duplicatas são mantidas nesta camada.

Os registros são enviados ao PostgreSQL com `COPY FROM STDIN`, em blocos de
50.000 linhas. Todos os campos são delimitados por aspas no transporte para
evitar que uma string vazia seja interpretada como NULL. A conversão para
UTF-8 permite armazenar o mesmo texto no banco; o CSV original permanece em
`latin-1` no disco.

Não há conversão de datas ou valores, preenchimento, remoção de espaços ou
deduplicação. Registros com quantidade incorreta de campos ou caracteres NUL,
que o texto do PostgreSQL não aceita, interrompem a carga.

## Transação e reexecução

As quatro tabelas são recarregadas em uma única transação. O `TRUNCATE` ocorre
antes dos lotes, e o `COMMIT` somente depois da carga e da conferência das
quatro contagens. Uma falha antes do commit desfaz o `TRUNCATE` e todos os
lotes da execução, recuperando a carga anterior.

Uma trava transacional impede duas cargas deste pipeline no mesmo banco ao
mesmo tempo. O limite de espera por locks de tabela é de dez segundos.

Nesta etapa, utilizo o cursor diretamente para o `COPY`, mantendo o controle
da transação completa. As funções de apoio de `banco.py`, que confirmam cada
operação, continuam disponíveis para outros usos.

As tabelas Silver não são alteradas. Depois de uma nova carga Raw, as etapas
de transformação e análise precisam ser executadas na sequência para atualizar
as camadas posteriores.

## Executar

Na raiz do projeto, com o `.env` configurado e as tabelas da etapa 1 criadas:

```powershell
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
.\.venv311\Scripts\python.exe 1_extrair.py
```

O comando padrão baixa o ZIP do Drive automaticamente. Para reutilizar um ZIP
local em uma reexecução sem download:

```powershell
.\.venv311\Scripts\python.exe 1_extrair.py --zip-local "caminho\fonte.zip"
```

O tamanho do bloco pode ser ajustado, por exemplo, com
`--tamanho-bloco 10000`. O padrão é 50.000 registros.

O manifesto fica em `data/execucoes/<id>/manifesto.json`, com origem, horários,
checksums, contagens, resumo do conteúdo e situação da execução. As mensagens
de falha não reproduzem valores dos registros nem credenciais.

O campo `dados_confirmados` registra se o commit da carga já foi concluído.
Uma falha de gravação do manifesto depois do commit não desfaz uma carga já
confirmada no PostgreSQL; nesse caso, a conferência deve considerar o estado
do banco e os registros disponíveis da execução.

## Conferir o conteúdo carregado

Utilize o caminho do manifesto retornado pela extração:

```powershell
.\.venv311\Scripts\python.exe scripts/verificar_raw.py "data\execucoes\<id>\manifesto.json"
```

A conferência compara o checksum dos arquivos preservados, as contagens e um
resumo de todas as linhas entre CSV, manifesto e PostgreSQL. Esse resumo soma
os SHA-256 da representação JSON dos campos de cada registro, incluindo a
multiplicidade das duplicatas. Assim, a comparação não depende da ordem de
retorno das linhas no SQL. A leitura do banco é feita em blocos e em uma
transação somente leitura.

O relatório padrão fica em `.local/verificacoes/resultado_raw.json`. É
possível escolher outro arquivo com `--saida`.

## Resultados das execuções locais

Executei o comando padrão duas vezes, com download automático nas duas
execuções. Os resultados e os resumos de conteúdo foram iguais:

| CSV | Tabela | Primeira carga | Segunda carga |
| --- | --- | ---: | ---: |
| `2025_Viagem.csv` | `raw_viagem` | 341.860 | 341.860 |
| `2025_Pagamento.csv` | `raw_pagamento` | 606.916 | 606.916 |
| `2025_Passagem.csv` | `raw_passagem` | 167.260 | 167.260 |
| `2025_Trecho.csv` | `raw_trecho` | 763.349 | 763.349 |
| **Total** | | **1.879.385** | **1.879.385** |

O ZIP baixado tem 67.672.166 bytes. Seu SHA-256 é
`198855840f73e1570869a05a79144e7469f5249b5a1405c535456fee0d6798b0`, igual
ao ZIP de referência já disponível em Downloads.

O relatório comparativo das execuções está em
`.local/verificacoes/resultado_reexecucao_raw.json`.

A conferência completa da segunda carga também foi aprovada para as quatro
tabelas: as contagens e os resumos de todos os campos coincidiram entre CSV,
manifesto e PostgreSQL. Os checksums do ZIP e dos CSVs foram confirmados.
Ao final da etapa 2, as quatro tabelas Silver estavam vazias. O resultado está em
`.local/verificacoes/resultado_raw.json`.

## Testes automatizados

Os 12 testes passaram, cobrindo preservação dos bytes, rejeição de fonte
inválida, tentativas de download, falha antes da carga, campos com aspas e
quebras de linha, strings vazias, duplicatas, reexecução, rollback após lotes
carregados, cabeçalho incorreto, concorrência e preservação da Silver.

Para executar apenas os testes que não precisam de PostgreSQL:

```powershell
.\.venv311\Scripts\python.exe -m unittest discover -s tests -p test_extracao.py -v
```

Para incluir os testes de carga no PostgreSQL:

```powershell
$env:TESTAR_POSTGRES = '1'
.\.venv311\Scripts\python.exe -m unittest discover -s tests -p test_extracao.py -v
```

Os testes de integração criam um banco com nome `validacao_raw_<id>` no
servidor configurado no `.env`, usam dados fictícios e removem esse banco ao
terminar. Não utilizam as tabelas do banco `transparencia`.

## Versionamento

O ZIP, os CSVs, os manifestos e os relatórios locais ficam fora do Git, assim
como o `.env`. Os arquivos de código e documentação foram revisados e
aprovados para publicação, com commits separados para mapeamento, extração,
verificações e documentação. A transformação posterior está documentada no
[guia da etapa 3](etapa_03_transformacao_silver.md).

## Referências técnicas

- [Psycopg 2 — COPY](https://www.psycopg.org/docs/cursor.html#cursor.copy_expert).
- [Dicionário Raw e Silver](dicionario_de_dados.md).
