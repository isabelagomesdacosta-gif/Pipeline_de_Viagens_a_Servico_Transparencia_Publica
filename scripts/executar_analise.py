"""Executa o notebook no Python atual e exporta uma prévia HTML local."""

import asyncio
from pathlib import Path
import sys

from ipykernel.kernelspec import install
import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter


RAIZ = Path(__file__).resolve().parents[1]


def main():
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    # Registro dentro do ambiente virtual, sem mudar o kernel global.
    kernel = "transparencia-venv311"
    install(prefix=sys.prefix, kernel_name=kernel,
            display_name="Python (Transparência)")
    caminho = RAIZ / "3_analise.ipynb"
    notebook = nbformat.read(caminho, as_version=4)
    NotebookClient(
        notebook, timeout=600, kernel_name=kernel,
        resources={"metadata": {"path": str(RAIZ)}},
        allow_errors=False,
    ).execute()
    nbformat.validate(notebook)
    imagens = sum(
        "image/png" in saida.get("data", {})
        for celula in notebook.cells if celula.cell_type == "code"
        for saida in celula.get("outputs", [])
    )
    if imagens != 7:
        raise RuntimeError(f"Esperados sete gráficos; encontrados {imagens}.")
    nbformat.write(notebook, caminho)
    pasta = RAIZ / "output"
    pasta.mkdir(exist_ok=True)
    html, _ = HTMLExporter(template_name="lab").from_notebook_node(notebook)
    (pasta / "3_analise.html").write_text(html, encoding="utf-8")
    print("Notebook executado: 7 gráficos, sem erros de célula.")
    print("Prévia local: output/3_analise.html")


if __name__ == "__main__":
    main()
