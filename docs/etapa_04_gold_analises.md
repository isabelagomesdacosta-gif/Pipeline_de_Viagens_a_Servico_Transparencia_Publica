# Etapa 4 — Gold e perguntas de negócio

Implementei a Gold e o notebook `3_analise.ipynb` na branch
`feat/04-gold-analises`. A etapa foi revisada e aprovada para publicação,
com commits por funcionalidade e integração à `main` por pull request.
O notebook contém as sete perguntas do enunciado, cada uma com SQL, tabela,
gráfico e interpretação.

## Organização dos arquivos

| Arquivo | Responsabilidade |
| --- | --- |
| `sql/3_criar_gold.sql` | Quatro views com JOIN e GROUP BY e quatro tabelas comuns com os mesmos resultados |
| `gold.py` | Atualização transacional, reconciliação e manifesto de execução |
| `analises.py` | Sete consultas SQL, coleta consistente e conclusões calculadas |
| `graficos.py` | Sete gráficos Matplotlib, com títulos, unidades e legendas |
| `3_analise.ipynb` | Construção Gold e apresentação executada das análises |
| `scripts/criar_gold.py` | Atualização da Gold sem executar o notebook |
| `scripts/executar_analise.py` | Execução completa do notebook e exportação HTML local |
| `tests/test_gold.py` | Integração em banco temporário separado do banco principal |
| `docs/graficos/` | Figuras PNG que também estão incorporadas ao notebook |

## Modelagem e regras de cálculo

Cada tabela possui uma view correspondente com prefixo `vw_`.
Por exemplo, `gold_orgaos_viagens` e `vw_gold_orgaos_viagens` apresentam as
mesmas colunas. As tabelas guardam uma fotografia da execução; as views
consultam a Silver atual. Não são materialized views do PostgreSQL.

| Agregação | Granularidade | Medidas principais |
| --- | --- | --- |
| `gold_orgaos_viagens` | Código e nome do órgão superior | Viagens, viagens com custo, custo líquido total/médio, duração média; contagens e valores dos filhos; viagens sem trecho |
| `gold_destinos_viagens` | Cidade e UF de destino | Viagens distintas associadas, viagens com custo, soma e média do custo completo dessas viagens |
| `gold_trechos_destino` | UF de destino e meio de transporte | Quantidade de trechos e viagens distintas dentro do grupo |
| `gold_pagamentos` | Órgão pagador e tipo de pagamento | Quantidade de pagamentos, pagamentos com valor, viagens distintas dentro do grupo, soma e média dos pagamentos |

Os grupos de órgão e pagador também possuem `orgao_identificado`. Os rótulos
originais `Sem informação`, `Sigiloso` e `Inválido` continuam preservados na
Silver e nos totais Gold; eles não são apresentados como órgãos reais nos
rankings nominais. `Sigiloso` pode reunir registros de vários pagadores e
não permite identificar qual órgão está por trás dos pagamentos.

### Evitar multiplicação dos valores

Uma viagem pode ter vários pagamentos, passagens e trechos. Juntar diretamente
as três relações produziria combinações entre as linhas filhas e repetiria o
custo da viagem. Em `gold_orgaos_viagens`, primeiro agrupo cada tabela filha
por `id_viagem`; depois faço LEFT JOIN com a viagem e agrupo por órgão.
Viagens sem filhos continuam na contagem e no custo do órgão.

As outras Gold usam uma única relação filha com a chave primária da viagem,
sem formar produtos entre tabelas filhas. As contagens distintas de viagens
em grupos de trechos ou pagamentos podem se sobrepor; não devem ser somadas
para obter o total global de viagens.

### Destinos e denominadores

Defino destino como o par `destino_cidade` + `destino_uf` de `silver_trecho`.
Antes da junção, seleciono os pares distintos viagem/cidade/UF. Uma viagem
que passa duas vezes por uma cidade entra uma vez na média daquela cidade.

A média usa o **custo completo das viagens associadas**, não uma despesa
exclusiva na cidade. Não há rateio inventado. A mesma viagem pode estar em
várias cidades, portanto `soma_custo_viagens_associadas` não é aditiva entre
destinos e não reconcilia com o custo global das viagens. A conferência usa
os mesmos pares distintos na Silver.

