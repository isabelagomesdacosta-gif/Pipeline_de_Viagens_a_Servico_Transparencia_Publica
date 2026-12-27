# Pipeline de Viagens a Serviço — Transparência Pública

**Isabela Gomes da Costa** · Python · PostgreSQL · SQL · Análise de Dados

Neste projeto avaliativo do Módulo 1, semana 13, da turma T7 de Análise de Dados
com Python, vou desenvolver um pipeline para transformar os dados de viagens a
serviço em tabelas confiáveis, métricas e gráficos, seguindo a arquitetura
Raw → Silver → Gold.

## Situação atual

Concluí e revisei o levantamento dos requisitos e o plano de trabalho.
A preparação reúne a documentação inicial e as regras de versionamento.
A próxima etapa é preparar a estrutura do projeto e criar as tabelas no
PostgreSQL.

Os dados e os arquivos de apoio estão descompactados em Downloads. O
desenvolvimento seguirá os requisitos da atividade e o padrão de versionamento
que utilizei no projeto anterior.

## Fonte de dados

O enunciado determina o uso de `viagens_2025_6meses.zip`, disponibilizado pelo
professor, com quatro arquivos: `2025_Viagem.csv`, `2025_Pagamento.csv`,
`2025_Passagem.csv` e `2025_Trecho.csv`. O recorte é apresentado pelo professor
como janeiro a junho de 2025; as datas efetivas serão conferidas na carga.

O pipeline deverá baixar esse ZIP automaticamente do Drive. O download manual
atual serve à inspeção e à preparação do projeto.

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

As instruções serão adicionadas conforme as etapas forem implementadas e
executadas. Ainda não existem resultados analíticos nem gráficos validados.
Credenciais ficarão em `.env`; dados brutos e arquivos locais estão no
`.gitignore`.
