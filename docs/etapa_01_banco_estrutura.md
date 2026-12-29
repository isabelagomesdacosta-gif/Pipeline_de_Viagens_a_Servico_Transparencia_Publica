# Etapa 1 — Banco e estrutura

## Primeiro passo: configuração do ambiente

Iniciei a etapa na branch `feat/01-banco-estrutura`, a partir da `main` após
a integração do planejamento. Este primeiro passo prepara a configuração e
a conexão utilizadas na criação do banco e na carga dos dados.

| Arquivo | Função |
| --- | --- |
| `config.py` | Lê o `.env`, configura PostgreSQL, caminhos, CSVs e ID do ZIP no Drive |
| `banco.py` | Disponibiliza conexão, execução de SQL e inserção em lote |
| `.env.example` | Documenta as variáveis de conexão, sem senha preenchida |
| `requirements.txt` | Declara o driver PostgreSQL |

Utilizei os arquivos de apoio do professor como base. Na configuração,
acrescentei a leitura do ID do Drive pelo `.env` e o suporte a arquivos UTF-8
com BOM. Nas funções de banco, os cursores são fechados ao final das operações
e as transações são desfeitas em caso de erro. A mensagem de falha de conexão
orienta a conferir a configuração sem reproduzir os detalhes das credenciais.

As funções `executar` e `inserir_em_lote` confirmam cada operação. A extração
utiliza o cursor diretamente e controla a transação da carga completa,
conforme implementado na [etapa 2](etapa_02_extracao_raw.md).

## Preparar o ambiente

Na raiz do projeto, pelo PowerShell:

