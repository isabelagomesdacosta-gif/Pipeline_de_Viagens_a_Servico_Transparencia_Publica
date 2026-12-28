"""Consultas de negócio e leitura consistente dos resultados Silver/Gold."""

from decimal import Decimal, ROUND_HALF_UP

import pandas as pd

from banco import conectar
from conversoes import ROTULOS_ORGAO_DESCONHECIDO
from gold import validar_gold


ROTULOS_ORGAO_NAO_IDENTIFICADO = ROTULOS_ORGAO_DESCONHECIDO | {
    "sigiloso", "sigilosa", "inválido", "invalido",
}
UFS_VALIDAS = (
    "Acre", "Alagoas", "Amapá", "Amazonas", "Bahia", "Ceará",
    "Distrito Federal", "Espírito Santo", "Goiás", "Maranhão",
    "Mato Grosso", "Mato Grosso do Sul", "Minas Gerais", "Pará",
    "Paraíba", "Paraná", "Pernambuco", "Piauí", "Rio de Janeiro",
    "Rio Grande do Norte", "Rio Grande do Sul", "Rondônia", "Roraima",
    "Santa Catarina", "São Paulo", "Sergipe", "Tocantins",
)


CONSULTAS = {
    "orgaos": """
SELECT cod_orgao_superior, nome_orgao_superior,
       COUNT(*) AS qtd_viagens, COUNT(valor_total) AS viagens_com_custo,
       SUM(valor_total) AS custo_total
FROM public.silver_viagem
WHERE lower(nome_orgao_superior) <> ALL(%(desconhecidos)s)
GROUP BY cod_orgao_superior, nome_orgao_superior
ORDER BY custo_total DESC NULLS LAST,
         nome_orgao_superior, cod_orgao_superior NULLS LAST
LIMIT 5;
""",
    "duracao": """
SELECT id_viagem, nome_orgao_superior, data_inicio, data_fim,
       duracao_dias, valor_total
FROM public.silver_viagem
WHERE duracao_dias = (SELECT MAX(duracao_dias)
                     FROM public.silver_viagem)
ORDER BY id_viagem;
""",
    "pagamentos": """
SELECT tipo_pagamento, COUNT(*) AS qtd_pagamentos,
       COUNT(valor) AS pagamentos_com_valor,
       SUM(valor) AS valor_total, AVG(valor) AS valor_medio
FROM public.silver_pagamento
GROUP BY tipo_pagamento
ORDER BY valor_medio DESC NULLS LAST, tipo_pagamento;
""",
    "destinos": """
SELECT destino_cidade, destino_uf, qtd_viagens, viagens_com_custo,
       custo_medio_viagem
FROM public.gold_destinos_viagens
WHERE cidade_identificada AND viagens_com_custo > 0
ORDER BY custo_medio_viagem DESC NULLS LAST,
         destino_cidade, destino_uf NULLS LAST
LIMIT 3;
""",
    "transporte": """
SELECT COALESCE(meio_transporte, 'Não informado') AS meio_transporte,
       SUM(qtd_trechos)::bigint AS qtd_trechos
FROM public.gold_trechos_destino
GROUP BY meio_transporte
ORDER BY qtd_trechos DESC, meio_transporte;
""",
    "uf": """
SELECT destino_uf, SUM(qtd_trechos)::bigint AS qtd_trechos
FROM public.gold_trechos_destino
WHERE destino_uf = ANY(%(ufs_validas)s)
GROUP BY destino_uf
ORDER BY qtd_trechos DESC, destino_uf;
""",
    "pagadores": """
SELECT nome_orgao_pagador, SUM(qtd_pagamentos)::bigint AS qtd_pagamentos,
       SUM(pagamentos_com_valor)::bigint AS pagamentos_com_valor,
       SUM(valor_total) AS valor_total
FROM public.gold_pagamentos
WHERE orgao_identificado
GROUP BY nome_orgao_pagador
ORDER BY valor_total DESC NULLS LAST, nome_orgao_pagador
LIMIT 10;
""",
}


def numero_br(valor, casas=0):
    if valor is None or pd.isna(valor):
        return "Não informado"
    valor = Decimal(str(valor)).quantize(
        Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP
    )
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def moeda(valor):
    if valor is None or pd.isna(valor):
        return "Não informado"
    return "R$ " + numero_br(valor, 2)


