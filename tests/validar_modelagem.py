"""Valida o SQL em uma instância PostgreSQL local isolada, com dados fictícios.

Uso: .\.venv311\Scripts\python.exe tests/validar_modelagem.py
Requer initdb, pg_ctl e psql do PostgreSQL 18. Não usa o banco do .env.
"""

import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile

import psycopg2


RAIZ = Path(__file__).resolve().parents[1]
COLUNAS_RAW = {
    "raw_viagem": 22, "raw_pagamento": 10,
    "raw_passagem": 19, "raw_trecho": 14,
}
COLUNAS_SILVER = {
    "silver_viagem": 18, "silver_pagamento": 7,
    "silver_passagem": 12, "silver_trecho": 11,
}
TIPOS_SILVER = {
    "silver_viagem": {
        "character varying(20)": "id_viagem num_proposta cod_orgao_superior",
        "character varying(50)": "situacao",
        "character varying(5)": "viagem_urgente",
        "character varying(255)": "nome_orgao_superior nome_viajante cargo",
        "date": "data_inicio data_fim",
        "character varying(4000)": "destinos motivo",
        "numeric(10,2)": (
            "valor_diarias valor_passagens valor_devolucao valor_outros_gastos"
        ),
        "numeric(12,2)": "valor_total",
        "integer": "duracao_dias",
    },
    "silver_pagamento": {
        "integer": "id_pagamento",
        "character varying(20)": "id_viagem num_proposta",
        "character varying(255)": "nome_orgao_pagador nome_ug_pagadora",
        "character varying(50)": "tipo_pagamento",
        "numeric(10,2)": "valor",
    },
    "silver_passagem": {
        "integer": "id_passagem",
        "character varying(20)": "id_viagem",
        "character varying(50)": "meio_transporte",
        "character varying(60)": "pais_origem_ida pais_destino_ida",
        "character varying(40)": "uf_origem_ida uf_destino_ida",
        "character varying(80)": "cidade_origem_ida cidade_destino_ida",
        "numeric(10,2)": "valor_passagem taxa_servico",
        "date": "data_emissao",
    },
    "silver_trecho": {
        "integer": "id_trecho sequencia_trecho",
        "character varying(20)": "id_viagem",
        "date": "origem_data destino_data",
        "character varying(40)": "origem_uf destino_uf",
        "character varying(80)": "origem_cidade destino_cidade",
        "character varying(50)": "meio_transporte",
        "numeric(10,2)": "numero_diarias",
    },
}


def executar(comando, ambiente):
    # pg_ctl inicia processos persistentes. Arquivo, em vez de PIPE, evita
    # aguardar EOF de handles herdados pelos processos filhos no Windows.
    with tempfile.TemporaryFile(mode="w+b") as saida:
        resultado = subprocess.run(
            [str(item) for item in comando], env=ambiente,
            stdout=saida, stderr=subprocess.STDOUT, timeout=60,
        )
        if resultado.returncode:
            saida.seek(0)
            raise RuntimeError(saida.read().decode("utf-8", errors="replace"))


