# Fontes de dados e ambiente de desenvolvimento

## Documentos e referências

- Enunciado da atividade: requisitos, dicionário Silver, constraints, arquivos
  de entrega e critérios de avaliação. A cópia de referência está em
  `.local/referencias/enunciado_original.txt`, fora do Git.
- [Pasta do professor — Projeto Módulo 1](https://drive.google.com/drive/folders/1J_0kDNI_2p3wHtmgbiwTpGD744beMvdL).
- [Arquivos de apoio PostgreSQL](https://drive.google.com/drive/folders/1iK1NAPYLb8J6UVcrE25ludX-0r_USa4G):
  `config.py`, `banco.py` e `.env.example`, fornecidos pelo professor. A
  configuração utiliza `psycopg2`, blocos de 50.000 linhas, separador `;`,
  encoding `latin-1` e banco padrão `transparencia`.
- [Pasta de dados do professor](https://drive.google.com/drive/folders/1s9PEJJSWQds4qcs3x61cfGxA1WA15Ffm).
- [ZIP de seis meses de 2025](https://drive.google.com/file/d/1R6re1574aCeqNfwJXQ_T7BwHCEsPfgvc/view).
  ID do arquivo para configurar o download: `1R6re1574aCeqNfwJXQ_T7BwHCEsPfgvc`.
- [README do projeto anterior](https://github.com/isabelagomesdacosta-gif/Pipeline_de_Risco_de_Credito_e_Relatorio_de_Cliente/blob/main/README.md):
  referência do padrão de versionamento mantido neste projeto, com
  branches `feat/`, commits no formato `tipo(escopo): descrição` e integração
  por pull request para `main`.

## Descompactação em Downloads

Os arquivos estão descompactados em subpastas com os nomes dos respectivos
ZIPs, na pasta Downloads. Os compactados originais estão preservados. Os
tamanhos dos arquivos extraídos correspondem aos tamanhos registrados nos ZIPs.

| Pasta em `C:\Users\isabe\Downloads` | Conteúdo |
| --- | --- |
| `viagens_2025_6meses` | Quatro CSVs de viagens, pagamentos, passagens e trechos |
| `drive-download-20261227T195920Z-1-001` | `config.py`, `banco.py` e `.env.example` para PostgreSQL |
| `drive-download-20261227T195931Z-1-001` | `config.py`, `banco.py` e `.env.example` para MySQL |

| Arquivo CSV | Tamanho descompactado em bytes | Colunas no cabeçalho |
| --- | ---: | ---: |
| `2025_Viagem.csv` | 203.423.796 | 22 |
| `2025_Pagamento.csv` | 115.155.136 | 10 |
| `2025_Passagem.csv` | 42.030.917 | 19 |
| `2025_Trecho.csv` | 124.302.973 | 14 |

Na inspeção inicial, utilizei separador `;` e encoding `latin-1` para conferir
os cabeçalhos. O primeiro cabeçalho de Trecho inclui um espaço ao final do nome
do identificador; o mapeamento de colunas considera essa diferença.
As contagens foram verificadas na carga Raw, descrita no
[guia da etapa 2](etapa_02_extracao_raw.md). As datas foram conferidas na
transformação Silver e no notebook; há términos de viagem até 05/04/2026.

## Ambiente de desenvolvimento

- Windows com PowerShell.
- Python 3.11.9 utilizado na validação, com ambiente virtual `.venv311`.
- Serviço `postgresql-x64-18` em execução.
- Git/GitHub com branch principal `main` e branches `feat/` por etapa.
- Perfil GitHub: `isabelagomesdacosta-gif`.

A modelagem inicial das oito tabelas está em `0_criar_banco.sql`, validada em uma
instância isolada e no PostgreSQL 18.7 principal. O banco `transparencia`, na
porta 5432, utiliza o schema `public`. Depois da execução local
da etapa 2, a Raw contém 1.879.385 registros. A transformação local da etapa 3
produziu 1.841.230 registros Silver, com 38.155 repetições exatas retiradas e
impacto documentado. As instruções e os resultados estão na
[documentação da etapa 1](etapa_01_banco_estrutura.md) e no
[guia da etapa 2](etapa_02_extracao_raw.md) e no
[guia da etapa 3](etapa_03_transformacao_silver.md).

A etapa 4 acrescenta quatro tabelas `gold_*` e quatro views `vw_gold_*` ao
mesmo schema `public`. O notebook usa pandas e Matplotlib; NBClient executa
as células e NBConvert gera a prévia HTML local. As versões diretas estão
fixadas em `requirements.txt`. A modelagem, as referências técnicas e a
execução estão no [guia da etapa 4](etapa_04_gold_analises.md).

O conjunto completo possui 12 tabelas comuns e quatro views: quatro Raw,
quatro Silver, quatro Gold e suas quatro views. O
[dicionário de dados](dicionario_de_dados.md) cobre as três camadas. A revisão
da documentação e dos requisitos está no
[guia da etapa 5](etapa_05_revisao_entrega.md). As instruções para uma nova
cópia do projeto estão no [README](../README.md); os caminhos de Downloads
acima registram somente os materiais inspecionados durante a preparação.
