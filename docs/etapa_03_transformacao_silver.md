# Etapa 3 — Transformação Raw → Silver

Implementei a limpeza, a conversão de tipos e a publicação das quatro tabelas
Silver do banco `transparencia`. A etapa está concluída e aprovada, com
versionamento na branch `feat/03-transformacao-silver` e integração à `main`
por pull request.

## Arquivos da etapa

| Arquivo | Função |
| --- | --- |
| `2_transformar.py` | Entrada da transformação e tratamento de falhas |
| `conversoes.py` | Conversão de textos, datas, decimais e inteiros |
| `esquema_silver.py` | Tipos, limites e campos definidos no enunciado |
| `transformacao.py` | Preparação, deduplicação, descartes e publicação |
| `scripts/verificar_silver.py` | Conferência da estrutura e dos resultados |
| `tests/test_transformacao.py` | Testes das conversões e da carga Silver |

## Diagnóstico da Raw

Antes da transformação, conferi os 1.879.385 registros da Raw. As viagens
possuem identificadores únicos, e não há referências ausentes nas três
tabelas filhas ou repetições da chave `(id_viagem, sequencia_trecho)`.
As datas e os valores preenchidos seguem os formatos esperados.

O diagnóstico encontrou **38.105 repetições exatas excedentes em pagamentos**
e **50 em passagens**. O critério adotado foi remover essas repetições e
registrar o impacto financeiro. A Raw e os arquivos originais permanecem
completos para permitir a revisão dessa decisão.

As repetições financeiras não são classificadas como erros comprovados de
transação: a fonte não fornece um identificador único de pagamento ou passagem.
A deduplicação é um critério de tratamento desta análise, aplicado a todos os
campos originais do respectivo CSV.

Também há lacunas em campos opcionais, como cargo, data de emissão e UF de
destino. Esses valores não são preenchidos por inferência; ausência de UF não
determina que o deslocamento seja internacional.
Os diagnósticos agregados estão em `.local/verificacoes/`, fora do Git.

O campo obrigatório de órgão superior traz o rótulo original **`Sem informação`**
em **14.768 viagens**. Preservo esse rótulo como uma categoria desconhecida,
sem inventar um órgão e sem converter esses casos para NULL. Assim, mantenho
essas viagens e seus registros relacionados. O custo líquido desses registros
na fonte é de **R$ 21.900.462,73**.

A quantidade de órgãos desconhecidos é sinalizada no manifesto e na
conferência. Essa regra de tratamento foi revisada e aprovada. Um órgão
fisicamente vazio ou NULL continua sujeito à rejeição.

## Conversão e limpeza

| Campo ou situação | Tratamento |
| --- | --- |
| Textos | Remoção de espaços externos, mantendo o conteúdo interno |
| Vazio e marcadores de ausência | Conversão para NULL, com a exceção de órgão descrita acima |
| Identificadores e propostas | Mantidos como texto, preservando zeros à esquerda |
| Datas | Conversão estrita de DD/MM/AAAA para DATE, com calendário validado |
| Valores e diárias | Conversão com `Decimal`, sem uso de `float` |
| Sequência do trecho | Conversão estrita para INTEGER |
| Texto acima do limite | Rejeição, sem truncamento |
| Valor fora da precisão ou escala | Rejeição, sem arredondamento silencioso |
| Negativo proibido por CHECK | Rejeição do registro |
| Campo obrigatório ausente | Rejeição do registro |

Os marcadores de ausência incluem vazio, `Sem informação`, `Não informado`,
`N/A` e `NULL`, com variantes de maiúsculas e acentuação previstas no código.
Campos opcionais continuam nulos. Não substituo um valor desconhecido por zero.
No órgão superior, os rótulos descritivos de desconhecimento são preservados
como vieram da fonte, conforme a regra específica desta coluna obrigatória.

A conversão decimal aceita `1272,97` e `1.272,97`. Zeros adicionais depois da
segunda casa decimal são aceitos quando não mudam o valor, como `1272,9700`.
Uma terceira casa significativa, como `1,234`, é rejeitada. O tipo e os limites
de cada coluna seguem o dicionário do enunciado.

Os cinco campos protegidos por CHECK não aceitam negativos. Os demais campos
monetários seguem as restrições de seus tipos; não aplico valor absoluto nem
inverto sinais de devoluções ou ajustes.

## Colunas calculadas

```text
valor_total = valor_diarias + valor_passagens + valor_outros_gastos
              - valor_devolucao

duracao_dias = data_fim - data_inicio
```

A duração representa dias decorridos: uma viagem de 01/01 a 03/01 tem duração
de dois dias; uma viagem iniciada e encerrada na mesma data tem duração zero.
Essa medida é diferente do número de diárias pagas. Datas finais anteriores
às iniciais são rejeitadas.