def tabela_formatada(tabela):
    """Formata somente a exibição; mantém Decimal nas tabelas de cálculo."""
    saida = tabela.copy()
    for coluna in saida:
        if any(p in coluna for p in ("custo", "valor")) and coluna not in (
            "pagamentos_com_valor", "viagens_com_custo",
        ):
            saida[coluna] = saida[coluna].map(moeda)
        elif coluna in ("data_inicio", "data_fim"):
            saida[coluna] = saida[coluna].map(
                lambda d: d.strftime("%d/%m/%Y") if d else "Não informado"
            )
        elif coluna.startswith(("qtd_", "viagens_com", "pagamentos_com")):
            saida[coluna] = saida[coluna].map(numero_br)
    return saida.fillna("Não informado")


def coletar_analises(conexao=None):
    """Lê tudo em um snapshot e fecha a conexão antes de desenhar gráficos."""
    propria = conexao is None
    conexao = conectar() if propria else conexao
    parametros = {
        "desconhecidos": sorted(ROTULOS_ORGAO_NAO_IDENTIFICADO),
        "ufs_validas": list(UFS_VALIDAS),
    }
    try:
        with conexao:
            with conexao.cursor() as q:
                q.execute(
                    "SET TRANSACTION ISOLATION LEVEL "
                    "REPEATABLE READ, READ ONLY"
                )
                q.execute("SET LOCAL lock_timeout='10s'")
                q.execute(
                    "LOCK TABLE public.silver_viagem,public.silver_pagamento,"
                    "public.silver_passagem,public.silver_trecho,"
                    "public.gold_orgaos_viagens,public.gold_destinos_viagens,"
                    "public.gold_trechos_destino,public.gold_pagamentos "
                    "IN ACCESS SHARE MODE"
                )
                validar_gold(q)
                tabelas, consultas = {}, {}
                for nome, consulta in CONSULTAS.items():
                    q.execute(consulta, parametros)
                    consultas[nome] = q.mogrify(
                        consulta, parametros
                    ).decode(conexao.encoding).strip()
                    tabelas[nome] = pd.DataFrame.from_records(
                        q.fetchall(), columns=[c.name for c in q.description],
                        coerce_float=False,
                    )
                q.execute("""
SELECT COUNT(*) AS viagens, COUNT(valor_total) AS viagens_com_custo,
       SUM(valor_total) AS custo_total,
       MIN(data_inicio) AS inicio_minimo, MAX(data_fim) AS fim_maximo,
       COUNT(*) FILTER (WHERE valor_total < 0) AS saldos_negativos,
       COUNT(*) FILTER (WHERE duracao_dias IS NULL) AS duracoes_ausentes,
       COUNT(*) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM public.silver_trecho t
           WHERE t.id_viagem=v.id_viagem)) AS viagens_sem_trecho
FROM public.silver_viagem v;
""")
                qualidade = dict(zip(
                    [c.name for c in q.description], q.fetchone()
                ))
                q.execute("""
SELECT SUM(qtd_viagens), SUM(custo_total)
FROM public.gold_orgaos_viagens WHERE NOT orgao_identificado;
""")
                qualidade["orgaos_ausentes"], qualidade[
                    "custo_orgaos_ausentes"
                ] = q.fetchone()
                q.execute("""
SELECT COUNT(*), COUNT(*) FILTER (WHERE destino_uf IS NULL),
       COUNT(*) FILTER (WHERE meio_transporte IS NULL),
       COUNT(*) FILTER (WHERE destino_uf IS NOT NULL
                       AND destino_uf <> ALL(%(ufs_validas)s)),
       COUNT(*) FILTER (
           WHERE lower(meio_transporte) IN ('inválido','invalido'))
FROM public.silver_trecho;
""", parametros)
                (qualidade["trechos"], qualidade["uf_ausente"],
                 qualidade["modal_ausente"], qualidade["uf_nao_reconhecida"],
                 qualidade["modal_invalido"]) = q.fetchone()
                q.execute("""
SELECT SUM(qtd_pagamentos), SUM(valor_total),
       SUM(qtd_pagamentos) FILTER (WHERE NOT orgao_identificado),
       SUM(valor_total) FILTER (WHERE NOT orgao_identificado),
       SUM(qtd_pagamentos) FILTER (WHERE lower(nome_orgao_pagador)='sigiloso'),
       SUM(valor_total) FILTER (WHERE lower(nome_orgao_pagador)='sigiloso')
FROM public.gold_pagamentos;
""")
                (qualidade["pagamentos"], qualidade["valor_pagamentos"],
                 qualidade["pagadores_nao_identificados"], qualidade[
                     "valor_pagadores_nao_identificados"
                 ], qualidade["pagadores_sigilosos"], qualidade[
                     "valor_pagadores_sigilosos"
                 ]) = q.fetchone()
        return tabelas, consultas, qualidade
    finally:
        if propria:
            conexao.close()


