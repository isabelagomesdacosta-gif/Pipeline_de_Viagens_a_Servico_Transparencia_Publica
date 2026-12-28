"""Construção e reconciliação da camada Gold no PostgreSQL."""

from datetime import datetime, timezone
import logging
from pathlib import Path
import uuid

from psycopg2 import sql

from banco import conectar
from config import ARQUIVOS, PASTA_DADOS, PASTA_RAIZ
from extracao import CHAVE_CARGA_RAW, salvar_manifesto


LOGGER = logging.getLogger(__name__)
TABELAS_GOLD = (
    "gold_orgaos_viagens", "gold_destinos_viagens",
    "gold_trechos_destino", "gold_pagamentos",
)


class ErroGold(RuntimeError):
    """Inconsistência entre a Silver e as agregações Gold."""


def snapshot_silver(cursor):
    resultado = {}
    for tipo in ARQUIVOS:
        cursor.execute(sql.SQL("SELECT COUNT(*) FROM public.{}").format(
            sql.Identifier("silver_" + tipo)
        ))
        resultado[tipo] = cursor.fetchone()[0]
    cursor.execute(
        "SELECT SUM(valor_total) FROM public.silver_viagem"
    )
    resultado["custo_total_viagens"] = str(cursor.fetchone()[0])
    cursor.execute("SELECT SUM(valor) FROM public.silver_pagamento")
    resultado["valor_pagamentos"] = str(cursor.fetchone()[0])
    return resultado


def validar_gold(cursor):
    """Compara tabelas/views e reconcilia medidas na granularidade correta."""
    contagens = {}
    for tabela in TABELAS_GOLD:
        cursor.execute(sql.SQL(
            "SELECT EXISTS ((SELECT * FROM public.{} EXCEPT ALL "
            "SELECT * FROM public.{}) UNION ALL (SELECT * FROM public.{} "
            "EXCEPT ALL SELECT * FROM public.{}))"
        ).format(
            sql.Identifier(tabela), sql.Identifier("vw_" + tabela),
            sql.Identifier("vw_" + tabela), sql.Identifier(tabela),
        ))
        if cursor.fetchone()[0]:
            raise ErroGold(f"Tabela e VIEW divergentes: {tabela}.")
        cursor.execute(sql.SQL("SELECT COUNT(*) FROM public.{}").format(
            sql.Identifier(tabela)
        ))
        contagens[tabela] = cursor.fetchone()[0]

    # As medidas por órgão têm partições disjuntas. Os filhos foram
    # pré-agregados por viagem, evitando o produto entre relações 1:N.
    cursor.execute(
        "SELECT COALESCE(SUM(qtd_viagens),0),"
        "COALESCE(SUM(custo_total),0),"
        "COALESCE(SUM(qtd_pagamentos),0),COALESCE(SUM(valor_pagamentos),0),"
        "COALESCE(SUM(qtd_passagens),0),"
        "COALESCE(SUM(valor_passagens_detalhadas),0),"
        "COALESCE(SUM(taxas_servico),0),COALESCE(SUM(qtd_trechos),0) "
        "FROM public.gold_orgaos_viagens"
    )
    observado = cursor.fetchone()
    cursor.execute(
        "SELECT (SELECT COUNT(*) FROM public.silver_viagem),"
        "(SELECT COALESCE(SUM(valor_total),0) FROM public.silver_viagem),"
        "(SELECT COUNT(*) FROM public.silver_pagamento),"
        "(SELECT COALESCE(SUM(valor),0) FROM public.silver_pagamento),"
        "(SELECT COUNT(*) FROM public.silver_passagem),"
        "(SELECT COALESCE(SUM(valor_passagem),0) FROM public.silver_passagem),"
        "(SELECT COALESCE(SUM(taxa_servico),0) FROM public.silver_passagem),"
        "(SELECT COUNT(*) FROM public.silver_trecho)"
    )
    if observado != cursor.fetchone():
        raise ErroGold("As medidas por órgão não reconciliam com a Silver.")

    cursor.execute(
        "SELECT COALESCE(SUM(qtd_trechos),0) FROM public.gold_trechos_destino"
    )
    trechos = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM public.silver_trecho")
    if trechos != cursor.fetchone()[0]:
        raise ErroGold("Contagem de trechos divergente.")

    cursor.execute(
        "SELECT COALESCE(SUM(qtd_pagamentos),0),"
        "COALESCE(SUM(pagamentos_com_valor),0),"
        "COALESCE(SUM(valor_total),0) FROM public.gold_pagamentos"
    )
    pagamentos = cursor.fetchone()
    cursor.execute(
        "SELECT COUNT(*),COUNT(valor),COALESCE(SUM(valor),0) "
        "FROM public.silver_pagamento"
    )
    if pagamentos != cursor.fetchone():
        raise ErroGold("Contagens ou valores de pagamento divergentes.")

    # Uma viagem pode participar de vários destinos. A reconciliação usa
    # os pares distintos viagem/destino, e não soma custos como se fossem
    # despesas exclusivas de cada cidade.
    cursor.execute(
        "SELECT COALESCE(SUM(qtd_viagens),0),"
        "COALESCE(SUM(soma_custo_viagens_associadas),0) "
        "FROM public.gold_destinos_viagens"
    )
    destinos = cursor.fetchone()
    cursor.execute(
        "WITH d AS (SELECT DISTINCT id_viagem,destino_cidade,destino_uf "
        "FROM public.silver_trecho) "
        "SELECT COUNT(*),COALESCE(SUM(v.valor_total),0) FROM d "
        "JOIN public.silver_viagem v ON v.id_viagem=d.id_viagem"
    )
    if destinos != cursor.fetchone():
        raise ErroGold("Associações de viagens com destinos divergentes.")

    cursor.execute(
        "WITH g AS (SELECT tipo_pagamento,"
        "ROUND(SUM(valor_total)/NULLIF(SUM(pagamentos_com_valor),0),10) media "
        "FROM public.gold_pagamentos GROUP BY 1), "
        "s AS (SELECT tipo_pagamento,ROUND(AVG(valor),10) media "
        "FROM public.silver_pagamento GROUP BY 1) "
        "SELECT EXISTS ((SELECT * FROM g EXCEPT ALL SELECT * FROM s) "
        "UNION ALL (SELECT * FROM s EXCEPT ALL SELECT * FROM g))"
    )
    if cursor.fetchone()[0]:
        raise ErroGold("Média ponderada de pagamentos inconsistente.")
    return contagens


