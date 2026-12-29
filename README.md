# Pipeline de Viagens a Serviço — Transparência Pública

**Isabela Gomes da Costa · Análise de Dados com Python [T7]**

Desenvolvi um pipeline de dados para transformar os arquivos de viagens a
serviço fornecidos pelo professor em informações que permitam analisar
custos, pagamentos e deslocamentos. A solução segue a arquitetura Medallion:
preserva a fonte na Raw, aplica tipos e regras na Silver e produz agregações
e gráficos na Gold.

Este é o projeto avaliativo do Módulo 1, semana 13. A implementação e a revisão
final da documentação estão concluídas e aprovadas, com commits por etapa e
integração por pull request para `main`. A revisão final está registrada na
branch `feat/05-documentacao-entrega`. O envio do link no Ambiente Virtual de
Aprendizagem (AVA) continua pendente e é separado da publicação no GitHub.

Para consultar os resultados sem executar código, abra o
[notebook executado](3_analise.ipynb). Ele contém as sete perguntas de negócio,
as consultas SQL, as tabelas, os gráficos e as interpretações.

## Problema e fonte dos dados

Os dados de viagens são distribuídos em quatro CSVs relacionados. Antes da
análise, é necessário preservar os valores originais, converter datas e
valores monetários, conferir referências e tratar duplicatas de forma
rastreável. Junções entre viagens e várias tabelas filhas também podem
multiplicar os custos se a granularidade não for respeitada.