Se faltar qualquer componente monetário, `valor_total` fica NULL. Se faltar
uma das datas, `duracao_dias` fica NULL. As fórmulas não pressupõem que um
campo ausente tenha valor zero.

O diagnóstico independente da Raw encontrou datas de início a partir de
01/01/2025 e datas finais até 05/04/2026, com duração máxima de 383 dias.
O recorte do ZIP não exige que toda viagem termine em 2025; não aplico um
filtro de ano que alteraria a amostra fornecida.

Há três viagens com saldo líquido negativo pela fórmula definida: suas
devoluções superam a soma de diárias, passagens e outros gastos. Esses valores
são preservados e sinalizados na conferência, respeitando as restrições do
enunciado, que não estabelece CHECK de não negatividade em `valor_total`.

## Duplicatas, chaves e referências

Para identificar cópias exatas, comparo todos os campos originais da Raw,
antes da limpeza e da projeção para a Silver. Retenho uma ocorrência por
conjunto idêntico. Não deduplico pagamentos ou passagens apenas pelos campos
da Silver: duas linhas que diferem em um campo Raw continuam distintas,
mesmo que esse campo não faça parte da Silver.

Para viagens e trechos com a mesma chave natural:

- Se os valores tipados forem iguais, mantenho uma ocorrência e registro
  `duplicata_projecao`.
- Se houver valores conflitantes, rejeito todas as ocorrências dessa chave;
  não escolho um custo, destino ou data arbitrariamente.

Pagamentos, passagens e trechos que apontem para uma viagem ausente ou
rejeitada também são rejeitados. Não crio viagens fictícias para satisfazer FK.
A chave composta do trecho é conferida quando a sequência está preenchida,
respeitando a possibilidade de NULL definida no dicionário.

## Publicação transacional

```mermaid
flowchart TD
    R[Raw preservada e bloqueada contra alterações] --> P[Conversão em blocos]
    P --> T[Tabelas temporárias tipadas]
    T --> Q[Classificação de duplicatas, conflitos e referências]
    Q --> D[Registro dos descartes e reconciliação]
    D --> S[TRUNCATE Silver com RESTART IDENTITY]
    S --> I[Inserção de viagens e depois das três tabelas filhas]
    I --> V[Comparação integral de conteúdo e contagens]
    V --> C[COMMIT]
```

Leio a Raw em blocos de 50.000 registros e preparo os candidatos em tabelas
temporárias. Esta etapa utiliza as oito tabelas permanentes Raw/Silver,
sem criar outras tabelas permanentes; as tabelas de preparação são removidas
automaticamente ao final da transação. As tabelas Gold são da etapa 4.

A publicação da Silver só começa depois da classificação e do registro dos
descartes. O `TRUNCATE` inclui as quatro tabelas, com `RESTART IDENTITY`, sem
`CASCADE`. Os IDs de pagamento, passagem e trecho são gerados pelo PostgreSQL.
Uma mesma Raw produz novamente o mesmo conteúdo e os mesmos IDs nos testes.

Confiro todas as colunas de carga com `EXCEPT ALL`, que também considera a
multiplicidade dos registros. A contagem inserida deve coincidir com a
quantidade aprovada. As PK, FK e constraints do banco permanecem ativas.

Uma falha de leitura, preparação ou publicação desfaz a transação inteira,
preservando a Silver anterior. Se houver dados na Raw, mas nenhuma viagem
válida, interrompo a execução antes de apagar a Silver existente.

Utilizo a mesma trava transacional da carga Raw para impedir que a extração
altere a fonte durante a transformação. A Raw recebe somente leitura nesta
etapa. Os descartes são gravados e sincronizados em disco antes da publicação.

## Auditoria e impacto financeiro

Cada execução fica em `data/silver/<id>/`, com:

- `manifesto.json`: regras, horários, contagens, motivos, assinaturas da Raw
  e somas financeiras antes e depois dos descartes.
- `descartes.jsonl`: uma linha por registro retirado, com motivo, origem,
  identificador técnico e conteúdo original da Raw.

Os descartes incluem duplicatas e rejeições por qualidade. Para cada tabela:

```text
registros Raw = registros Silver + duplicatas retiradas + rejeitados
```

As somas dos registros tipados também são separadas entre aceitos, duplicatas
e outros descartes. Registros cuja conversão falhou são identificados à parte;
valores que não puderam ser convertidos não são inventados para compor totais.

O manifesto distingue falha de processamento de carga já confirmada pelo campo
`dados_confirmados`. Uma falha de gravação do manifesto depois do commit não
desfaz uma transação já confirmada no banco.

Esses arquivos ficam fora do Git. Os registros retirados também continuam
disponíveis na Raw e nos CSVs preservados.

## Executar e conferir

Com as etapas 1 e 2 executadas e o `.env` configurado:

