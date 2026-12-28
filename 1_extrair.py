"""Etapa 2: download do ZIP, preservação da fonte e carga da camada Raw."""

import argparse
import logging
from pathlib import Path
import sys

from config import TAMANHO_BLOCO
from extracao import ErroExtracao, executar_pipeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--zip-local", type=Path,
        help="Reutiliza um ZIP local; por padrão, baixa do Drive.",
    )
    parser.add_argument(
        "--tamanho-bloco", type=int, default=TAMANHO_BLOCO,
        help="Quantidade de registros por bloco (padrão: 50000).",
    )
    argumentos = parser.parse_args()
    if argumentos.tamanho_bloco <= 0:
        parser.error("O tamanho do bloco deve ser positivo.")
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s: %(message)s",
    )
    try:
        executar_pipeline(
            argumentos.zip_local, tamanho_bloco=argumentos.tamanho_bloco,
        )
    except Exception as erro:
        mensagem = str(erro) if isinstance(erro, ErroExtracao) else (
            "A execução falhou. Confira fonte, conexão e manifesto local."
        )
        logging.error("%s (%s)", mensagem, type(erro).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