def validar_conexao(conexao):
    """Confere o catálogo e testa as restrições por inserções controladas."""
    resultados = []
    with conexao.cursor() as cursor:
        cursor.execute(
            "SELECT table_name, COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = 'public' GROUP BY table_name"
        )
        assert dict(cursor.fetchall()) == {**COLUNAS_RAW, **COLUNAS_SILVER}
        resultados.append("Oito tabelas e todas as 113 colunas esperadas")

        cursor.execute(
            "SELECT data_type, character_maximum_length, is_nullable "
            "FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name LIKE 'raw_%'"
        )
        assert all(row == ("character varying", None, "YES")
                   for row in cursor.fetchall())
        cursor.execute(
            "SELECT COUNT(*) FROM pg_constraint c JOIN pg_class t "
            "ON t.oid = c.conrelid JOIN pg_namespace n "
            "ON n.oid = t.relnamespace WHERE n.nspname = 'public' "
            "AND t.relname LIKE 'raw_%'"
        )
        assert cursor.fetchone()[0] == 0
        resultados.append("Raw: 65 VARCHAR sem limite e nenhuma constraint")

        for tabela, grupos in TIPOS_SILVER.items():
            esperado = {
                coluna: tipo
                for tipo, colunas in grupos.items()
                for coluna in colunas.split()
            }
            cursor.execute(
                "SELECT a.attname, format_type(a.atttypid, a.atttypmod) "
                "FROM pg_attribute a JOIN pg_class t ON t.oid = a.attrelid "
                "JOIN pg_namespace n ON n.oid = t.relnamespace "
                "WHERE n.nspname = 'public' AND t.relname = %s "
                "AND a.attnum > 0 AND NOT a.attisdropped", (tabela,),
            )
            assert dict(cursor.fetchall()) == esperado, tabela
        cursor.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND is_nullable = 'NO'"
        )
        assert set(cursor.fetchall()) == {
            ("silver_viagem", "id_viagem"),
            ("silver_viagem", "nome_orgao_superior"),
            ("silver_pagamento", "id_pagamento"),
            ("silver_pagamento", "id_viagem"),
            ("silver_pagamento", "tipo_pagamento"),
            ("silver_passagem", "id_passagem"),
            ("silver_passagem", "id_viagem"),
            ("silver_trecho", "id_trecho"),
            ("silver_trecho", "id_viagem"),
        }
        resultados.append("Silver: 48 tipos e nove campos NOT NULL conferidos")

        cursor.execute(
            "SELECT c.contype, COUNT(*) FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid "
            "JOIN pg_namespace n ON n.oid = t.relnamespace "
            "WHERE n.nspname = 'public' AND t.relname LIKE 'silver_%' "
            "AND c.contype IN ('p', 'f', 'c', 'u') GROUP BY c.contype"
        )
        assert dict(cursor.fetchall()) == {"p": 4, "f": 3, "c": 5, "u": 1}
        cursor.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND is_identity = 'YES'"
        )
        assert set(cursor.fetchall()) == {
            ("silver_pagamento", "id_pagamento"),
            ("silver_passagem", "id_passagem"),
            ("silver_trecho", "id_trecho"),
        }
        resultados.append("Silver: 4 PK, 3 FK, 5 CHECK, 1 UNIQUE e 3 IDENTITY")

        cursor.execute(
            "INSERT INTO silver_viagem "
            "(id_viagem, nome_orgao_superior, valor_diarias) "
            "VALUES ('V001', 'Orgao ficticio', 100.00)"
        )
        cursor.execute(
            "INSERT INTO silver_pagamento (id_viagem, tipo_pagamento, valor) "
            "VALUES ('V001', 'Diarias', 0) RETURNING id_pagamento"
        )
        assert isinstance(cursor.fetchone()[0], int)
        cursor.execute(
            "INSERT INTO silver_passagem "
            "(id_viagem, valor_passagem, taxa_servico) "
            "VALUES ('V001', 0, 0) RETURNING id_passagem"
        )
        assert isinstance(cursor.fetchone()[0], int)
        cursor.execute(
            "INSERT INTO silver_trecho "
            "(id_viagem, sequencia_trecho, numero_diarias) "
            "VALUES ('V001', 1, 0) RETURNING id_trecho"
        )
        assert isinstance(cursor.fetchone()[0], int)
        resultados.append(
            "Insercoes validas, valores zero e IDs automaticos aceitos"
        )

        casos = [
            ("PK viagem", "23505", "INSERT INTO silver_viagem "
             "(id_viagem, nome_orgao_superior) VALUES ('V001', 'Teste')"),
            ("NOT NULL id_viagem", "23502", "INSERT INTO silver_viagem "
             "(nome_orgao_superior) VALUES ('Teste')"),
            ("NOT NULL orgao", "23502", "INSERT INTO silver_viagem "
             "(id_viagem) VALUES ('V002')"),
            ("CHECK diarias viagem", "23514", "INSERT INTO silver_viagem "
             "(id_viagem, nome_orgao_superior, valor_diarias) "
             "VALUES ('V002', 'Teste', -1)"),
            ("NOT NULL tipo pagamento", "23502",
             "INSERT INTO silver_pagamento "
             "(id_viagem, valor) VALUES ('V001', 10)"),
            ("CHECK pagamento", "23514", "INSERT INTO silver_pagamento "
             "(id_viagem, tipo_pagamento, valor) "
             "VALUES ('V001', 'Teste', -1)"),
            ("CHECK passagem", "23514", "INSERT INTO silver_passagem "
             "(id_viagem, valor_passagem, taxa_servico) "
             "VALUES ('V001', -1, 0)"),
            ("CHECK taxa", "23514", "INSERT INTO silver_passagem "
             "(id_viagem, valor_passagem, taxa_servico) "
             "VALUES ('V001', 0, -1)"),
            ("CHECK diarias trecho", "23514", "INSERT INTO silver_trecho "
             "(id_viagem, sequencia_trecho, numero_diarias) "
             "VALUES ('V001', 2, -1)"),
            ("UNIQUE viagem e sequencia", "23505", "INSERT INTO silver_trecho "
             "(id_viagem, sequencia_trecho) VALUES ('V001', 1)"),
            ("FK pagamento", "23503", "INSERT INTO silver_pagamento "
             "(id_viagem, tipo_pagamento) VALUES ('INEXISTENTE', 'Teste')"),
            ("FK passagem", "23503", "INSERT INTO silver_passagem "
             "(id_viagem) VALUES ('INEXISTENTE')"),
            ("FK trecho", "23503", "INSERT INTO silver_trecho "
             "(id_viagem) VALUES ('INEXISTENTE')"),
            ("Exclusao da viagem referenciada", "23503",
             "DELETE FROM silver_viagem WHERE id_viagem = 'V001'"),
        ]
        for nome, codigo, sql in casos:
            cursor.execute("SAVEPOINT verificar_restricao")
            try:
                cursor.execute(sql)
            except psycopg2.Error as erro:
                assert erro.pgcode == codigo, (nome, erro.pgcode)
                cursor.execute("ROLLBACK TO SAVEPOINT verificar_restricao")
            else:
                raise AssertionError(f"Restricao nao aplicada: {nome}")
            cursor.execute("RELEASE SAVEPOINT verificar_restricao")
        resultados.append(f"{len(casos)} violacoes de integridade rejeitadas")

        texto = "000123; 1.272,97; 31/01/2025; " + "x" * 5000
        cursor.executemany(
            "INSERT INTO raw_viagem (id_viagem, motivo) VALUES (%s, %s)",
            [("000123", texto), ("000123", texto)],
        )
        cursor.execute("SELECT id_viagem, motivo FROM raw_viagem")
        assert cursor.fetchall() == [("000123", texto), ("000123", texto)]
        resultados.append("Raw preserva texto longo, formatos e duplicatas")
    conexao.commit()
    return resultados


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--postgres-bin", type=Path,
        default=Path(r"C:\Program Files\PostgreSQL\18\bin"),
    )
    argumentos = parser.parse_args()
    binarios = argumentos.postgres_bin
    for nome in ("initdb.exe", "pg_ctl.exe", "psql.exe"):
        if not (binarios / nome).is_file():
            raise RuntimeError(f"Binario nao encontrado: {binarios / nome}")
    base = (RAIZ / ".local" / "verificacoes").resolve()
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="modelagem_", dir=base) as pasta:
        pasta = Path(pasta).resolve()
        assert pasta.is_relative_to(base)
        dados = pasta / "data"
        senha = secrets.token_urlsafe(32)
        arquivo_senha = pasta / ".env"
        arquivo_senha.write_text(senha + "\n", encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            porta = sock.getsockname()[1]
        ambiente = os.environ.copy()
        ambiente.update({
            "PGHOST": "127.0.0.1", "PGPORT": str(porta),
            "PGUSER": "validacao", "PGPASSWORD": senha,
            "PGCLIENTENCODING": "UTF8", "PGCONNECT_TIMEOUT": "10",
        })
        executar([
            binarios / "initdb.exe", "-D", dados, "--username=validacao",
            "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C",
            "--pwfile", arquivo_senha,
        ], ambiente)
        iniciou = False
        try:
            executar([
                binarios / "pg_ctl.exe", "-D", dados,
                "-l", pasta / "server.log",
                "-o", f"-h 127.0.0.1 -p {porta}", "-w", "start",
            ], ambiente)
            iniciou = True
            # Usa o executor da aplicação com destino de teste explícito.
            ambiente.update({
                "POSTGRES_HOST": "127.0.0.1", "POSTGRES_PORT": str(porta),
                "POSTGRES_USER": "validacao", "POSTGRES_PASSWORD": senha,
                "POSTGRES_DATABASE": "validacao_viagens",
                "PATH": str(binarios) + os.pathsep + ambiente.get("PATH", ""),
            })
            comando = [sys.executable, RAIZ / "scripts" / "criar_banco.py"]
            executar(comando, ambiente)
            conexao = psycopg2.connect(
                host="127.0.0.1", port=porta, user="validacao",
                password=senha, dbname="validacao_viagens",
            )
            try:
                resultados = validar_conexao(conexao)
                executar(comando, ambiente)
                with conexao.cursor() as cursor:
                    cursor.execute("SELECT COUNT(*) FROM raw_viagem")
                    assert cursor.fetchone()[0] == 2
                    cursor.execute("SELECT COUNT(*) FROM silver_viagem")
                    assert cursor.fetchone()[0] == 1
                resultados.append(
                    "Reexecucao do SQL preserva tabelas e registros existentes"
                )
            finally:
                conexao.close()
            relatorio = {
                "status": "aprovado", "instancia": "isolada",
                "dados": "ficticios", "verificacoes": resultados,
            }
            (base / "resultado_modelagem.json").write_text(
                json.dumps(relatorio, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            for item in resultados:
                print(f"OK: {item}")
        finally:
            # A pasta temporária foi conferida dentro de .local/verificacoes.
            # Encerra apenas o servidor iniciado com este diretório de dados.
            if iniciou or (dados / "postmaster.pid").exists():
                executar([
                    binarios / "pg_ctl.exe", "-D", dados,
                    "-m", "fast", "-w", "stop",
                ], ambiente)
    print("Instancia isolada encerrada. PostgreSQL principal preservado.")


if __name__ == "__main__":
    main()
