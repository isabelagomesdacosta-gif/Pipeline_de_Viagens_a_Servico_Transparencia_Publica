"""Reconcilia os quatro CSVs preservados com o conteúdo das tabelas Raw."""

import argparse
import csv
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import sys

from psycopg2 import sql


PASTA_RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PASTA_RAIZ))

from banco import conectar  # noqa: E402
from config import (  # noqa: E402
    ARQUIVOS, CSV_ENCODING, CSV_SEPARADOR, PASTA_DADOS,
)
from extracao import ResumoConteudo, sha256_arquivo  # noqa: E402
from mapeamento_raw import MAPEAMENTO_RAW  # noqa: E402


def verificar(manifesto_path):
    manifesto = json.loads(Path(manifesto_path).read_text(encoding="utf-8"))
    if not manifesto.get("dados_confirmados"):
        raise ValueError("O manifesto não representa uma carga confirmada.")
    if sha256_arquivo(
        PASTA_DADOS / "raw" / manifesto["zip_sha256"] / "fonte.zip"
    ) != manifesto["zip_sha256"]:
        raise ValueError("Checksum do ZIP preservado divergente.")
    resultado = {
        "execucao": manifesto["execucao"], "status": "aprovado",
        "verificado_utc": datetime.now(timezone.utc).isoformat(),
        "tabelas": {},
    }
    conexao = conectar()
    try:
        conexao.set_session(isolation_level="REPEATABLE READ", readonly=True)
        for tipo, item in ARQUIVOS.items():
            info = manifesto["arquivos"][tipo]
            caminho = (PASTA_DADOS / info["arquivo"]).resolve()
            if not caminho.is_relative_to(PASTA_DADOS.resolve()):
                raise ValueError("Caminho do CSV fora da pasta de dados.")
            if sha256_arquivo(caminho) != info["sha256"]:
                raise ValueError(f"Checksum do CSV divergente em {tipo}.")
            resumo_csv = ResumoConteudo()
            with caminho.open(encoding=CSV_ENCODING, newline="") as arquivo:
                leitor = csv.reader(
                    arquivo, delimiter=CSV_SEPARADOR, strict=True,
                )
                cabecalho = next(leitor)
                if cabecalho != [p[0] for p in MAPEAMENTO_RAW[tipo]]:
                    raise ValueError(f"Cabeçalho divergente em {tipo}.")
                while linhas := list(itertools.islice(leitor, 10_000)):
                    resumo_csv.adicionar(linhas)
            resumo_banco = ResumoConteudo()
            colunas = sql.SQL(", ").join(
                sql.Identifier(p[1]) for p in MAPEAMENTO_RAW[tipo]
            )
            with conexao.cursor(name="verificar_" + tipo) as cursor:
                cursor.execute(
                    sql.SQL("SELECT {} FROM public.{}").format(
                        colunas, sql.Identifier(item["tabela_raw"]),
                    )
                )
                while linhas := cursor.fetchmany(10_000):
                    resumo_banco.adicionar(linhas)
            esperado = manifesto["resultados"][tipo]
            if not (
                resumo_csv.resultado() == resumo_banco.resultado() == esperado
            ):
                raise ValueError(f"Conteúdo ou contagem divergente em {tipo}.")
            resultado["tabelas"][item["tabela_raw"]] = {
                "registros": resumo_banco.registros,
                "conteudo_confere": True, "checksum_csv_confere": True,
            }
            print(
                f"OK: {item['tabela_raw']}: {resumo_banco.registros} registros"
            )
        with conexao.cursor() as cursor:
            resultado["silver"] = {}
            for tipo in ARQUIVOS:
                tabela = "silver_" + tipo
                cursor.execute(
                    sql.SQL("SELECT COUNT(*) FROM public.{}").format(
                        sql.Identifier(tabela)
                    )
                )
                resultado["silver"][tabela] = cursor.fetchone()[0]
    finally:
        conexao.rollback()
        conexao.close()
    return resultado


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifesto", type=Path)
    parser.add_argument(
        "--saida", type=Path,
        default=PASTA_RAIZ / ".local/verificacoes/resultado_raw.json",
    )
    argumentos = parser.parse_args()
    resultado = verificar(argumentos.manifesto)
    argumentos.saida.parent.mkdir(parents=True, exist_ok=True)
    argumentos.saida.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    print("Conferência completa aprovada. Relatório:", argumentos.saida)


if __name__ == "__main__":
    main()
