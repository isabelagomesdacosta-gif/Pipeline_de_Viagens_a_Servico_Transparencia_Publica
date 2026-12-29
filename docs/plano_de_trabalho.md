# Plano de trabalho e validação

## Organização do desenvolvimento

1. Desenvolver uma etapa por vez, mantendo os arquivos localmente.
2. Executar as verificações correspondentes e registrar os resultados.
3. Revisar os arquivos, o funcionamento e as limitações de cada entrega.
4. Aprovar a etapa antes de publicá-la no GitHub.
5. Criar o repositório após a primeira aprovação e registrar as etapas com
   branches e commits pequenos, integrando por pull request para `main`.

Mantenho o padrão que utilizei no projeto anterior: `feat/NN-descricao` para
branches e `tipo(escopo): descrição` para commits. Exemplos de mensagens:
`feat(banco): cria tabelas raw e silver` e
`docs(raw): documenta carga e verificacao de reexecucao`.

## Etapas e evidências esperadas

| Etapa | Entrega local | Evidência para validação | Branch |
| --- | --- | --- | --- |
| Preparação | Leitura dos requisitos, fontes, plano e proteção de arquivos locais | Documentação revisável e materiais localizados | `feat/00-planejamento` |
| 1 — Banco e estrutura | `config.py`, `banco.py`, `.env.example`, dependências, `0_criar_banco.sql` e dicionário | Oito tabelas; colunas Raw conferidas com os CSVs; PK, FK e oito constraints extras Silver verificadas | `feat/01-banco-estrutura` |
| 2 — Extração e Raw | `1_extrair.py`, download automático, leitura em blocos e carga | Contagens por CSV/tabela, preservação de valores e segunda execução sem duplicação; tratamento de falhas | `feat/02-extracao-raw` |
| 3 — Transformação e Silver | `2_transformar.py`, conversões, deduplicação e colunas calculadas | Tipos, datas, valores, relacionamentos, rejeições e reconciliação com Raw documentados | `feat/03-transformacao-silver` |
| 4 — Gold e análise | `3_analise.ipynb`, SQL de agregações, tabelas, views e gráficos | Pelo menos três perguntas SQL com tabela e gráfico, mais três sobre Gold com gráficos; JOIN e GROUP BY demonstrados | `feat/04-gold-analises` |
| 5 — Revisão da entrega | README completo, instruções e conclusões | Execução em ordem, requisitos conferidos, links e documentação revisados | `feat/05-documentacao-entrega` |

A etapa 1 corresponde à fase 0 do enunciado; a preparação é anterior às fases
de implementação. A preparação e as etapas 1 a 4 foram revisadas e publicadas
nas respectivas branches, com integração por pull request para `main`.
O histórico preserva os commits de cada funcionalidade e as branches.

A etapa 1 também está concluída: o banco `transparencia` e as oito tabelas
foram criados no PostgreSQL principal, com tipos e restrições conferidos,
testes de integridade aprovados e reexecução do SQL verificada.

A etapa 2 foi implementada e executada localmente na branch
`feat/02-extracao-raw`, com download automático e carga dos quatro CSVs.
Duas execuções mantiveram as mesmas contagens e os mesmos resumos de conteúdo.
A etapa está concluída e aprovada para publicação, com commits na branch
`feat/02-extracao-raw` e integração à `main` por pull request.
A etapa 3 foi implementada na branch
`feat/03-transformacao-silver`, com conversões explícitas, colunas calculadas,
deduplicação e registro dos descartes. A regra financeira adotada remove
repetições exatas de todos os campos Raw e quantifica o impacto. O rótulo
original de órgão desconhecido é preservado para manter os fatos relacionados.
As conferências da carga e os 23 testes foram aprovados. A Silver contém
1.841.230 registros, com 38.155 duplicatas exatas retiradas e nenhuma rejeição
adicional nesta fonte. A etapa foi revisada e aprovada para publicação, com
commits na branch `feat/03-transformacao-silver` e integração à `main` por pull
request.

A etapa 4 está implementada e validada em `feat/04-gold-analises`, com quatro
tabelas e quatro views Gold, sete consultas de negócio e sete gráficos no
notebook executado. A construção e a leitura conferem os resultados contra
a Silver, sem multiplicar custos nas junções. As regras de destinos, valores
sigilosos e categorias inválidas estão no
[guia da etapa 4](etapa_04_gold_analises.md). Os oito testes de integração e
a execução do notebook foram aprovados. A etapa foi revisada e aprovada para
publicação, com commits na branch e integração à `main` por pull request.

A etapa 5 está concluída e revisada em `feat/05-documentacao-entrega`.
O README apresenta a execução do início ao fim, técnicas, resultados e
melhorias; o dicionário inclui a Gold, e os guias refletem o estado atual.
A revisão reúne 43 testes aprovados, validação independente da modelagem e
conferências de dados, notebook, dependências e links. O
[guia da etapa 5](etapa_05_revisao_entrega.md) relaciona os requisitos do
enunciado às evidências. A revisão foi validada e aprovada para publicação,
com commits por assunto e integração à `main` por pull request. A submissão
do link no AVA continua pendente.

## Requisitos obrigatórios