Utilizo `viagens_2025_6meses.zip`, disponibilizado pelo professor no
[Google Drive](https://drive.google.com/file/d/1R6re1574aCeqNfwJXQ_T7BwHCEsPfgvc/view),
conforme o requisito específico da atividade. O enunciado identifica o Portal
da Transparência como origem dos dados; o pipeline baixa o ZIP do professor,
sem buscar outro recorte no portal.

O arquivo é apresentado como seis meses de 2025 e contém `2025_Viagem.csv`,
`2025_Pagamento.csv`, `2025_Passagem.csv` e `2025_Trecho.csv`, com separador `;`
e encoding `latin-1`. Há viagens com término em 2026. Analiso todo o arquivo,
sem filtrar situação ou data final; os resultados não representam o gasto
federal anual completo. As referências estão no
[inventário de fontes e ambiente](docs/fontes_e_ambiente.md).

## Arquitetura e tecnologias

```mermaid
flowchart LR
    D[ZIP do professor no Drive] --> E[Download e preservação dos CSVs]
    E --> R[Raw: cópia fiel em quatro tabelas de texto]
    R --> S[Silver: quatro tabelas tipadas e relacionadas]
    S --> G[Gold: quatro tabelas e quatro views agregadas]
    G --> N[Notebook: SQL, tabelas, gráficos e conclusões]
```

| Tecnologia ou técnica | Aplicação |
| --- | --- |
| Python 3.11, `requests` e `csv` | Extração, transformação e carga (ETL), download e leitura em blocos |
| PostgreSQL 18 e `psycopg2` | COPY, transações e modelagem com chave primária (PK), chave estrangeira (FK) e restrições |
| `Decimal`, DATE e SQL | Valores exatos, datas, deduplicação, fórmulas e agregações |
| pandas e Matplotlib | Tabelas de resultados e sete gráficos com títulos, eixos e legendas |
| Jupyter, NBClient e NBConvert | Notebook executado e exportação de uma prévia HTML local |
| Git e GitHub | Branches por etapa, commits por funcionalidade e integração por pull request (PR) |

O ambiente validado utiliza Windows, PowerShell, Python 3.11.9 e PostgreSQL
18.7. As dependências diretas estão fixadas em `requirements.txt`. Os módulos
`config.py` e `banco.py` partiram dos arquivos de apoio da disciplina, com as
adaptações descritas no [guia da etapa 1](docs/etapa_01_banco_estrutura.md).

## Como executar do início

Instale Python 3.11, Git e PostgreSQL 18, com o servidor iniciado. O cliente
`psql` deve estar no PATH ou na pasta padrão do PostgreSQL 18 no Windows.
A conta do banco precisa criar o database quando ele não existir e administrar
as tabelas do projeto. Internet é necessária para o download padrão do ZIP.

Para obter uma nova cópia do projeto:

```powershell
git clone https://github.com/isabelagomesdacosta-gif/Pipeline_de_Viagens_a_Servico_Transparencia_Publica.git
cd Pipeline_de_Viagens_a_Servico_Transparencia_Publica
```

Se já houver uma cópia local, abra o PowerShell na raiz dessa pasta. Prepare
um ambiente virtual e copie o modelo de configuração apenas se necessário:

```powershell
py -3.11 -m venv .venv311
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Preencha `POSTGRES_PASSWORD` somente no `.env`. Confira `POSTGRES_HOST`,
`POSTGRES_PORT`, `POSTGRES_USER` e `POSTGRES_DATABASE` — o padrão é
`transparencia`. `DRIVE_FILE_ID` já aponta para o ZIP solicitado. Variáveis
definidas na sessão têm prioridade sobre o `.env`.

Execute na ordem, sempre na raiz do projeto:

```powershell
# 0 — Executa 0_criar_banco.sql pelo cliente psql.
.\.venv311\Scripts\python.exe scripts/criar_banco.py

# 1 — Baixa o ZIP e carrega os quatro CSVs na Raw.
.\.venv311\Scripts\python.exe 1_extrair.py

# 2 — Converte, confere e publica as quatro tabelas Silver.
.\.venv311\Scripts\python.exe 2_transformar.py

# 3 — Executa 3_analise.ipynb, atualiza a Gold e salva as análises.
.\.venv311\Scripts\python.exe scripts/executar_analise.py
```

O SQL inicial contém comandos do `psql`; utilize o executor acima em vez de
colar o arquivo inteiro no Query Tool do pgAdmin. A criação preserva tabelas
existentes. A extração recarrega apenas a Raw; a transformação recarrega a
Silver; o notebook atualiza a Gold. Após trocar a fonte, execute também as
camadas posteriores para manter os resultados consistentes.

Para reutilizar um ZIP local, a extração aceita
`--zip-local "caminho\fonte.zip"`. O comando padrão faz o download automático.
Apenas para reconstruir a Gold, com a Silver já carregada, utilize
`scripts/criar_gold.py`. As conferências detalhadas dos manifestos estão nos
[guias das etapas](docs/plano_de_trabalho.md).

Ao final, o notebook contém os resultados incorporados, as figuras ficam em
`docs/graficos/` e a prévia para leitura no navegador fica em
`output/3_analise.html`. A prévia HTML é gerada localmente e fica fora do Git.
O notebook publicado pode ser lido sem conectar ao PostgreSQL; uma nova
execução depende do banco, do `.env` e das bibliotecas instaladas.

## Resultados e conclusões

| Tabela | Raw | Silver |
| --- | ---: | ---: |
| Viagem | 341.860 | 341.860 |
| Pagamento | 606.916 | 568.811 |
| Passagem | 167.260 | 167.210 |
| Trecho | 763.349 | 763.349 |
| **Total** | **1.879.385** | **1.841.230** |

O custo líquido das viagens é **R$ 1.188.144.731,13**. Os pagamentos detalhados
somam **R$ 1.008.939.360,78**, como medida separada. Não somo esses valores para
formar um novo custo.

| Pergunta | Resposta no arquivo analisado |
| --- | --- |
| Cinco órgãos superiores com maior custo | Justiça e Segurança Pública: R$ 486.933.121,65; Defesa: R$ 156.070.304,49; Educação: R$ 111.291.349,34; Meio Ambiente e Mudança do Clima: R$ 49.697.710,16; Previdência Social: R$ 40.417.309,06 |
| Três destinos com maior custo médio por viagem | Tejupá/SP: R$ 115.175,00; Chavantes/SP: R$ 114.557,01; Teolândia/BA: R$ 109.322,50; uma viagem em cada destino |
| Maior duração e respectivo custo | Viagem `0000000000020699856`: 383 dias, de 13/01/2025 a 31/01/2026; saldo líquido registrado de R$ 0,00 |
| Tipo de pagamento com maior média | PASSAGEM: R$ 1.856,78 por pagamento, com 186.008 valores observados |
| Transporte mais usado nos trechos | Veículo Oficial: 386.424 trechos, 50,62% do total |
| UF com mais trechos de destino | São Paulo: 82.722 trechos, 10,84% do total |
| Órgão pagador identificado com maior total | Fundo Nacional de Segurança Pública: R$ 141.911.719,64 |

![Cinco órgãos superiores com maior custo líquido](docs/graficos/01_orgaos_custo.png)

O Ministério da Justiça e Segurança Pública concentra 40,98% do custo líquido
do arquivo. Esse valor ajuda a priorizar uma análise, mas também depende do
volume de viagens e não demonstra irregularidade ou eficiência. Nas médias
por destino, cada viagem entra uma vez por cidade/UF, usando seu custo
completo. Uma viagem pode participar de vários destinos; os custos associados
não são aditivos entre cidades. As três maiores médias têm apenas uma
observação cada e não demonstram um padrão recorrente de gasto local.

### Regras de qualidade e limites

- `valor_total = diárias + passagens + outros gastos − devoluções`.
  Duração é a diferença entre as datas, com zero no mesmo dia; não é o
  número de diárias pagas.
- Retirei 38.105 repetições exatas de pagamentos e 50 de passagens,
  considerando todos os campos Raw. A fonte não fornece ID único de cada
  transação: essa é uma regra de análise, não comprovação de erro ou economia.
  A Raw original e o impacto financeiro estão preservados para auditoria.
- Mantive 14.768 viagens com órgão superior `Sem informação` e três saldos
  líquidos negativos. Campos opcionais ausentes não são preenchidos por
  inferência; valores desconhecidos não viram zero.
- Há 51.601 viagens sem trecho, 14.742 trechos sem UF, 29 com UF `Inválido`
  e 26.659 com transporte `Inválido`. A Silver de trechos não contém país;
  ausência de UF não comprova destino internacional.
- O rótulo `Sigiloso` reúne R$ 170.659.883,35 em pagamentos e pode combinar
  vários pagadores. Ele permanece nos totais, separado do ranking nominal.
  Órgão superior e órgão pagador são dimensões distintas.

As regras completas e as limitações estão nos guias de
[Silver](docs/etapa_03_transformacao_silver.md) e
[Gold](docs/etapa_04_gold_analises.md).

## Verificações e testes

A revisão reuniu **43 testes aprovados**: 12 de extração, 23 de transformação
Silver e 8 de Gold. Os testes de integração criam e removem bancos temporários
`validacao_*` com dados fictícios; precisam da permissão CREATE DATABASE.

```powershell
$env:TESTAR_POSTGRES = '1'
.\.venv311\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py' -v
Remove-Item Env:TESTAR_POSTGRES
```

Sem `TESTAR_POSTGRES=1`, os testes que dependem do servidor são ignorados.
A modelagem tem uma validação adicional em instância PostgreSQL isolada:

```powershell
.\.venv311\Scripts\python.exe tests/validar_modelagem.py
```

Esse teste utiliza `initdb`, `pg_ctl` e `psql` da instalação PostgreSQL 18 no
Windows. A revisão também confere os artefatos do notebook, os links locais,
as dependências e os requisitos do enunciado. As evidências e o estado da
entrega estão no [guia da revisão final](docs/etapa_05_revisao_entrega.md).

## Organização e rastreabilidade

Os arquivos numerados ficam na raiz; módulos de apoio separam configuração,
conexão, extração, conversões, transformação, agregações e visualização.
`scripts/` reúne executores e conferências; `tests/` contém os testes;
`docs/` reúne os guias, o [dicionário das três camadas](docs/dicionario_de_dados.md)
e as figuras. A referência de execução é a raiz do repositório.

Credenciais ficam no `.env`. CSVs, ZIPs, manifestos, descartes e relatórios
ficam em `data/` ou `.local/`, fora do Git. A Raw preserva os textos e os
arquivos originais; os manifestos registram contagens, checksums e status.
As tabelas de cada camada são atualizadas em transações, com reversão em
caso de falha antes do commit.

O versionamento utiliza branches `feat/NN-descricao`, commits pequenos no
formato `tipo(escopo): descrição` e integração por PR para `main`, preservando
as branches. O [plano de trabalho](docs/plano_de_trabalho.md) registra as etapas.

## Melhorias futuras

Posso aprofundar a análise com medianas, distribuições e comparações por
situação da viagem. Um ranking complementar com amostra mínima ajudaria a
avaliar a estabilidade das médias por destino. A identificação internacional
exige ampliar explicitamente o modelo Silver para incluir país.

Para operação recorrente, posso acrescentar agendamento, histórico de
versões das camadas Silver/Gold, índices orientados às consultas e execução
automática dos testes em integração contínua. Essas melhorias não fazem
parte da entrega implementada.