def construir_gold(conexao=None, pasta_dados=PASTA_DADOS):
    agora = datetime.now(timezone.utc)
    identificador = agora.strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8]
    pasta = Path(pasta_dados) / "gold" / identificador
    pasta.mkdir(parents=True, exist_ok=False)
    caminho = pasta / "manifesto.json"
    manifesto = {
        "execucao": identificador, "inicio_utc": agora.isoformat(),
        "status": "iniciada", "dados_confirmados": False,
    }
    salvar_manifesto(caminho, manifesto)
    propria = conexao is None
    conexao = conectar() if propria else conexao
    try:
        with conexao:
            with conexao.cursor() as cursor:
                cursor.execute("SET LOCAL lock_timeout='10s'")
                cursor.execute("SET LOCAL work_mem='64MB'")
                cursor.execute(
                    "SELECT pg_try_advisory_xact_lock(%s)", (CHAVE_CARGA_RAW,)
                )
                if not cursor.fetchone()[0]:
                    raise ErroGold("Outra etapa do pipeline está em execução.")
                tabelas = sql.SQL(",").join(
                    sql.Identifier("public", "silver_" + tipo)
                    for tipo in ARQUIVOS
                )
                cursor.execute(sql.SQL("LOCK TABLE {} IN SHARE MODE").format(
                    tabelas
                ))
                antes = snapshot_silver(cursor)
                if antes["viagem"] == 0:
                    raise ErroGold("A Silver está vazia; execute a etapa 3.")
                cursor.execute(
                    (PASTA_RAIZ / "sql/3_criar_gold.sql").read_text(
                        encoding="utf-8"
                    )
                )
                contagens = validar_gold(cursor)
                if antes != snapshot_silver(cursor):
                    raise ErroGold("A construção alterou a Silver.")
        manifesto.update({
            "status": "concluida", "dados_confirmados": True,
            "silver": antes, "gold": contagens,
            "fim_utc": datetime.now(timezone.utc).isoformat(),
        })
        salvar_manifesto(caminho, manifesto)
        LOGGER.info("Gold conferida. Manifesto: %s", caminho)
        return caminho
    except Exception as erro:
        manifesto.update({
            "status": "falha", "erro_tipo": type(erro).__name__,
            "fim_utc": datetime.now(timezone.utc).isoformat(),
        })
        try:
            salvar_manifesto(caminho, manifesto)
        except OSError:
            LOGGER.error("Não foi possível atualizar o manifesto Gold.")
        raise
    finally:
        if propria:
            conexao.close()