O ranking mostra as três maiores médias e a quantidade de viagens com custo,
sem impor um tamanho mínimo de amostra que alteraria a pergunta solicitada.
Médias com poucas observações exigem cautela. O dicionário Silver de trechos
não inclui país; cidades homônimas sem UF podem estar combinadas. Nulo em UF
é apresentado como `UF não informada`, sem inferir destino internacional.

O ranking de UFs compara os nomes da fonte com a lista das 27 unidades
federativas. O rótulo `Inválido` permanece na Gold e no quadro de cobertura,
mas não entra como UF reconhecida. No transporte, `Inválido` aparece como
uma categoria explícita da fonte; não é apresentado como modal identificado.

AVG ignora valores nulos. As contagens `viagens_com_custo` e
`pagamentos_com_valor` registram o denominador observado. Para conferir a
média global por tipo de pagamento a partir da Gold, uso
`SUM(valor_total) / SUM(pagamentos_com_valor)`; não faço a média simples das
médias dos órgãos.

### Recorte e interpretação

Analiso todo o arquivo do professor, sem excluir situações de viagem ou
datas de término em 2026. Os resultados descrevem essa fonte, que não deve
ser apresentada como todo o gasto federal anual. Preservo as três viagens
com saldo líquido negativo já identificadas na Silver.

`valor_total = valor_diarias + valor_passagens + valor_outros_gastos
− valor_devolucao`. `duracao_dias = data_fim − data_inicio`, sem somar um dia.
Pagamentos detalhados e passagens detalhadas são medidas separadas e não são
somados novamente ao custo das viagens. A deduplicação da etapa 3 afeta as
análises dessas medidas; o impacto não comprova erro da fonte nem economia.

Os rankings limitados desempatam por nome/código para manter a ordem
reprodutível. Na maior duração, apresento todos os empates encontrados.

## Atualização e consistência

`construir_gold()` usa o mesmo bloqueio consultivo transacional das etapas
anteriores e bloqueia alterações nas quatro tabelas Silver durante a carga.
Criação de views, criação das tabelas se necessário, TRUNCATE apenas das
Gold, inserção e reconciliação fazem parte de uma única transação. Uma falha
reverte a atualização; Raw e Silver não recebem INSERT, UPDATE ou TRUNCATE.

O manifesto em `data/gold/<execucao>/manifesto.json` registra início, fim,
contagens, totais da Silver, status e confirmação do commit. Os manifestos
ficam locais, conforme o `.gitignore`.

A reconciliação compara cada tabela com sua view usando EXCEPT ALL nos dois
sentidos, além de conferir medidas contra consultas independentes na Silver.
A coleta do notebook usa uma única transação READ ONLY com isolamento
REPEATABLE READ. Ela recusa uma Gold desatualizada em relação às views.
Se a Silver for recarregada, é necessário reconstruir a Gold; executar o
notebook completo já faz essa atualização antes das consultas.

## Execução local

No PowerShell, na raiz do projeto, com a Silver carregada e o `.env`
configurado:

```powershell
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
.\.venv311\Scripts\python.exe scripts/executar_analise.py
```

O script registra o kernel dentro do ambiente Python utilizado, executa
todas as células, verifica a existência de sete imagens incorporadas e
salva `3_analise.ipynb`. A prévia para leitura no navegador fica em
`output/3_analise.html`, com tabelas e gráficos incorporados. Essa pasta é
local e ignorada pelo Git. O notebook executado pode ser lido sem conexão
ao PostgreSQL; uma nova execução precisa do banco e das dependências.

Para atualizar somente a Gold:

```powershell
.\.venv311\Scripts\python.exe scripts/criar_gold.py
```

O SQL deve ser executado pelo controlador Python, que administra a transação
e as conferências; executar seus comandos isoladamente não oferece as mesmas
garantias. As credenciais são lidas pelo módulo `config.py` e não aparecem
nas células ou nas saídas.

## Testes

```powershell
$env:TESTAR_POSTGRES = '1'
.\.venv311\Scripts\python.exe -m unittest discover -s tests -p test_gold.py -v
```

Os oito testes usam um banco `validacao_gold_<identificador>` criado e
removido pelo próprio conjunto de testes. O banco `transparencia` não é
substituído por fixtures. Foram conferidos:

