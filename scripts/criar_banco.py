"""Executa 0_criar_banco.sql com psql, usando a configuração do .env."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


PASTA_RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PASTA_RAIZ))

from config import POSTGRES_CONFIG  # noqa: E402


def localizar_psql():
    """Procura o cliente no PATH ou na instalação PostgreSQL 18 do Windows."""
    caminho = shutil.which("psql")
    if caminho:
        return caminho
    candidato = (
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "PostgreSQL" / "18" / "bin" / "psql.exe"
    )
    if candidato.is_file():
        return str(candidato)
    raise RuntimeError("Cliente psql não encontrado. Adicione-o ao PATH.")


def main():
    """Cria o banco e as tabelas, sem colocar a senha na linha de comando."""
    ambiente = os.environ.copy()
    ambiente.update({
        "PGHOST": POSTGRES_CONFIG["host"],
        "PGPORT": str(POSTGRES_CONFIG["port"]),
        "PGUSER": POSTGRES_CONFIG["user"],
        "PGPASSWORD": POSTGRES_CONFIG["password"],
        "PGCLIENTENCODING": "UTF8",
        "PGCONNECT_TIMEOUT": "10",
    })
    comando = [
        localizar_psql(), "--no-psqlrc", "--no-password",
        "--dbname=postgres", "--set=ON_ERROR_STOP=1",
        f"--set=banco={POSTGRES_CONFIG['dbname']}",
        "--file", str(PASTA_RAIZ / "0_criar_banco.sql"),
    ]
    subprocess.run(comando, env=ambiente, check=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as erro:
        print(f"Falha na criação do banco: {erro}", file=sys.stderr)
        sys.exit(1)