```powershell
.\.venv311\Scripts\python.exe 2_transformar.py
```

O tamanho do bloco pode ser alterado com `--tamanho-bloco 10000`.
Para conferir a carga, informe o manifesto produzido:

```powershell
.\.venv311\Scripts\python.exe scripts/verificar_silver.py "data\silver\<id>\manifesto.json"
```

O parâmetro opcional `--manifesto-raw` recebe o manifesto da etapa 2 e permite
conferir que as assinaturas da Raw consumida correspondem à extração original.
O relatório padrão fica em `.local/verificacoes/resultado_silver.json`.

## Testes automatizados

Os 23 testes passaram, incluindo datas impossíveis, ano bissexto, precisão
decimal, limites, campos opcionais, fórmulas, deduplicação, referências,
conflitos, reexecução, preservação da categoria de órgão desconhecido e
restauração da Silver após falha na publicação.

```powershell
$env:TESTAR_POSTGRES = '1'
.\.venv311\Scripts\python.exe -m unittest discover -s tests -p test_transformacao.py -v
```

Os testes de integração utilizam um banco `validacao_silver_<id>`, com dados
fictícios, que é removido ao final. As tabelas do banco `transparencia` não
são usadas pelos testes automatizados.

## Resultado da execução local

Executei a transformação no PostgreSQL local e conferi a carga final com o
manifesto da etapa 2. A Raw consumida corresponde integralmente à extração
original, pelas contagens e pelas assinaturas de conteúdo.

| Tabela | Raw | Silver | Duplicatas retiradas | Outros rejeitados |
| --- | ---: | ---: | ---: | ---: |
| Viagem | 341.860 | 341.860 | 0 | 0 |
| Pagamento | 606.916 | 568.811 | 38.105 | 0 |
| Passagem | 167.260 | 167.210 | 50 | 0 |
| Trecho | 763.349 | 763.349 | 0 | 0 |
| **Total** | **1.879.385** | **1.841.230** | **38.155** | **0** |

As 14.768 viagens com órgão superior desconhecido foram preservadas com o
rótulo original. Nenhuma referência ficou órfã, e os descartes se limitaram
às repetições exatas adotadas como critério desta revisão.

### Impacto financeiro da deduplicação

| Campo | Antes do tratamento | Retirado como repetição | Silver |
| --- | ---: | ---: | ---: |
| Pagamento — valor | R$ 1.194.365.457,37 | R$ 185.426.096,59 | R$ 1.008.939.360,78 |
| Passagem — valor | R$ 317.738.026,44 | R$ 82.793,00 | R$ 317.655.233,44 |
| Passagem — taxa de serviço | R$ 1.541.726,68 | R$ 3.126,42 | R$ 1.538.600,26 |

Os valores medem o efeito do critério de deduplicação sobre o conjunto de
análise. Os mesmos 50 registros de passagem explicam a redução do valor e
da taxa de serviço; não são dois grupos adicionais de linhas retiradas.

O custo líquido calculado das viagens permaneceu em **R$ 1.188.144.731,13**,
igual ao cálculo independente realizado diretamente sobre a Raw. Esse total
usa os componentes de custo de `viagem`, enquanto as somas de pagamento e
passagem representam os conceitos de seus respectivos arquivos. Não somo
essas medidas entre si para compor um novo custo.

### Conferências aprovadas

- Tipos e limites do dicionário e contagens de todas as tabelas.
- Comparação integral das colunas de carga entre candidatos e Silver.
- Reconciliação dos descartes e das somas financeiras.
- Fórmulas de `valor_total` e `duracao_dias` em todas as viagens.
- Ausência de referências órfãs e de chaves de trecho repetidas.
- Preservação da Raw, dos rótulos de órgão desconhecido e dos três saldos
  líquidos negativos sinalizados.
- Totais e durações preenchidos em todas as viagens desta fonte.

O resultado final está em `.local/verificacoes/resultado_silver.json`.
O manifesto da carga está em
`data/silver/20261228T142959Z_08f9dbe6/manifesto.json`, acompanhado do arquivo
de descartes. Todos esses artefatos ficam fora do Git.

## Conclusão e versionamento

A etapa 3 está concluída, validada e aprovada, com 23 testes aprovados.
Os commits separam conversões e especificação, transformação, verificações
e documentação. A integração à `main` segue o fluxo de pull request.
A Gold e o notebook de análise estão documentados no
[guia da etapa 4](etapa_04_gold_analises.md).

## Referências técnicas

- [Dicionário de dados Raw e Silver](dicionario_de_dados.md).
- [Python 3.11 — Decimal](https://docs.python.org/3.11/library/decimal.html).
- [PostgreSQL 18 — TRUNCATE](https://www.postgresql.org/docs/18/sql-truncate.html).