- Totais com vários pagamentos, passagens e trechos na mesma viagem,
  além da preservação integral dos registros Raw/Silver do banco de teste.
- Destinos distintos, cobertura de viagens sem trecho e custos não aditivos.
- Média por pagamento com Decimal e denominadores diferentes entre órgãos.
- Empates da maior duração e categorias sem órgão ou UF.
- Separação de `Sigiloso` no ranking de órgãos e de rótulos não reconhecidos
  no ranking de UFs, mantendo os valores e as contagens na cobertura.
- View refletindo uma mudança na Silver, tabela exigindo atualização e
  reexecução mantendo o mesmo conteúdo.
- Rollback completo da Gold após uma falha simulada na validação.
- Recusa de construir uma Gold vazia quando a Silver de viagens está vazia.

## Resultados do arquivo analisado

A Silver contém 341.860 viagens, todas com custo calculado, e 763.349 trechos.
O custo líquido global é **R$ 1.188.144.731,13**. Foram mantidos 14.768
registros com órgão superior desconhecido, no valor de R$ 21.900.462,73.
Há 51.601 viagens sem trecho e três saldos líquidos negativos.

| Pergunta, na ordem do notebook | Resultado |
| --- | --- |
| Cinco órgãos superiores com maior custo | Justiça e Segurança Pública: R$ 486.933.121,65; Defesa: R$ 156.070.304,49; Educação: R$ 111.291.349,34; Meio Ambiente e Mudança do Clima: R$ 49.697.710,16; Previdência Social: R$ 40.417.309,06 |
| Viagem de maior duração e custo | ID `0000000000020699856`: 383 dias, de 13/01/2025 a 31/01/2026, saldo líquido registrado de R$ 0,00 |
| Tipo de pagamento com maior média | PASSAGEM: R$ 1.856,78 por pagamento, com 186.008 valores observados |
| Três destinos com maior média | Tejupá/SP: R$ 115.175,00; Chavantes/SP: R$ 114.557,01; Teolândia/BA: R$ 109.322,50; uma viagem com custo em cada destino |
| Meio de transporte mais usado | Veículo Oficial: 386.424 trechos, 50,62% do total |
| UF com mais trechos | São Paulo: 82.722 trechos, 10,84% do total incluindo os sem UF ou com rótulo inválido |
| Órgão pagador identificado com maior total | Fundo Nacional de Segurança Pública: R$ 141.911.719,64 |

As três maiores médias por destino têm amostra de uma viagem. Elas não
representam um padrão recorrente de gasto na cidade. O saldo zero da viagem
mais longa descreve o registro disponível e não comprova ausência de custos
fora deste arquivo.

Os 568.811 pagamentos somam **R$ 1.008.939.360,78**, medida separada do custo
das viagens. O rótulo `Sigiloso` reúne 86.878 pagamentos e R$ 170.659.883,35;
outros 20 pagamentos, no valor de R$ 53.419,38, têm nome do pagador nulo.
Esses registros continuam na Gold e na reconciliação global. O maior órgão
**identificado** é apresentado separadamente da categoria sigilosa.

Há 14.742 trechos sem UF e 29 sob o rótulo `Inválido`. No meio de transporte,
26.659 trechos têm o rótulo `Inválido`, preservado no gráfico como categoria
da fonte. Esses limites aparecem no quadro de cobertura do notebook.

| Tabela Gold | Linhas agregadas |
| --- | ---: |
| `gold_orgaos_viagens` | 35 |
| `gold_destinos_viagens` | 5.920 |
| `gold_trechos_destino` | 201 |
| `gold_pagamentos` | 655 |

As quatro views possuem os mesmos resultados das tabelas na execução
validada. O notebook concluiu sem erros de célula e com sete gráficos
incorporados. Os oito testes de integração foram aprovados; as dependências
passaram pela verificação `pip check`.

## Referências técnicas

- [PostgreSQL: CREATE TABLE AS](https://www.postgresql.org/docs/18/sql-createtableas.html),
  para a fotografia da consulta em tabela comum.
- [NBClient: execução de notebooks](https://nbclient.readthedocs.io/en/latest/client.html),
  para execução e persistência das saídas.
- [Matplotlib: barras horizontais](https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.barh.html),
  para comparações com nomes longos e unidades explícitas.
