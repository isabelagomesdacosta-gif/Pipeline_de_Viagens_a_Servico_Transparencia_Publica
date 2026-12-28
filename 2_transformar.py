"""Etapa 3: limpeza, tipagem, deduplicação e publicação da camada Silver."""

import argparse
import logging
import sys

from config import TAMANHO_BLOCO
from transformacao import ErroTransformacao, executar_transformacao


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tamanho-bloco", type=int, default=TAMANHO_BLOCO)
    argumentos = parser.parse_args()
    if argumentos.tamanho_bloco <= 0:
        parser.error("O tamanho do bloco deve ser positivo.")
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s: %(message)s",
    )
    try:
        executar_transformacao(argumentos.tamanho_bloco)
    except Exception as erro:
        mensagem = str(erro) if isinstance(erro, ErroTransformacao) else (
            "Falha na transformação. Confira a conexão e o manifesto local."
        )
        logging.error("%s (%s)", mensagem, type(erro).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
