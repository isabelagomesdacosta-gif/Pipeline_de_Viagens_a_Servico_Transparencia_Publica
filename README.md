# Pipeline de Viagens a Serviço — Transparência Pública

**Isabela Gomes da Costa** · Python · PostgreSQL · SQL · Análise de Dados

Neste projeto avaliativo do Módulo 1, semana 13, da turma T7 de Análise de Dados
com Python, vou desenvolver um pipeline para transformar os dados de viagens a
serviço em tabelas confiáveis, métricas e gráficos, seguindo a arquitetura
Raw → Silver → Gold.

## Situação atual

Concluí e revisei o levantamento dos requisitos e o plano de trabalho.
A preparação reúne a documentação inicial e as regras de versionamento.
Concluí a etapa 1 com a configuração do ambiente, as funções de conexão e o SQL
das oito tabelas Raw e Silver. Criei o banco `transparencia` no PostgreSQL local
e validei a modelagem tanto em uma instância isolada quanto no banco do projeto.
Ao concluir a etapa 1, as oito tabelas estavam vazias e prontas para receber
os dados das próximas etapas.
Os resultados e os comandos de execução estão na
[documentação da etapa 1](docs/etapa_01_banco_estrutura.md).

Na etapa 2, implementei e executei localmente a extração automática do ZIP e
a carga Raw. Duas execuções completas mantiveram **1.879.385 registros**, sem
duplicação causada pela reexecução. A etapa foi revisada e aprovada, com
versionamento por branch e integração à `main` por pull request. Os detalhes estão no
[guia da etapa 2](docs/etapa_02_extracao_raw.md).

Os dados e os arquivos de apoio estão descompactados em Downloads. O
desenvolvimento seguirá os requisitos da atividade e o padrão de versionamento
que utilizei no projeto anterior.

## Fonte de dados

O enunciado determina o uso de `viagens_2025_6meses.zip`, disponibilizado pelo
professor, com quatro arquivos: `2025_Viagem.csv`, `2025_Pagamento.csv`,
`2025_Passagem.csv` e `2025_Trecho.csv`. O recorte é apresentado pelo professor
como janeiro a junho de 2025; as datas efetivas serão conferidas na carga.

O pipeline baixa esse ZIP automaticamente do Drive. O download manual foi
utilizado na inspeção e na preparação inicial do projeto.

## Arquitetura prevista

```mermaid
flowchart LR
    D[ZIP do professor no Drive] --> E[Extração automática]
    E --> R[Raw: quatro tabelas de texto]
    R --> S[Silver: quatro tabelas tipadas e relacionadas]
    S --> G[Gold: tabelas e views agregadas]
    G --> N[Notebook: consultas, tabelas, gráficos e conclusões]
```

Os arquivos de execução serão `0_criar_banco.sql`, `1_extrair.py`,
`2_transformar.py` e `3_analise.ipynb`, com `config.py`, `banco.py`,
`.env.example` e `requirements.txt` como apoio. A documentação ficará em `docs/`.

## Desenvolvimento por etapas

Vou desenvolver, verificar e revisar cada etapa localmente antes de aprovar
sua publicação no GitHub. Para o versionamento, vou utilizar branches `feat/`
por etapa, commits pequenos no formato `tipo(escopo): descrição` e integração
por pull request para `main`, mantendo o padrão do meu projeto anterior.

O [plano de trabalho](docs/plano_de_trabalho.md) detalha as entregas e seus
critérios de validação. O [inventário de fontes](docs/fontes_e_ambiente.md)
reúne as referências e a localização dos arquivos de apoio.

## Execução e resultados

A criação do banco pode ser executada com Python 3.11 e PostgreSQL 18,
seguindo o [guia da etapa 1](docs/etapa_01_banco_estrutura.md). O SQL foi
reexecutado com sucesso e as verificações de integridade passaram.

Credenciais ficam em `.env`; dados brutos e arquivos locais estão no
`.gitignore`. O [dicionário de dados](docs/dicionario_de_dados.md) documenta as
oito tabelas. A carga Raw pode ser executada com `1_extrair.py`, conforme o
[guia da etapa 2](docs/etapa_02_extracao_raw.md). A transformação Silver, as
métricas e os gráficos serão desenvolvidos nas próximas etapas.