```powershell
py -3.11 -m venv .venv311
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Preencha `POSTGRES_PASSWORD` somente no `.env` e confira as demais variáveis
antes de utilizar a conexão. Não sobrescreva um `.env` já configurado.

## Verificação do primeiro passo

O ambiente `.venv311` utiliza Python 3.11.9 e o driver `psycopg2-binary`
2.9.13, com a versão fixada no arquivo de dependências.

As verificações deste passo abrangem a sintaxe e a importação dos módulos,
a prioridade das variáveis de ambiente sobre o `.env`, o mapeamento dos quatro
CSVs, os links locais e as regras do `.gitignore`. As funções de banco são
verificadas com conexões simuladas para conferir confirmação e reversão de
transações, lote vazio e a mensagem de erro de conexão. A conexão com o banco
principal também foi confirmada na execução desta etapa.

## Segundo passo: SQL das oito tabelas

Criei [0_criar_banco.sql](../0_criar_banco.sql) com a criação do banco e das
oito tabelas no schema `public`. O arquivo usa PostgreSQL 18 e o cliente `psql`.
O [dicionário de dados](dicionario_de_dados.md) apresenta os campos, os tipos e
o mapeamento completo dos cabeçalhos dos CSVs.

| Camada | Tabelas | Colunas | Estrutura |
| --- | ---: | ---: | --- |
| Raw | 4 | 65 | Todas VARCHAR sem limite, sem constraints |
| Silver | 4 | 48 | Tipos do enunciado, quatro PK e três FK |

As oito restrições adicionais são dois NOT NULL, cinco CHECK e uma UNIQUE
composta. Os demais NOT NULL correspondem às chaves e aos relacionamentos.
Os três IDs inteiros das tabelas filhas são gerados automaticamente por
`IDENTITY`. A tabela `silver_viagem` é criada primeiro para receber as três FK.

O script cria o banco quando necessário e utiliza `CREATE TABLE IF NOT EXISTS`
para permitir reexecução sem apagar tabelas ou registros. Essa opção não altera
a estrutura de uma tabela já existente; mudanças em estruturas anteriores
precisam de migração explícita. A criação das oito tabelas ocorre em uma
transação. A criação do database fica fora dela, como exige o PostgreSQL.

`valor_total` e `duracao_dias` são preenchidos na transformação. Esta etapa
define as colunas e os tipos, sem calcular métricas ou carregar os CSVs.

## Executar no banco do projeto

Com o `.env` preenchido, na raiz do projeto:

```powershell
.\.venv311\Scripts\python.exe scripts/criar_banco.py
```

O executor lê as credenciais de `config.py`, repassa a senha ao processo pelo
ambiente e executa o SQL com o cliente `psql`. A senha não aparece no arquivo
SQL nem nos argumentos do comando. O cliente deve estar no PATH ou na pasta
padrão do PostgreSQL 18 no Windows. A conta configurada precisa de permissão
para criar o banco e as tabelas.

O SQL completo inclui os comandos `\connect` e `\gexec` do `psql`; para
executá-lo, utilize o executor acima. O Query Tool do pgAdmin não interpreta
esses comandos. As tabelas ficam disponíveis no pgAdmin depois da execução
no banco principal e da atualização da árvore de objetos.

## Validação da modelagem

```powershell
.\.venv311\Scripts\python.exe tests/validar_modelagem.py
```

Validei a criação em uma instância PostgreSQL isolada, iniciada em uma porta
local temporária, com autenticação por senha gerada para o teste. O teste usa
dados fictícios, ignora o banco do `.env` e encerra a instância ao terminar.

- Criação das oito tabelas e conferência das 113 colunas.
- Conferência dos tipos, das chaves, dos campos obrigatórios e dos IDs automáticos.
- Rejeição de 14 operações inválidas, incluindo valores negativos, duplicidade,
  campos obrigatórios ausentes, referência inexistente e exclusão de viagem
  referenciada.
- Preservação de zeros à esquerda, formatos de texto, duplicatas e texto longo
  na Raw.
- Reexecução do SQL com preservação dos registros fictícios existentes.

O relatório da execução fica em `.local/verificacoes/resultado_modelagem.json`,
fora do Git.

## Validação no PostgreSQL principal

Executei `scripts/criar_banco.py` no PostgreSQL **18.7**, na porta **5432**,
criando o banco **`transparencia`** e as oito tabelas no schema **`public`**.
O banco ainda não existia antes dessa execução.

Conferi os tipos das 48 colunas Silver, as 65 colunas Raw sem constraints,
as quatro PK, as três FK, os cinco CHECK, a UNIQUE composta, os nove campos
NOT NULL e os três identificadores automáticos.

Também testei 14 operações inválidas no próprio banco do projeto. Todas foram
rejeitadas com os erros de integridade esperados. Os registros fictícios foram
inseridos em uma transação revertida com ROLLBACK. Utilizei IDs inteiros
explícitos nos testes para preservar as sequências automáticas.

Ao final, confirmei que as oito tabelas estavam vazias e que as sequências
permaneciam sem alterações. Reexecutei o SQL com sucesso e conferi novamente
a preservação das tabelas. O relatório local está em
`.local/verificacoes/resultado_postgresql_principal.json`, fora do Git.

No pgAdmin, as tabelas ficam em `Databases > transparencia > Schemas > public >
Tables`. Se a árvore estiver desatualizada, utilize **Refresh** em `Databases`.

## Conclusão da etapa

A etapa 1 está concluída e validada. O versionamento segue a branch
`feat/01-banco-estrutura`, com commits separados para configuração, SQL,
testes e documentação, e integração à `main` por pull request.

Nenhum dado real foi carregado durante a criação inicial do banco. A carga
posterior está documentada no [guia da etapa 2](etapa_02_extracao_raw.md).

## Referências técnicas

- [PostgreSQL 18 — CREATE TABLE](https://www.postgresql.org/docs/18/sql-createtable.html).
- [PostgreSQL 18 — CREATE DATABASE](https://www.postgresql.org/docs/18/sql-createdatabase.html).
- [PostgreSQL 18 — psql](https://www.postgresql.org/docs/18/app-psql.html).