def interpretar(nome, tabela, qualidade):
    """Conclusões calculadas dos resultados, sem fixar vencedores no código."""
    if tabela.empty:
        return "Não há observações suficientes para este ranking."
    r = tabela.iloc[0]
    if nome == "orgaos":
        percentual = r.custo_total / qualidade["custo_total"] * 100
        return (
            f"{r.nome_orgao_superior} lidera entre os órgãos identificados: "
            f"{moeda(r.custo_total)}, {numero_br(percentual, 2)}% do custo "
            f"líquido de todas as viagens, em {numero_br(r.qtd_viagens)} "
            "viagens. O valor absoluto também depende do volume de viagens; "
            "o ranking não demonstra desperdício ou irregularidade."
        )
    if nome == "duracao":
        detalhes = "; ".join(
            f"{x.id_viagem}: {moeda(x.valor_total)}"
            for x in tabela.itertuples()
        )
        return (
            f"A maior duração é {numero_br(r.duracao_dias)} dias decorridos. "
            f"Foram encontrados {len(tabela)} registro(s) no máximo: "
            f"{detalhes}. A duração é data_fim − data_inicio, sem somar um "
            "dia. As datas da fonte foram preservadas, inclusive as de 2026. "
            "Saldo líquido zero descreve o registro disponível; não comprova "
            "ausência de outros custos fora deste arquivo."
        )
    if nome == "pagamentos":
        return (
            f"{r.tipo_pagamento} apresenta a maior média: "
            f"{moeda(r.valor_medio)} por pagamento, com "
            f"{numero_br(r.pagamentos_com_valor)} valores observados. "
            "A média usa os registros restantes após a deduplicação exata "
            "da Silver; não representa o custo médio por viagem."
        )
    if nome == "destinos":
        return (
            f"{r.destino_cidade} ({r.destino_uf or 'UF não informada'}) "
            f"tem a maior média: {moeda(r.custo_medio_viagem)}, em "
            f"{numero_br(r.viagens_com_custo)} viagem(ns) com custo. "
            "Médias com poucas observações são sensíveis a viagens atípicas. "
            "Cada viagem entra uma vez por cidade/UF, mesmo com trechos "
            "repetidos. Seu custo completo pode aparecer em vários destinos: "
            "estas médias não medem gasto exclusivo na cidade e as somas "
            "associadas aos destinos não são aditivas."
        )
    if nome == "transporte":
        percentual = Decimal(int(r.qtd_trechos)) / qualidade["trechos"] * 100
        return (
            f"{r.meio_transporte} aparece em "
            f"{numero_br(r.qtd_trechos)} trechos "
            f"({numero_br(percentual, 2)}% de todos os trechos). "
            "A unidade de contagem é trecho, não passageiro ou viagem. "
            f"O rótulo original Inválido está preservado em "
            f"{numero_br(qualidade['modal_invalido'])} trechos e não "
            "representa um meio de transporte identificado."
        )
    if nome == "uf":
        percentual = Decimal(int(r.qtd_trechos)) / qualidade["trechos"] * 100
        return (
            f"{r.destino_uf} lidera entre as UFs informadas: "
            f"{numero_br(r.qtd_trechos)} trechos "
            f"({numero_br(percentual, 2)}% do total, incluindo os sem UF). "
            f"Outros {numero_br(qualidade['uf_ausente'])} trechos não têm "
            f"UF e {numero_br(qualidade['uf_nao_reconhecida'])} têm "
            "rótulo que não corresponde a uma das 27 UFs. "
            "Ausência de UF não permite afirmar que o destino "
            "seja internacional."
        )
    percentual = r.valor_total / qualidade["valor_pagamentos"] * 100
    return (
        f"{r.nome_orgao_pagador} lidera os pagamentos identificados, com "
        f"{moeda(r.valor_total)} ({numero_br(percentual, 2)}% de todos os "
        "pagamentos). Órgão pagador e órgão superior são dimensões distintas. "
        f"Há ainda {moeda(qualidade['valor_pagadores_sigilosos'])} sob o "
        "rótulo Sigiloso, que não identifica um órgão e pode combinar vários "
        "pagadores. Os pagamentos detalhados não devem ser somados ao custo "
        "das viagens."
    )
