"""Testes de conversão, deduplicação, rejeições e atomicidade da Silver."""

from datetime import date
from decimal import Decimal
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid

import psycopg2
from psycopg2 import sql

from config import POSTGRES_CONFIG
from conversoes import (
    converter_data, converter_decimal, converter_inteiro, converter_registro,
)
from mapeamento_raw import MAPEAMENTO_RAW
from transformacao import ErroTransformacao, transformar_silver
import transformacao


RAIZ = Path(__file__).resolve().parents[1]


def registro(tipo, **ajustes):
    base = {campo: "" for _, campo in MAPEAMENTO_RAW[tipo]}
    base.update({"id_viagem": "V1", "num_proposta": "000001"})
    if tipo == "viagem":
        base.update({
            "situacao": "Realizada", "viagem_urgente": "NÃO",
            "cod_orgao_superior": "001", "nome_orgao_superior": " Órgão ",
            "nome_viajante": "Pessoa fictícia", "data_inicio": "01/01/2025",
            "data_fim": "03/01/2025", "destinos": "Brasília",
            "valor_diarias": "1.272,97", "valor_passagens": "100,03",
            "valor_devolucao": "10,00", "valor_outros_gastos": "20,00",
        })
    elif tipo == "pagamento":
        base.update({"tipo_pagamento": " Diárias ", "valor": "0,10"})
    elif tipo == "passagem":
        base.update({
            "meio_transporte": "Aéreo", "pais_origem_ida": "Brasil",
            "pais_destino_ida": "Brasil", "valor_passagem": "10,00",
            "taxa_servico": "1,00",
        })
    else:
        base.update({
            "sequencia_trecho": "01", "origem_data": "01/01/2025",
            "destino_data": "02/01/2025", "numero_diarias": "0,50",
        })
    base.update(ajustes)
    return base


