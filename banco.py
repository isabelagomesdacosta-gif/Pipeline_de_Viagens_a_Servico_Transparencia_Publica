"""Conexão e operações de apoio, a partir do material da disciplina."""

import psycopg2
from psycopg2 import Error

from config import POSTGRES_CONFIG


def conectar():
    """Abre uma conexão com o banco configurado no .env."""
    try:
        return psycopg2.connect(**POSTGRES_CONFIG)
    except Error:
        raise RuntimeError(
            "Não foi possível conectar ao PostgreSQL. Confira o .env, "
            "o serviço e a criação do banco em 0_criar_banco.sql."
        ) from None


def executar(conexao, sql):
    """Executa um comando e confirma a transação; desfaz em caso de erro."""
    try:
        with conexao.cursor() as cursor:
            cursor.execute(sql)
        conexao.commit()
    except Error:
        conexao.rollback()
        raise


def inserir_em_lote(conexao, sql_insert, linhas):
    """Insere um lote e confirma a transação; desfaz em caso de erro."""
    if not linhas:
        return
    try:
        with conexao.cursor() as cursor:
            cursor.executemany(sql_insert, linhas)
        conexao.commit()
    except Error:
        conexao.rollback()
        raise
