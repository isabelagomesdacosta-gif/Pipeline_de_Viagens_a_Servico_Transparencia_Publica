"""Cria ou atualiza as quatro tabelas e views Gold, com reconciliação."""

import logging
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gold import construir_gold  # noqa: E402


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s: %(message)s"
    )
    try:
        construir_gold()
    except Exception:
        logging.error("Falha na Gold. Confira a Silver e o manifesto local.")
        sys.exit(1)