class TestesConversoes(unittest.TestCase):
    def test_decimal_brasileiro_exato(self):
        for texto in ("1.272,97", "1272,9700", " 1272,97 "):
            self.assertEqual(converter_decimal(texto), Decimal("1272.97"))
        self.assertEqual(converter_decimal("0,10"), Decimal("0.10"))

    def test_decimal_rejeita_formatos_ambiguos_e_arredondamento(self):
        for texto in ("1.23", "1,234", "NaN", "Infinity", "1e3", "R$ 1,00"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                converter_decimal(texto)

    def test_decimal_limite_e_tipo(self):
        for valor in ("100.000.000,00", 1.23):
            with self.assertRaises(ValueError):
                converter_decimal(valor)
        self.assertEqual(
            converter_decimal("99.999.999,99"), Decimal("99999999.99")
        )

    def test_data_valida_e_bissexto(self):
        self.assertEqual(converter_data("29/02/2024"), date(2024, 2, 29))

    def test_data_invalida_e_formato(self):
        for valor in ("29/02/2025", "31/02/2025", "2025-01-01", "1/1/2025"):
            with self.assertRaises(ValueError):
                converter_data(valor)

    def test_ausentes_permanecem_nulos(self):
        for valor in (None, "", "  ", "Sem informação", "N/A"):
            self.assertIsNone(converter_decimal(valor))
            self.assertIsNone(converter_data(valor))

    def test_inteiro_sem_arredondamento(self):
        self.assertEqual(converter_inteiro("01"), 1)
        for valor in ("1,0", "1.0", "2147483648"):
            with self.assertRaises(ValueError):
                converter_inteiro(valor)

    def test_calculos_e_preservacao_do_original(self):
        original = registro("viagem")
        copia = original.copy()
        convertido, erros = converter_registro("viagem", original)
        self.assertFalse(erros)
        self.assertEqual(convertido["valor_total"], Decimal("1383.00"))
        self.assertEqual(convertido["duracao_dias"], 2)
        self.assertEqual(convertido["num_proposta"], "000001")
        self.assertEqual(convertido["nome_orgao_superior"], "Órgão")
        self.assertIsNone(convertido["cargo"])
        self.assertEqual(original, copia)

    def test_mesmo_dia_tem_duracao_zero(self):
        convertido, _ = converter_registro(
            "viagem", registro("viagem", data_fim="01/01/2025")
        )
        self.assertEqual(convertido["duracao_dias"], 0)

    def test_calculo_incompleto_nao_inventa_zero(self):
        convertido, _ = converter_registro(
            "viagem", registro("viagem", valor_outros_gastos="", data_fim="")
        )
        self.assertIsNone(convertido["valor_total"])
        self.assertIsNone(convertido["duracao_dias"])

    def test_rejeita_datas_invertidas_e_obrigatorios(self):
        for ajuste in (
            {"data_fim": "31/12/2024"}, {"nome_orgao_superior": ""},
            {"id_viagem": "x" * 21}, {"cargo": "x" * 256},
        ):
            convertido, erros = converter_registro(
                "viagem", registro("viagem", **ajuste)
            )
            self.assertIsNone(convertido)
            self.assertTrue(erros)

    def test_nao_negativos_das_constraints(self):
        for tipo, campo in (
            ("viagem", "valor_diarias"), ("pagamento", "valor"),
            ("passagem", "valor_passagem"), ("passagem", "taxa_servico"),
            ("trecho", "numero_diarias"),
        ):
            convertido, erros = converter_registro(
                tipo, registro(tipo, **{campo: "-1,00"})
            )
            self.assertIsNone(convertido)
            self.assertTrue(erros)

    def test_rotulo_original_de_orgao_desconhecido_e_preservado(self):
        convertido, erros = converter_registro(
            "viagem", registro("viagem", nome_orgao_superior="Sem informação")
        )
        self.assertFalse(erros)
        self.assertEqual(convertido["nome_orgao_superior"], "Sem informação")


@unittest.skipUnless(
    os.environ.get("TESTAR_POSTGRES") == "1", "PostgreSQL opt-in",
)
class TestesSilverPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.banco = "validacao_silver_" + uuid.uuid4().hex[:12]
        ambiente = os.environ.copy()
        ambiente.update({
            "POSTGRES_HOST": POSTGRES_CONFIG["host"],
            "POSTGRES_PORT": str(POSTGRES_CONFIG["port"]),
            "POSTGRES_USER": POSTGRES_CONFIG["user"],
            "POSTGRES_PASSWORD": POSTGRES_CONFIG["password"],
            "POSTGRES_DATABASE": cls.banco,
        })
        subprocess.run(
            [sys.executable, str(RAIZ / "scripts/criar_banco.py")],
            env=ambiente, check=True, capture_output=True, timeout=60,
        )

    @classmethod
    def tearDownClass(cls):
        assert cls.banco.startswith("validacao_silver_")
        c = psycopg2.connect(**{**POSTGRES_CONFIG, "dbname": "postgres"})
        try:
            c.autocommit = True
            with c.cursor() as q:
                q.execute(sql.SQL("DROP DATABASE {}").format(
                    sql.Identifier(cls.banco)
                ))
        finally:
            c.close()

    def setUp(self):
        self.c = psycopg2.connect(**{**POSTGRES_CONFIG, "dbname": self.banco})
        with self.c, self.c.cursor() as q:
            q.execute(
                "TRUNCATE raw_viagem,raw_pagamento,raw_passagem,raw_trecho,"
                "silver_viagem,silver_pagamento,silver_passagem,silver_trecho "
                "RESTART IDENTITY"
            )
        for tipo in MAPEAMENTO_RAW:
            self.adicionar(tipo, registro(tipo))

    def tearDown(self):
        self.c.close()

    def adicionar(self, tipo, dados):
        campos = [par[1] for par in MAPEAMENTO_RAW[tipo]]
        with self.c, self.c.cursor() as q:
            q.execute(sql.SQL("INSERT INTO public.{} ({}) VALUES ({})").format(
                sql.Identifier("raw_" + tipo),
                sql.SQL(",").join(map(sql.Identifier, campos)),
                sql.SQL(",").join(sql.Placeholder() for _ in campos),
            ), [dados[campo] for campo in campos])

    def executar(self):
        saida = io.StringIO()
        resultado = transformar_silver(saida, 2, self.c)
        descartes = [
            json.loads(linha) for linha in saida.getvalue().splitlines()
        ]
        return resultado, descartes

    def conteudo(self):
        resultado = {}
        with self.c.cursor() as q:
            for tipo in MAPEAMENTO_RAW:
                q.execute(sql.SQL("SELECT * FROM public.{} ORDER BY 1").format(
                    sql.Identifier("silver_" + tipo)
                ))
                resultado[tipo] = q.fetchall()
        self.c.commit()
        return resultado

    def test_carga_tipagem_deduplicacao_e_impacto(self):
        self.adicionar("pagamento", registro("pagamento"))
        self.adicionar("pagamento", registro("pagamento"))
        self.adicionar("passagem", registro("passagem"))
        r, descartes = self.executar()
        self.assertEqual(r["pagamento"]["duplicatas"], 2)
        self.assertEqual(r["passagem"]["duplicatas"], 1)
        self.assertEqual(len(descartes), 3)
        self.assertEqual(
            Decimal(r["pagamento"]["valores"]["valor"]["duplicatas"]),
            Decimal("0.20"),
        )
        with self.c.cursor() as q:
            q.execute("SELECT data_inicio,valor_total,duracao_dias,cargo "
                      "FROM silver_viagem")
            self.assertEqual(q.fetchone(), (date(2025, 1, 1),
                                           Decimal("1383.00"), 2, None))
            q.execute("SELECT data_emissao FROM silver_passagem")
            self.assertIsNone(q.fetchone()[0])
            q.execute("SELECT COUNT(*) FROM raw_pagamento")
            self.assertEqual(q.fetchone()[0], 3)

    def test_reexecucao_preserva_conteudo_e_ids(self):
        self.executar()
        antes = self.conteudo()
        self.executar()
        self.assertEqual(antes, self.conteudo())

    def test_orgao_desconhecido_preserva_viagem_e_referencias(self):
        with self.c, self.c.cursor() as q:
            q.execute(
                "UPDATE raw_viagem SET nome_orgao_superior=%s",
                ("Sem informação",),
            )
        r, descartes = self.executar()
        self.assertEqual(r["viagem"]["orgao_superior_desconhecido"], 1)
        self.assertFalse(descartes)
        self.assertTrue(all(item["inseridos"] == 1 for item in r.values()))

    def test_diferencas_em_campos_raw_nao_usados_sao_preservadas(self):
        self.adicionar(
            "pagamento", registro("pagamento", cod_ug_pagadora="99"),
        )
        self.adicionar("passagem", registro("passagem", hora_emissao="10:00"))
        r, _ = self.executar()
        self.assertEqual(r["pagamento"]["inseridos"], 2)
        self.assertEqual(r["passagem"]["inseridos"], 2)

    def test_viagem_conflitante_rejeita_todas_e_referencias(self):
        self.adicionar("viagem", registro("viagem", valor_diarias="5,00"))
        self.adicionar("viagem", registro("viagem", id_viagem="V2"))
        r, _ = self.executar()
        self.assertEqual(r["viagem"]["inseridos"], 1)
        self.assertEqual(r["viagem"]["rejeitados"], 2)
        self.assertEqual(r["pagamento"]["rejeitados"], 1)

    def test_mesma_viagem_com_projecao_identica_e_unificada(self):
        self.adicionar("viagem", registro("viagem", descricao_funcao="Outra"))
        r, _ = self.executar()
        self.assertEqual(r["viagem"]["inseridos"], 1)
        self.assertEqual(r["viagem"]["descartes_por_motivo"],
                         {"duplicata_projecao": 1})

    def test_trechos_conflitantes_e_orfaos_sao_rejeitados(self):
        self.adicionar("trecho", registro("trecho", destino_cidade="Outra"))
        self.adicionar("pagamento", registro("pagamento", id_viagem="AUSENTE"))
        r, _ = self.executar()
        self.assertEqual(r["trecho"]["inseridos"], 0)
        self.assertEqual(r["trecho"]["rejeitados"], 2)
        self.assertEqual(r["pagamento"]["rejeitados"], 1)

    def test_conversao_invalida_fica_no_arquivo_de_descartes(self):
        self.adicionar("pagamento", registro("pagamento", valor="-1,00"))
        r, descartes = self.executar()
        self.assertEqual(r["pagamento"]["rejeicoes_conversao"], 1)
        self.assertEqual(descartes[0]["registro_raw"]["valor"], "-1,00")
        self.assertEqual(r["pagamento"]["inseridos"], 1)

    def test_falha_apos_truncate_desfaz_publicacao_e_ids(self):
        self.executar()
        antes = self.conteudo()
        with self.c, self.c.cursor() as q:
            q.execute("UPDATE raw_viagem SET valor_diarias='1,00'")
        original = transformacao.publicar_tabela

        def falhar(cursor, tipo, resumo):
            if tipo == "passagem":
                raise RuntimeError("falha simulada depois de duas tabelas")
            return original(cursor, tipo, resumo)

        with patch("transformacao.publicar_tabela", side_effect=falhar):
            with self.assertRaises(RuntimeError):
                self.executar()
        self.assertEqual(antes, self.conteudo())

    def test_sem_viagem_valida_nao_apaga_silver_anterior(self):
        self.executar()
        antes = self.conteudo()
        with self.c, self.c.cursor() as q:
            q.execute("UPDATE raw_viagem SET data_fim='31/12/2024'")
        with self.assertRaises(ErroTransformacao):
            self.executar()
        self.assertEqual(antes, self.conteudo())


if __name__ == "__main__":
    unittest.main()
