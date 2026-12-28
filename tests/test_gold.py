"""Integração Gold: cardinalidade, médias, cobertura e transações."""

from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

import psycopg2
from psycopg2 import sql

from analises import coletar_analises
from config import POSTGRES_CONFIG
from gold import ErroGold, TABELAS_GOLD, construir_gold


RAIZ = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    os.environ.get("TESTAR_POSTGRES") == "1", "PostgreSQL opt-in",
)
class TestesGoldPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.banco = "validacao_gold_" + uuid.uuid4().hex[:12]
        ambiente = os.environ.copy()
        ambiente["POSTGRES_DATABASE"] = cls.banco
        subprocess.run(
            [sys.executable, str(RAIZ / "scripts/criar_banco.py")],
            env=ambiente, check=True, capture_output=True, timeout=60,
        )

    @classmethod
    def tearDownClass(cls):
        assert cls.banco.startswith("validacao_gold_")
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
        self.pasta = tempfile.TemporaryDirectory(prefix="teste_gold_")
        with self.c, self.c.cursor() as q:
            q.execute("""
TRUNCATE silver_viagem,silver_pagamento,silver_passagem,silver_trecho
RESTART IDENTITY;
INSERT INTO silver_viagem
    (id_viagem,cod_orgao_superior,nome_orgao_superior,data_inicio,
     data_fim,valor_total,duracao_dias)
VALUES ('V1','A','Órgão A','2025-01-01','2025-01-03',1000,2),
       ('V2','B','Órgão B','2025-01-01','2025-01-02',500,1),
       ('V3',NULL,'Sem informação','2025-01-01','2025-01-06',50,5),
       ('V4','A','Órgão A','2025-01-01','2025-01-06',2001,5);
INSERT INTO silver_pagamento
    (id_viagem,nome_orgao_pagador,tipo_pagamento,valor)
VALUES ('V1','Pagador A','Diárias',100),
       ('V1','Pagador A','Diárias',300),
       ('V2','Pagador B','Diárias',1000),
       ('V3',NULL,'Reembolso',10);
INSERT INTO silver_passagem (id_viagem,valor_passagem,taxa_servico)
VALUES ('V1',50,1),('V1',70,2);
INSERT INTO silver_trecho
    (id_viagem,sequencia_trecho,destino_cidade,destino_uf,meio_transporte)
VALUES ('V1',1,'Cidade A','AA','Aéreo'),
       ('V1',2,'Cidade A','AA','Aéreo'),
       ('V1',3,'Cidade B','BB','Rodoviário'),
       ('V3',1,'Cidade C',NULL,'Aéreo');
""")

    def tearDown(self):
        self.c.close()
        self.pasta.cleanup()

    def construir(self):
        return construir_gold(self.c, self.pasta.name)

    def conteudo(self, tabelas):
        resultado = {}
        with self.c, self.c.cursor() as q:
            for tabela in tabelas:
                q.execute(
                    sql.SQL("SELECT * FROM public.{} ORDER BY 1,2").format(
                        sql.Identifier(tabela)
                    )
                )
                resultado[tabela] = q.fetchall()
        return resultado

    def test_totais_sem_produto_entre_filhos_e_fontes_preservadas(self):
        fontes = ["silver_" + t for t in (
            "viagem", "pagamento", "passagem", "trecho"
        )] + ["raw_" + t for t in (
            "viagem", "pagamento", "passagem", "trecho"
        )]
        antes = self.conteudo(fontes)
        manifesto = json.loads(self.construir().read_text(encoding="utf-8"))
        self.assertTrue(manifesto["dados_confirmados"])
        self.assertEqual(antes, self.conteudo(fontes))
        with self.c, self.c.cursor() as q:
            q.execute("""
SELECT SUM(custo_total),SUM(valor_pagamentos),
       SUM(valor_passagens_detalhadas),SUM(taxas_servico),SUM(qtd_trechos)
FROM gold_orgaos_viagens
""")
            self.assertEqual(q.fetchone(), (Decimal("3551"), Decimal("1410"),
                                           Decimal("120"), Decimal("3"), 4))

    def test_destinos_distintos_cobertura_e_custo_nao_aditivo(self):
        self.construir()
        tabelas, _, qualidade = coletar_analises(self.c)
        self.assertEqual(qualidade["viagens_sem_trecho"], 2)
        self.assertEqual(list(tabelas["destinos"].qtd_viagens), [1, 1, 1])
        with self.c, self.c.cursor() as q:
            q.execute("SELECT SUM(soma_custo_viagens_associadas) "
                      "FROM gold_destinos_viagens")
            self.assertEqual(q.fetchone()[0], Decimal("2050"))

    def test_media_usa_pagamentos_e_preserva_decimal(self):
        self.construir()
        tabelas, _, _ = coletar_analises(self.c)
        media = tabelas["pagamentos"].iloc[0].valor_medio
        self.assertIsInstance(media, Decimal)
        self.assertEqual(media.quantize(Decimal("0.01")), Decimal("466.67"))

    def test_empates_e_categorias_ausentes(self):
        self.construir()
        tabelas, _, qualidade = coletar_analises(self.c)
        self.assertEqual(list(tabelas["duracao"].id_viagem), ["V3", "V4"])
        self.assertNotIn("Sem informação", list(
            tabelas["orgaos"].nome_orgao_superior
        ))
        self.assertEqual(qualidade["orgaos_ausentes"], 1)
        self.assertEqual(qualidade["uf_ausente"], 1)
        self.assertEqual(qualidade["pagadores_nao_identificados"], 1)
        self.assertTrue(tabelas["uf"].empty)

    def test_sigilo_e_uf_invalida_nao_identificam_entidades(self):
        with self.c, self.c.cursor() as q:
            q.execute("""
INSERT INTO silver_pagamento
    (id_viagem,nome_orgao_pagador,tipo_pagamento,valor)
VALUES ('V4','Sigiloso','Diárias',10000);
UPDATE silver_viagem SET nome_orgao_superior='Sigiloso'
WHERE id_viagem='V4';
UPDATE silver_trecho SET destino_uf='São Paulo'
WHERE id_viagem='V1' AND sequencia_trecho=1;
UPDATE silver_trecho SET destino_uf='Inválido'
WHERE id_viagem='V1' AND sequencia_trecho=3;
""")
        self.construir()
        tabelas, _, qualidade = coletar_analises(self.c)
        self.assertNotIn("Sigiloso", list(
            tabelas["orgaos"].nome_orgao_superior
        ))
        self.assertEqual(tabelas["pagadores"].iloc[0].nome_orgao_pagador,
                         "Pagador B")
        self.assertEqual(qualidade["pagadores_nao_identificados"], 2)
        self.assertEqual(qualidade["valor_pagadores_sigilosos"],
                         Decimal("10000"))
        self.assertEqual(list(tabelas["uf"].destino_uf), ["São Paulo"])
        self.assertEqual(qualidade["uf_nao_reconhecida"], 2)

    def test_view_atualiza_e_tabela_exige_nova_execucao(self):
        self.construir()
        with self.c, self.c.cursor() as q:
            q.execute("UPDATE silver_viagem SET valor_total=1100 "
                      "WHERE id_viagem='V1'")
            q.execute("SELECT SUM(custo_total) FROM vw_gold_orgaos_viagens")
            self.assertEqual(q.fetchone()[0], Decimal("3651"))
            q.execute("SELECT SUM(custo_total) FROM gold_orgaos_viagens")
            self.assertEqual(q.fetchone()[0], Decimal("3551"))
        with self.assertRaises(ErroGold):
            coletar_analises(self.c)
        self.construir()
        coletar_analises(self.c)
        antes = self.conteudo(TABELAS_GOLD)
        self.construir()
        self.assertEqual(antes, self.conteudo(TABELAS_GOLD))

    def test_falha_reverte_toda_gold(self):
        self.construir()
        antes = self.conteudo(TABELAS_GOLD)
        with self.c, self.c.cursor() as q:
            q.execute("UPDATE silver_viagem SET valor_total=999 "
                      "WHERE id_viagem='V1'")
        with patch("gold.validar_gold", side_effect=ErroGold("Falha")):
            with self.assertRaises(ErroGold):
                self.construir()
        self.assertEqual(antes, self.conteudo(TABELAS_GOLD))

    def test_silver_vazia_impede_publicar_gold_vazia(self):
        self.construir()
        antes = self.conteudo(TABELAS_GOLD)
        with self.c, self.c.cursor() as q:
            q.execute("TRUNCATE silver_viagem,silver_pagamento,"
                      "silver_passagem,silver_trecho")
        with self.assertRaises(ErroGold):
            self.construir()
        self.assertEqual(antes, self.conteudo(TABELAS_GOLD))


if __name__ == "__main__":
    unittest.main()
