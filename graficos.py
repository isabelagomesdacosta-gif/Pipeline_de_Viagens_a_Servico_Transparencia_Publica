"""Gráficos das sete perguntas, com unidades e rótulos explícitos."""

from pathlib import Path
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

from analises import moeda, numero_br  # noqa: E402


COR = "#147d92"
DESTAQUE = "#153b58"
CONFIGURACAO = {
    "orgaos": ("01_orgaos_custo.png", "Órgãos superiores com maior custo",
               "nome_orgao_superior", "custo_total", "Custo líquido (R$)",
               "Órgão superior", True),
    "pagamentos": ("03_tipo_pagamento.png", "Valor médio por pagamento",
                   "tipo_pagamento", "valor_medio", "Média (R$ / pagamento)",
                   "Tipo de pagamento", True),
    "destinos": ("04_destinos_custo_medio.png",
                 "Destinos com maior custo médio das viagens associadas",
                 "destino_cidade", "custo_medio_viagem",
                 "Custo completo médio (R$ / viagem associada)",
                 "Cidade / UF de destino", True),
    "transporte": ("05_transporte_trechos.png",
                   "Uso dos meios de transporte nos trechos",
                   "meio_transporte", "qtd_trechos", "Quantidade de trechos",
                   "Meio de transporte", False),
    "uf": ("06_uf_destino.png", "Trechos por UF de destino informada",
           "destino_uf", "qtd_trechos", "Quantidade de trechos",
           "UF de destino", False),
    "pagadores": ("07_orgao_pagador.png", "Órgãos com maior valor pago",
                  "nome_orgao_pagador", "valor_total", "Pagamentos (R$)",
                  "Órgão pagador", True),
}


def _compacto(valor, _pos=None):
    if abs(valor) >= 1_000_000:
        return numero_br(valor / 1_000_000, 1) + " mi"
    if abs(valor) >= 1000:
        return numero_br(valor / 1000, 1) + " mil"
    return numero_br(valor)


def _estilo(eixo):
    eixo.spines[["top", "right", "left"]].set_visible(False)
    eixo.grid(axis="x", color="#dce4ea", linewidth=0.7)
    eixo.set_axisbelow(True)
    eixo.xaxis.set_major_formatter(FuncFormatter(_compacto))


def criar_grafico(nome, tabela, pasta="docs/graficos"):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    with plt.rc_context({"font.size": 10, "axes.titleweight": "bold",
                         "figure.facecolor": "#f7fafc",
                         "axes.facecolor": "#f7fafc"}):
        if nome == "duracao":
            caminho = pasta / "02_viagem_duracao.png"
            fig, eixos = plt.subplots(
                1, 2, figsize=(13, max(4, len(tabela) * 0.5 + 2)),
                layout="constrained",
            )
            for eixo, coluna, titulo, unidade in (
                (eixos[0], "duracao_dias", "Maior duração", "Dias decorridos"),
                (eixos[1], "valor_total", "Custo da mesma viagem",
                 "Custo líquido (R$)"),
            ):
                valores = [float(v) if v is not None else 0
                           for v in tabela[coluna]]
                barras = eixo.barh(tabela.id_viagem, valores, color=COR,
                                   label=unidade)
                eixo.bar_label(barras, labels=[
                    "Não informado" if v is None else
                    moeda(v) if coluna == "valor_total" else numero_br(v)
                    for v in tabela[coluna]
                ], padding=5)
                eixo.set(title=titulo, xlabel=unidade, ylabel="ID da viagem")
                eixo.margins(x=0.3)
                eixo.legend(loc="lower right")
                _estilo(eixo)
                if valores and all(v == 0 for v in valores):
                    eixo.set_xlim(0, 1)
                    eixo.set_xticks([0])
                    eixo.text(
                        0.5, 0.65, "Saldo líquido registrado igual a zero",
                        transform=eixo.transAxes, ha="center", color=DESTAQUE,
                    )
            fig.suptitle(
                "Viagem(ns) de maior duração e respectivo custo", fontsize=16
            )
        else:
            arquivo, titulo, rotulo, metrica, unidade, ylabel, dinheiro = (
                CONFIGURACAO[nome]
            )
            caminho = pasta / arquivo
            fig, eixo = plt.subplots(
                figsize=(14, max(4.5, len(tabela) * 0.58 + 2)),
                layout="constrained",
            )
            labels = []
            for _, r in tabela.iterrows():
                texto = str(r[rotulo])
                if nome == "transporte" and texto.casefold() == "inválido":
                    texto += " (rótulo da fonte)"
                if nome == "destinos":
                    texto += (f" / {r.destino_uf or 'UF não informada'}"
                              f" · n={numero_br(r.viagens_com_custo)}")
                labels.append(textwrap.fill(texto, 43))
            valores = [float(v) if v is not None else 0
                       for v in tabela[metrica]]
            barras = eixo.barh(
                range(len(tabela)), valores,
                color=[DESTAQUE] + [COR] * max(0, len(tabela) - 1),
                label="Média por pagamento" if nome == "pagamentos" else
                "Custo médio das viagens associadas" if nome == "destinos"
                else "Custo líquido" if nome == "orgaos" else
                "Valor pago" if nome == "pagadores" else "Trechos",
            )
            eixo.set_yticks(range(len(tabela)), labels)
            eixo.invert_yaxis()
            eixo.bar_label(barras, labels=[
                moeda(v) if dinheiro else numero_br(v) for v in tabela[metrica]
            ], padding=6, fontsize=9)
            eixo.set(title=titulo, xlabel=unidade, ylabel=ylabel)
            eixo.margins(x=0.3, y=0.12)
            eixo.legend(loc="lower right")
            _estilo(eixo)
            if not dinheiro:
                eixo.xaxis.set_major_locator(MaxNLocator(integer=True))
            fig.suptitle(
                "Viagens a serviço · arquivo do professor · 2025", fontsize=11
            )
        fig.savefig(caminho, dpi=150, facecolor=fig.get_facecolor())
        plt.close(fig)
    return caminho
