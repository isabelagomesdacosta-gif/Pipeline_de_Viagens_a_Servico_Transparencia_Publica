"""Transformação auditável Raw → Silver, com publicação transacional."""

from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import uuid

from psycopg2 import sql

from banco import conectar
from config import ARQUIVOS, PASTA_DADOS, TAMANHO_BLOCO
from conversoes import ROTULOS_ORGAO_DESCONHECIDO, converter_registro
from esquema_silver import FINANCEIROS, colunas_silver
from extracao import CHAVE_CARGA_RAW, ResumoConteudo, salvar_manifesto
from mapeamento_raw import MAPEAMENTO_RAW


LOGGER = logging.getLogger(__name__)
DUPLICATAS = ("duplicata_exata", "duplicata_projecao")


class ErroTransformacao(RuntimeError):
    """Inconsistência que impede a publicação da Silver."""


def identificadores(nomes, alias=None):
    return sql.SQL(", ").join(
        sql.Identifier(alias, nome) if alias else sql.Identifier(nome)
        for nome in nomes
    )


def registrar_descarte(arquivo, tipo, ordem, ctid, original, motivo,
                      erros=None):
    valores = list(original.values())
    digest = hashlib.sha256(
        json.dumps(valores, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    registro = {
        "tabela_raw": ARQUIVOS[tipo]["tabela_raw"], "ordem_raw": ordem,
        "ctid_raw": ctid, "sha256_registro_raw": digest,
        "id_viagem": original.get("id_viagem"), "motivo": motivo,
        "erros": erros or [], "registro_raw": original,
    }
    arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")


def preparar_tabela(conexao, tipo, descartes, tamanho_bloco):
    """Converte em blocos, identifica cópias exatas e mantém a origem."""
    campos = colunas_silver(tipo)
    nomes_raw = [par[1] for par in MAPEAMENTO_RAW[tipo]]
    staging = "stg_" + tipo
    resumo = ResumoConteudo()
    motivos = Counter()
    invalidos = 0
    with conexao.cursor() as cursor:
        cursor.execute(sql.SQL(
            "CREATE TEMP TABLE {} ON COMMIT DROP AS "
            "SELECT {} FROM public.{} WITH NO DATA"
        ).format(
            sql.Identifier(staging), identificadores(campos),
            sql.Identifier("silver_" + tipo),
        ))
        cursor.execute(sql.SQL(
            "ALTER TABLE pg_temp.{} ADD COLUMN _ordem BIGINT, "
            "ADD COLUMN _ctid TEXT, ADD COLUMN _motivo TEXT"
        ).format(sql.Identifier(staging)))
    consulta = sql.SQL(
        "SELECT d._origem::text, {}, d._repetida FROM ("
        "SELECT r.ctid AS _origem, {}, ROW_NUMBER() OVER ("
        "PARTITION BY {} ORDER BY r.ctid) > 1 AS _repetida "
        "FROM public.{} r) d ORDER BY d._origem"
    ).format(
        identificadores(nomes_raw, "d"), identificadores(nomes_raw, "r"),
        identificadores(nomes_raw, "r"),
        sql.Identifier(ARQUIVOS[tipo]["tabela_raw"]),
    )
    with conexao.cursor(name="ler_raw_" + tipo) as leitura:
        leitura.execute(consulta)
        with conexao.cursor() as escrita:
            copia = sql.SQL(
                "COPY pg_temp.{} ({}) FROM STDIN WITH "
                "(FORMAT CSV, DELIMITER ';', ENCODING 'UTF8')"
            ).format(
                sql.Identifier(staging),
                identificadores(campos + ["_ordem", "_ctid", "_motivo"]),
            ).as_string(escrita)
            while bloco := leitura.fetchmany(tamanho_bloco):
                saida = []
                for item in bloco:
                    ctid, repetida = item[0], item[-1]
                    valores = item[1:-1]
                    resumo.adicionar([valores])
                    original = dict(zip(nomes_raw, valores))
                    convertido, erros = converter_registro(tipo, original)
                    if erros:
                        invalidos += 1
                        motivos.update(
                            erro["campo"] + ": " + erro["motivo"]
                            for erro in erros
                        )
                        registrar_descarte(
                            descartes, tipo, resumo.registros, ctid, original,
                            "conversao_ou_validacao", erros,
                        )
                        continue
                    saida.append(
                        [convertido[campo] for campo in campos]
                        + [resumo.registros, ctid,
                           "duplicata_exata" if repetida else None]
                    )
                if saida:
                    with io.StringIO(newline="") as buffer:
                        csv.writer(
                            buffer, delimiter=";", lineterminator="\n",
                        ).writerows(saida)
                        buffer.seek(0)
                        escrita.copy_expert(copia, buffer)
                LOGGER.info(
                    "%s: %s registros preparados.", tipo, resumo.registros,
                )
    return {
        "raw": resumo.registros, "assinatura_raw": resumo.resultado(),
        "rejeicoes_conversao": invalidos,
        "motivos_conversao": dict(motivos),
    }


def classificar_chave(cursor, tipo, chaves, condicao=""):
    """Rejeita chaves conflitantes e une projeções idênticas da mesma chave."""
    staging = sql.Identifier("stg_" + tipo)
    campos = identificadores(colunas_silver(tipo))
    chave = identificadores(chaves)
    iguais = sql.SQL(" AND ").join(
        sql.SQL("s.{} = g.{}").format(sql.Identifier(c), sql.Identifier(c))
        for c in chaves
    )
    filtro = sql.SQL("_motivo IS NULL" + condicao)
    cursor.execute(sql.SQL(
        "UPDATE pg_temp.{} s SET _motivo='conflito_chave_natural' "
        "FROM (SELECT {} FROM pg_temp.{} WHERE {} GROUP BY {} "
        "HAVING COUNT(DISTINCT ROW({}))>1) g "
        "WHERE s._motivo IS NULL AND {}"
    ).format(staging, chave, staging, filtro, chave, campos, iguais))
    cursor.execute(sql.SQL(
        "UPDATE pg_temp.{} s SET _motivo='duplicata_projecao' "
        "FROM (SELECT _ordem,ROW_NUMBER() OVER (PARTITION BY {} "
        "ORDER BY _ordem) AS n FROM pg_temp.{} WHERE {}) d "
        "WHERE s._ordem=d._ordem AND d.n>1"
    ).format(staging, chave, staging, filtro))


def classificar_referencias(cursor, tipo):
    cursor.execute(sql.SQL(
        "UPDATE pg_temp.{} s SET _motivo='viagem_ausente_ou_rejeitada' "
        "WHERE s._motivo IS NULL AND NOT EXISTS ("
        "SELECT 1 FROM pg_temp.stg_viagem v "
        "WHERE v._motivo IS NULL AND v.id_viagem=s.id_viagem)"
    ).format(sql.Identifier("stg_" + tipo)))


def resumir_staging(cursor, tipo, resumo):
    tabela = sql.Identifier("stg_" + tipo)
    cursor.execute(sql.SQL(
        "SELECT _motivo, COUNT(*) FROM pg_temp.{} GROUP BY _motivo"
    ).format(tabela))
    contagens = dict(cursor.fetchall())
    resumo["inseridos"] = contagens.pop(None, 0)
    resumo["descartes_por_motivo"] = contagens
    resumo["duplicatas"] = sum(contagens.get(m, 0) for m in DUPLICATAS)
    resumo["rejeitados"] = (
        resumo["rejeicoes_conversao"]
        + sum(n for motivo, n in contagens.items() if motivo not in DUPLICATAS)
    )
    if tipo == "viagem":
        cursor.execute(
            "SELECT COUNT(*) FROM pg_temp.stg_viagem "
            "WHERE _motivo IS NULL AND lower(nome_orgao_superior)=ANY(%s)",
            (list(ROTULOS_ORGAO_DESCONHECIDO),),
        )
        resumo["orgao_superior_desconhecido"] = cursor.fetchone()[0]
    if resumo["raw"] != sum(
        resumo[k] for k in ("inseridos", "duplicatas", "rejeitados")
    ):
        raise ErroTransformacao(f"Contagem não reconciliada em {tipo}.")
    resumo["valores"] = {}
    for campo in FINANCEIROS[tipo]:
        coluna = sql.Identifier(campo)
        cursor.execute(sql.SQL(
            "SELECT COALESCE(SUM({}),0), "
            "COALESCE(SUM({}) FILTER(WHERE _motivo IS NULL),0), "
            "COALESCE(SUM({}) FILTER(WHERE _motivo IN "
            "('duplicata_exata','duplicata_projecao')),0), "
            "COALESCE(SUM({}) FILTER(WHERE _motivo IS NOT NULL AND "
            "_motivo NOT IN ('duplicata_exata','duplicata_projecao')),0), "
            "COUNT(*) FILTER(WHERE _motivo IS NULL AND {} IS NULL) "
            "FROM pg_temp.{}"
        ).format(coluna, coluna, coluna, coluna, coluna, tabela))
        antes, aceitos, duplicatas, rejeitados, nulos = cursor.fetchone()
        resumo["valores"][campo] = {
            "antes_dos_descartes": str(antes), "silver": str(aceitos),
            "duplicatas": str(duplicatas), "rejeitados": str(rejeitados),
            "nulos_aceitos": nulos,
        }


def exportar_descartes(conexao, tipo, descartes, tamanho_bloco):
    campos = [p[1] for p in MAPEAMENTO_RAW[tipo]]
    with conexao.cursor(name="descartes_" + tipo) as cursor:
        cursor.execute(sql.SQL(
            "SELECT s._ordem,s._ctid,s._motivo,{} FROM pg_temp.{} s "
            "JOIN public.{} r ON r.ctid=s._ctid::tid "
            "WHERE s._motivo IS NOT NULL ORDER BY s._ordem"
        ).format(
            identificadores(campos, "r"), sql.Identifier("stg_" + tipo),
            sql.Identifier(ARQUIVOS[tipo]["tabela_raw"]),
        ))
        while linhas := cursor.fetchmany(tamanho_bloco):
            for ordem, ctid, motivo, *valores in linhas:
                registrar_descarte(
                    descartes, tipo, ordem, ctid,
                    dict(zip(campos, valores)), motivo,
                )


def publicar_tabela(cursor, tipo, resumo):
    campos = identificadores(colunas_silver(tipo))
    staging = sql.Identifier("stg_" + tipo)
    silver = sql.Identifier("silver_" + tipo)
    cursor.execute(sql.SQL(
        "INSERT INTO public.{} ({}) SELECT {} FROM pg_temp.{} "
        "WHERE _motivo IS NULL ORDER BY _ordem"
    ).format(silver, campos, campos, staging))
    if cursor.rowcount != resumo["inseridos"]:
        raise ErroTransformacao(f"Contagem de inserção divergente em {tipo}.")
    cursor.execute(sql.SQL(
        "SELECT COUNT(*) FROM public.{}"
    ).format(silver))
    if cursor.fetchone()[0] != resumo["inseridos"]:
        raise ErroTransformacao(f"Contagem Silver divergente em {tipo}.")
    # EXCEPT ALL mantém a multiplicidade das linhas. Com contagens iguais,
    # a ausência de diferenças confirma todos os campos de carga.
    cursor.execute(sql.SQL(
        "SELECT EXISTS (SELECT {} FROM pg_temp.{} WHERE _motivo IS NULL "
        "EXCEPT ALL SELECT {} FROM public.{})"
    ).format(campos, staging, campos, silver))
    if cursor.fetchone()[0]:
        raise ErroTransformacao(f"Conteúdo Silver divergente em {tipo}.")
    resumo["conteudo_silver_confere"] = True


def transformar_silver(descartes, tamanho_bloco=TAMANHO_BLOCO, conexao=None):
    if tamanho_bloco <= 0:
        raise ValueError("O tamanho do bloco deve ser positivo.")
    propria = conexao is None
    conexao = conectar() if propria else conexao
    resultados = {}
    try:
        with conexao:
            with conexao.cursor() as cursor:
                cursor.execute("SET LOCAL lock_timeout='10s'")
                cursor.execute("SET LOCAL work_mem='64MB'")
                cursor.execute(
                    "SELECT pg_try_advisory_xact_lock(%s)", (CHAVE_CARGA_RAW,)
                )
                if not cursor.fetchone()[0]:
                    raise ErroTransformacao("Outra etapa está usando a Raw.")
                tabelas_raw = identificadores(
                    [item["tabela_raw"] for item in ARQUIVOS.values()],
                    "public",
                )
                cursor.execute(sql.SQL("LOCK TABLE {} IN SHARE MODE").format(
                    tabelas_raw
                ))
            for tipo in ARQUIVOS:
                resultados[tipo] = preparar_tabela(
                    conexao, tipo, descartes, tamanho_bloco,
                )
                with conexao.cursor() as cursor:
                    if tipo == "viagem":
                        classificar_chave(cursor, tipo, ["id_viagem"])
                    else:
                        classificar_referencias(cursor, tipo)
                        if tipo == "trecho":
                            classificar_chave(
                                cursor, tipo,
                                ["id_viagem", "sequencia_trecho"],
                                " AND sequencia_trecho IS NOT NULL",
                            )
                    resumir_staging(cursor, tipo, resultados[tipo])
                exportar_descartes(conexao, tipo, descartes, tamanho_bloco)
            if (
                sum(r["raw"] for r in resultados.values()) > 0
                and resultados["viagem"]["inseridos"] == 0
            ):
                raise ErroTransformacao("Nenhuma viagem válida para publicar.")
            descartes.flush()
            try:
                descritor = descartes.fileno()
            except (AttributeError, io.UnsupportedOperation):
                pass
            else:
                os.fsync(descritor)
            with conexao.cursor() as cursor:
                tabelas = identificadores(
                    ["silver_" + tipo for tipo in ARQUIVOS], "public"
                )
                cursor.execute(sql.SQL(
                    "TRUNCATE TABLE {} RESTART IDENTITY"
                ).format(tabelas))
                for tipo in ARQUIVOS:
                    publicar_tabela(cursor, tipo, resultados[tipo])
        return resultados
    finally:
        if propria:
            conexao.close()


def executar_transformacao(tamanho_bloco=TAMANHO_BLOCO,
                          pasta_dados=PASTA_DADOS):
    agora = datetime.now(timezone.utc)
    id_execucao = agora.strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8]
    pasta = Path(pasta_dados) / "silver" / id_execucao
    pasta.mkdir(parents=True, exist_ok=False)
    caminho = pasta / "manifesto.json"
    manifesto = {
        "execucao": id_execucao, "inicio_utc": agora.isoformat(),
        "status": "iniciada", "dados_confirmados": False,
        "tamanho_bloco": tamanho_bloco,
        "criterio_duplicatas": "todos os campos originais da Raw",
        "formula_total": "diarias + passagens + outros - devolucao",
        "formula_duracao": "data_fim - data_inicio; mesmo dia = 0",
        "orgao_superior_desconhecido": "preservar rotulo original e sinalizar",
    }
    salvar_manifesto(caminho, manifesto)
    try:
        with (pasta / "descartes.jsonl").open("w", encoding="utf-8") as saida:
            resultados = transformar_silver(saida, tamanho_bloco)
            manifesto.update({
                "dados_confirmados": True, "resultados": resultados,
            })
        manifesto.update({
            "status": "concluida", "resultados": resultados,
            "fim_utc": datetime.now(timezone.utc).isoformat(),
        })
        salvar_manifesto(caminho, manifesto)
        LOGGER.info("Silver confirmada. Manifesto: %s", caminho)
        return caminho
    except Exception as erro:
        manifesto.update({
            "status": "falha", "erro_tipo": type(erro).__name__,
            "fim_utc": datetime.now(timezone.utc).isoformat(),
        })
        try:
            salvar_manifesto(caminho, manifesto)
        except OSError:
            LOGGER.error("Não foi possível atualizar o manifesto local.")
        raise
