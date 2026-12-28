"""Confere contagens, fórmulas, integridade e descartes da transformação."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sys

from psycopg2 import sql


RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from banco import conectar  # noqa: E402
from conversoes import ROTULOS_ORGAO_DESCONHECIDO  # noqa: E402
from esquema_silver import (  # noqa: E402
    CAMPOS_SILVER, FINANCEIROS, NAO_NEGATIVOS,
)


def verificar(manifesto_path, manifesto_raw=None):
    caminho = Path(manifesto_path)
    manifesto = json.loads(caminho.read_text(encoding="utf-8"))
    if not manifesto.get("dados_confirmados"):
        raise ValueError("A transformação ainda não foi confirmada.")
    origem = (
        json.loads(Path(manifesto_raw).read_text(encoding="utf-8"))
        if manifesto_raw else None
    )
    descartes = Counter()
    caminho_descartes = caminho.parent / "descartes.jsonl"
    with caminho_descartes.open(encoding="utf-8") as arquivo:
        for linha in arquivo:
            item = json.loads(linha)
            descartes[(item["tabela_raw"], item["motivo"])] += 1
    resultado = {
        "execucao": manifesto["execucao"], "status": "aprovado",
        "verificado_utc": datetime.now(timezone.utc).isoformat(),
        "tabelas": {},
    }
    c = conectar()
    try:
        c.set_session(isolation_level="REPEATABLE READ", readonly=True)
        with c.cursor() as q:
            for tipo, campos in CAMPOS_SILVER.items():
                esperado = manifesto["resultados"][tipo]
                q.execute(sql.SQL("SELECT COUNT(*) FROM public.{}").format(
                    sql.Identifier("raw_" + tipo)
                ))
                if q.fetchone()[0] != esperado["raw"]:
                    raise ValueError(f"A contagem Raw mudou em {tipo}.")
                q.execute(sql.SQL("SELECT COUNT(*) FROM public.{}").format(
                    sql.Identifier("silver_" + tipo)
                ))
                contagem = q.fetchone()[0]
                if contagem != esperado["inseridos"]:
                    raise ValueError(f"Contagem Silver divergente em {tipo}.")
                if esperado["raw"] != (
                    contagem + esperado["duplicatas"] + esperado["rejeitados"]
                ):
                    raise ValueError(f"Reconciliação incompleta em {tipo}.")
                if not esperado["conteudo_silver_confere"]:
                    raise ValueError(f"Conteúdo não conferido em {tipo}.")
                if origem and (
                    esperado["assinatura_raw"] != origem["resultados"][tipo]
                ):
                    raise ValueError(f"Raw diferente da extração: {tipo}.")
                for campo, formato, limite, _ in campos:
                    tipo_pg = (
                        f"character varying({limite})" if formato == "texto"
                        else f"numeric({limite},2)" if formato == "decimal"
                        else "date" if formato == "data" else "integer"
                    )
                    q.execute(
                        "SELECT format_type(a.atttypid,a.atttypmod) "
                        "FROM pg_attribute a JOIN pg_class t "
                        "ON t.oid=a.attrelid JOIN pg_namespace n "
                        "ON n.oid=t.relnamespace WHERE n.nspname='public' "
                        "AND t.relname=%s AND a.attname=%s",
                        ("silver_" + tipo, campo),
                    )
                    if q.fetchone() != (tipo_pg,):
                        raise ValueError(f"Tipo incorreto: {tipo}.{campo}.")
                if tipo != "viagem":
                    q.execute(sql.SQL(
                        "SELECT COUNT(*) FROM public.{} f LEFT JOIN "
                        "public.silver_viagem v ON v.id_viagem=f.id_viagem "
                        "WHERE v.id_viagem IS NULL"
                    ).format(sql.Identifier("silver_" + tipo)))
                    if q.fetchone()[0]:
                        raise ValueError(f"Referência órfã em {tipo}.")
                for campo in NAO_NEGATIVOS[tipo]:
                    q.execute(sql.SQL(
                        "SELECT COUNT(*) FROM public.{} WHERE {} < 0 OR "
                        "{}::text IN ('NaN','Infinity','-Infinity')"
                    ).format(
                        sql.Identifier("silver_" + tipo),
                        sql.Identifier(campo), sql.Identifier(campo),
                    ))
                    if q.fetchone()[0]:
                        raise ValueError(f"Valor inválido: {tipo}.{campo}.")
                for campo in FINANCEIROS[tipo]:
                    q.execute(sql.SQL(
                        "SELECT COALESCE(SUM({}),0) FROM public.{}"
                    ).format(sql.Identifier(campo),
                             sql.Identifier("silver_" + tipo)))
                    valores = esperado["valores"][campo]
                    if q.fetchone()[0] != Decimal(valores["silver"]):
                        raise ValueError(f"Soma financeira diferente: {tipo}.")
                    if Decimal(valores["antes_dos_descartes"]) != sum(
                        Decimal(valores[chave])
                        for chave in ("silver", "duplicatas", "rejeitados")
                    ):
                        raise ValueError(f"Impacto não reconciliado: {tipo}.")
                motivos = dict(esperado["descartes_por_motivo"])
                if esperado["rejeicoes_conversao"]:
                    motivos["conversao_ou_validacao"] = (
                        esperado["rejeicoes_conversao"]
                    )
                observados = {
                    motivo: n for (tabela, motivo), n in descartes.items()
                    if tabela == "raw_" + tipo
                }
                if motivos != observados:
                    raise ValueError(f"Descartes divergentes: {tipo}.")
                resultado["tabelas"]["silver_" + tipo] = {
                    "raw": esperado["raw"], "silver": contagem,
                    "duplicatas": esperado["duplicatas"],
                    "rejeitados": esperado["rejeitados"],
                    "conteudo_conferido_na_carga": True,
                }
                print(f"OK: silver_{tipo}: {contagem} registros")
            q.execute(
                "SELECT COUNT(*) FILTER(WHERE valor_total IS DISTINCT FROM "
                "valor_diarias+valor_passagens+valor_outros_gastos"
                "-valor_devolucao),"
                "COUNT(*) FILTER(WHERE duracao_dias IS DISTINCT FROM "
                "data_fim-data_inicio), COUNT(*) FILTER(WHERE duracao_dias<0) "
                "FROM public.silver_viagem"
            )
            if q.fetchone() != (0, 0, 0):
                raise ValueError("Fórmula ou cronologia inconsistente.")
            q.execute(
                "SELECT MIN(data_inicio),MAX(data_fim),MIN(duracao_dias),"
                "MAX(duracao_dias),COUNT(*) FILTER(WHERE valor_total IS NULL),"
                "COUNT(*) FILTER(WHERE duracao_dias IS NULL),"
                "COUNT(*) FILTER(WHERE valor_total<0) "
                "FROM public.silver_viagem"
            )
            valores = q.fetchone()
            resultado["viagem"] = dict(zip(
                ("data_inicio_min", "data_fim_max", "duracao_min",
                 "duracao_max",
                 "totais_nulos", "duracoes_nulas", "totais_negativos"),
                [v.isoformat() if hasattr(v, "isoformat") else v
                 for v in valores],
            ))
            q.execute(
                "SELECT COUNT(*) FROM public.silver_viagem "
                "WHERE lower(nome_orgao_superior)=ANY(%s)",
                (list(ROTULOS_ORGAO_DESCONHECIDO),),
            )
            desconhecidos = q.fetchone()[0]
            resultado["viagem"]["orgao_superior_desconhecido"] = desconhecidos
            esperado = manifesto["resultados"]["viagem"]
            if desconhecidos != esperado["orgao_superior_desconhecido"]:
                raise ValueError("Contagem de órgãos desconhecidos diferente.")
            q.execute(
                "SELECT COUNT(*) FROM (SELECT id_viagem,sequencia_trecho "
                "FROM public.silver_trecho WHERE sequencia_trecho IS NOT NULL "
                "GROUP BY 1,2 HAVING COUNT(*)>1) d"
            )
            if q.fetchone()[0]:
                raise ValueError("Chave natural de trecho repetida.")
    finally:
        c.rollback()
        c.close()
    resultado["raw_corresponde_a_extracao"] = origem is not None
    return resultado


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifesto", type=Path)
    p.add_argument("--manifesto-raw", type=Path)
    p.add_argument(
        "--saida", type=Path,
        default=RAIZ / ".local/verificacoes/resultado_silver.json",
    )
    args = p.parse_args()
    resultado = verificar(args.manifesto, args.manifesto_raw)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    print("Validação Silver aprovada. Relatório:", args.saida)


if __name__ == "__main__":
    main()