- Banco PostgreSQL, permitido pelo enunciado e já utilizado no projeto anterior.
- Quatro tabelas Raw: `raw_viagem`, `raw_pagamento`, `raw_passagem`, `raw_trecho`.
  Todas as colunas devem ser VARCHAR e sem constraints. Reproduzir todas as
  colunas dos CSVs, incluindo as que não serão utilizadas na Silver.
- Quatro tabelas Silver: `silver_viagem`, `silver_pagamento`,
  `silver_passagem`, `silver_trecho`, conforme o dicionário do professor.
- PK em cada Silver e FK das três tabelas filhas para `silver_viagem`.
  A tabela de viagens é a tabela pai; não há FK definida para ela no dicionário.
- Identificadores inteiros automáticos das tabelas filhas adaptados ao
  PostgreSQL, mantendo o comportamento solicitado como AUTO_INCREMENT.
- ZIP de seis meses de 2025 obtido automaticamente do Drive do professor.
- Leitura em blocos; TRUNCATE antes da carga Raw; tratamento com try/except.
- Preservar conteúdo dos campos Raw: sem limpar, preencher, converter datas,
  trocar vírgulas ou remover duplicatas nessa camada.
- Converter valores monetários e datas na Silver, garantindo integridade
  referencial e calculando `valor_total` e `duracao_dias`.
- Gold agregada materializada como tabela e também disponível como VIEW no
  PostgreSQL, usando JOIN e GROUP BY.
- Notebook com SQL, tabelas, gráficos legíveis e conclusões sustentadas nos dados.
- Credenciais em `.env`, fora do Git; README com problema, tecnologias,
  execução, melhorias e conclusões; branches e commits por funcionalidade.

### Oito constraints extras da Silver

| Tabela | Restrição 1 | Restrição 2 |
| --- | --- | --- |
| `silver_viagem` | NOT NULL em `nome_orgao_superior` | CHECK `valor_diarias >= 0` |
| `silver_pagamento` | CHECK `valor >= 0` | NOT NULL em `tipo_pagamento` |
| `silver_passagem` | CHECK `valor_passagem >= 0` | CHECK `taxa_servico >= 0` |
| `silver_trecho` | CHECK `numero_diarias >= 0` | UNIQUE `(id_viagem, sequencia_trecho)` |

Essas restrições devem estar declaradas dentro dos CREATE TABLE, além das
chaves e das restrições obrigatórias de identificação e relacionamento.

## Perguntas de negócio

O roteiro de Gold pede três perguntas iniciais e mais três sobre agregações.
Como a lista geral contém sete perguntas, respondi a todas elas e
documentei a origem de cada resultado no notebook.

| Pergunta | Caminho de análise implementado |
| --- | --- |
| Quais os cinco órgãos com maior custo total? | Agregação das viagens por órgão superior |
| Quais os três destinos com maior custo médio por viagem? | Gold de destinos com viagens distintas e regra explícita para viagens com vários destinos |
| Qual a viagem de maior duração e seu custo total? | Duração e custo calculados na Silver; apresentar empates quando houver |
| Qual tipo de pagamento tem maior valor médio? | Média dos pagamentos por tipo |
| Qual o meio de transporte mais usado nos trechos? | Gold com contagem de trechos por meio de transporte |
| Qual UF de destino aparece em mais trechos? | Gold com contagem de trechos por UF |
| Qual órgão pagou mais no total? | Gold com soma dos pagamentos por órgão pagador |

O notebook organiza o bloco A com órgãos superiores, maior duração e média
por tipo de pagamento sobre a Silver. O bloco B contém destinos, transporte,
UF e órgão pagador sobre a Gold. As sete perguntas são numeradas conforme
essa ordem de leitura no notebook. A modelagem das tabelas e views está no
[guia da etapa 4](etapa_04_gold_analises.md).

## Decisões implementadas

- Usar o ZIP do professor para a execução, conforme o requisito específico,
  registrando a origem Portal da Transparência descrita no enunciado.
- Manter os arquivos numerados na raiz e a documentação em `docs/`, preservando
  a sequência de execução pedida e o escopo de Python, PostgreSQL e notebook.
- Calcular a duração como dias decorridos entre as datas, com zero no mesmo
  dia, e subtrair devoluções da soma de diárias, passagens e outros gastos.
- Definir o tratamento de nulos, duplicatas, valores inválidos e referências
  ausentes após diagnóstico; não excluir dados silenciosamente.
- Evitar multiplicação de custos ao juntar viagens, pagamentos e trechos.
  Pré-agregar no grão adequado e reconciliar totais antes de interpretar gráficos.
- Distinguir órgão superior de órgão pagador e média por pagamento de média
  por viagem. Não somar valores de viagens e pagamentos como se fossem custos
  independentes.
- Preservar o ZIP original para rastreabilidade mesmo quando as tabelas Raw
  forem recarregadas por TRUNCATE.

## Entrega acadêmica

O prazo indicado no enunciado é **25/01/2027 às 22h**. Devo enviar o link do
repositório no AVA; a última atualização no GitHub será considerada como data
de entrega. Após a submissão, vou aguardar a nota antes de alterar o projeto.
