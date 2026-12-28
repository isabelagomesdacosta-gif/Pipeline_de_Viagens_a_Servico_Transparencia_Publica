# Pipeline de Viagens a Serviço — Transparência Pública

**Isabela Gomes da Costa** · Python · PostgreSQL · SQL · Análise de Dados

Neste projeto avaliativo do Módulo 1, semana 13, da turma T7 de Análise de Dados
com Python, vou desenvolver um pipeline para transformar os dados de viagens a
serviço em tabelas confiáveis, métricas e gráficos, seguindo a arquitetura
Raw → Silver → Gold.

## Situação atual

Concluí as etapas 1 e 2: o banco `transparencia` está criado, e a extração
automática carrega os quatro CSVs na Raw. Duas execuções completas mantiveram
**1.879.385 registros**, sem duplicação causada pela reexecução.

Implementei e validei localmente a etapa 3. A Silver contém **1.841.230
registros**, com datas e valores tipados, chaves respeitadas e as colunas
calculadas. Retirei 38.155 repetições exatas e registrei seu impacto financeiro.
As viagens com órgão superior desconhecido foram preservadas com o rótulo
original, e os saldos líquidos negativos da fonte estão sinalizados.

A etapa 3 foi revisada e aprovada, com commits na branch
`feat/03-transformacao-silver` e integração à `main` por pull request. Os
procedimentos e os resultados estão nos guias de
[banco e estrutura](docs/etapa_01_banco_estrutura.md),
[extração e Raw](docs/etapa_02_extracao_raw.md) e
[transformação Silver](docs/etapa_03_transformacao_silver.md).

Implementei e validei a etapa 4, com quatro tabelas e quatro views Gold.
O [notebook executado](3_analise.ipynb) responde às sete perguntas de negócio
com SQL, tabelas, gráficos e interpretações. A etapa foi revisada e aprovada,
com commits em `feat/04-gold-analises` e integração à `main` por pull request. O
[guia de Gold e análise](docs/etapa_04_gold_analises.md) explica os cálculos,
a cobertura dos dados, as verificações e os resultados.

Os dados e os arquivos de apoio estão descompactados em Downloads. O
desenvolvimento seguirá os requisitos da atividade e o padrão de versionamento
que utilizei no projeto anterior.

## Fonte de dados

O enunciado determina o uso de `viagens_2025_6meses.zip`, disponibilizado pelo
professor, com quatro arquivos: `2025_Viagem.csv`, `2025_Pagamento.csv`,
`2025_Passagem.csv` e `2025_Trecho.csv`. O recorte é apresentado pelo professor
como janeiro a junho de 2025. A conferência identificou viagens que terminam
em 2026; as datas originais foram preservadas e documentadas na transformação.

O pipeline baixa esse ZIP automaticamente do Drive. O download manual foi
utilizado na inspeção e na preparação inicial do projeto.

## Arquitetura

```mermaid
flowchart LR
    D[ZIP do professor no Drive] --> E[Extração automática]
    E --> R[Raw: quatro tabelas de texto]
    R --> S[Silver: quatro tabelas tipadas e relacionadas]
    S --> G[Gold: tabelas e views agregadas]
    G --> N[Notebook: consultas, tabelas, gráficos e conclusões]
```

Os arquivos de execução são `0_criar_banco.sql`, `1_extrair.py`,
`2_transformar.py` e `3_analise.ipynb`, com `config.py`, `banco.py`,
`.env.example` e `requirements.txt` como apoio. A documentação está em `docs/`.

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
[guia da etapa 2](docs/etapa_02_extracao_raw.md). A transformação é executada
com `2_transformar.py`, conforme o
[guia da etapa 3](docs/etapa_03_transformacao_silver.md).

Com a Silver carregada, a análise completa pode ser executada no PowerShell:

```powershell
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
.\.venv311\Scripts\python.exe scripts/executar_analise.py
```

A execução atualiza somente a Gold, confere os totais, salva o notebook com
sete gráficos incorporados e gera a prévia local `output/3_analise.html`.
Os gráficos também ficam em `docs/graficos/`. O notebook executado pode ser
lido sem conectar ao banco. Uma nova execução precisa do PostgreSQL e do
`.env` local, conforme o [guia da etapa 4](docs/etapa_04_gold_analises.md).

O custo líquido das 341.860 viagens é **R$ 1.188.144.731,13**. O Ministério
da Justiça e Segurança Pública lidera entre os órgãos superiores
identificados. Veículo Oficial é o transporte mais frequente nos trechos;
São Paulo é a UF de destino com mais trechos. As médias por destino usam
o custo completo das viagens associadas e exigem atenção à quantidade de
observações. Pagamentos sob `Sigiloso` e rótulos de UF `Inválido` são
preservados e destacados na cobertura, sem representar entidades
identificadas nos rankings.
