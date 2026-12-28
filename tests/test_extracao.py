"""Testes da preservação dos CSVs, das falhas e da carga atômica Raw."""

from collections import Counter
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import uuid
from zipfile import ZipFile

import psycopg2
from psycopg2 import sql
import requests

from config import ARQUIVOS, POSTGRES_CONFIG
from extracao import (
    CHAVE_CARGA_RAW, ErroExtracao, ResumoConteudo, baixar_zip,
    carregar_raw, executar_pipeline, preservar_fonte, sha256_arquivo,
)
from mapeamento_raw import MAPEAMENTO_RAW


RAIZ = Path(__file__).resolve().parents[1]


def criar_zip(pasta, versao="A"):
    destino = Path(pasta) / f"fonte_{versao}.zip"
    registros = {}
    with ZipFile(destino, "w") as pacote:
        for tipo, item in ARQUIVOS.items():
            campos = [par[0] for par in MAPEAMENTO_RAW[tipo]]
            linha = [f"{versao}-{i}" for i in range(len(campos))]
            linha[:4] = ["000001", "", "NULL", "\\N"]
            linha[-1] = '  Ação; "aspas"\r\nnova linha  '
            outra = linha.copy()
            outra[0] = "000002"
            outra[-1] = "31/01/2025; 1.272,97; " + versao
            registros[tipo] = [linha, outra, linha]
            buffer = io.StringIO(newline="")
            escritor = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
            escritor.writerow(campos)
            escritor.writerows(registros[tipo])
            pacote.writestr(item["csv"], buffer.getvalue().encode("latin-1"))
    return destino, registros


class TestesFonte(unittest.TestCase):
    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.pasta = Path(self.temporario.name)
        self.zip, self.registros = criar_zip(self.pasta)

    def tearDown(self):
        self.temporario.cleanup()

    def test_preserva_bytes_e_reutiliza_historico(self):
        pasta_dados = self.pasta / "dados"
        checksum, arquivos = preservar_fonte(self.zip, pasta_dados)
        self.assertEqual(checksum, sha256_arquivo(self.zip))
        with ZipFile(self.zip) as pacote:
            for tipo, item in ARQUIVOS.items():
                caminho = pasta_dados / arquivos[tipo]["arquivo"]
                self.assertEqual(
                    caminho.read_bytes(), pacote.read(item["csv"]),
                )
        repetido, _ = preservar_fonte(self.zip, pasta_dados)
        self.assertEqual(checksum, repetido)
        self.assertEqual(len(list((pasta_dados / "raw").iterdir())), 1)

    def test_zip_incompleto_rejeitado(self):
        outro = self.pasta / "incompleto.zip"
        with ZipFile(outro, "w") as pacote:
            pacote.writestr("../2025_Viagem.csv", "invalido")
        with self.assertRaises(ErroExtracao):
            preservar_fonte(outro, self.pasta / "dados")

    def test_csv_preservado_adulterado_rejeitado(self):
        pasta_dados = self.pasta / "dados"
        _, arquivos = preservar_fonte(self.zip, pasta_dados)
        (pasta_dados / arquivos["viagem"]["arquivo"]).write_bytes(b"alterado")
        with self.assertRaises(ErroExtracao):
            preservar_fonte(self.zip, pasta_dados)

    def test_download_tenta_novamente_e_preserva_zip(self):
        resposta = MagicMock()
        resposta.__enter__.return_value = resposta
        resposta.headers = {"Content-Type": "application/octet-stream"}
        resposta.iter_content.return_value = [self.zip.read_bytes()]
        destino = self.pasta / "download.zip"
        with patch("extracao.requests.get") as get:
            get.side_effect = [
                requests.Timeout(), requests.Timeout(), resposta,
            ]
            with patch("extracao.time.sleep"):
                baixar_zip(destino)
        self.assertEqual(get.call_count, 3)
        self.assertEqual(destino.read_bytes(), self.zip.read_bytes())

    def test_falha_download_nao_inicia_carga(self):
        pasta_dados = self.pasta / "dados"
        with patch("extracao.baixar_zip", side_effect=ErroExtracao("falha")):
            with patch("extracao.carregar_raw") as carga:
                with self.assertRaises(ErroExtracao):
                    executar_pipeline(pasta_dados=pasta_dados)
                carga.assert_not_called()
        manifesto = next((pasta_dados / "execucoes").glob("*/manifesto.json"))
        info = json.loads(manifesto.read_text(encoding="utf-8"))
        self.assertEqual(info["status"], "falha")
        self.assertFalse(info["dados_confirmados"])

    def test_pagina_html_rejeitada(self):
        resposta = MagicMock()
        resposta.__enter__.return_value = resposta
        resposta.headers = {"Content-Type": "text/html"}
        with patch("extracao.requests.get", return_value=resposta):
            with self.assertRaises(ErroExtracao):
                baixar_zip(self.pasta / "pagina.zip", tentativas=1)

    def test_resumo_considera_duplicatas_sem_depender_de_ordem(self):
        a, b, c = ResumoConteudo(), ResumoConteudo(), ResumoConteudo()
        a.adicionar([["001", ""], ["002", "NULL"], ["001", ""]])
        b.adicionar([["001", ""], ["001", ""], ["002", "NULL"]])
        c.adicionar([["001", ""], ["002", "NULL"]])
        self.assertEqual(a.resultado(), b.resultado())
        self.assertNotEqual(a.resultado(), c.resultado())


@unittest.skipUnless(
    os.environ.get("TESTAR_POSTGRES") == "1",
    "Defina TESTAR_POSTGRES=1 para criar um banco temporário de teste.",
)
class TestesCargaPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.banco = "validacao_raw_" + uuid.uuid4().hex[:12]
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
        assert cls.banco.startswith("validacao_raw_")
        conexao = psycopg2.connect(**{**POSTGRES_CONFIG, "dbname": "postgres"})
        try:
            conexao.autocommit = True
            with conexao.cursor() as cursor:
                cursor.execute(
                    sql.SQL("DROP DATABASE {}").format(
                        sql.Identifier(cls.banco)
                    )
                )
        finally:
            conexao.close()

    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.pasta = Path(self.temporario.name)
        self.zip, self.registros = criar_zip(self.pasta)
        _, self.arquivos = preservar_fonte(self.zip, self.pasta / "dados")
        self.conexao = psycopg2.connect(
            **{**POSTGRES_CONFIG, "dbname": self.banco}
        )
        with self.conexao, self.conexao.cursor() as cursor:
            cursor.execute(
                "TRUNCATE raw_viagem, raw_pagamento, raw_passagem, raw_trecho"
            )

    def tearDown(self):
        self.conexao.close()
        self.temporario.cleanup()

    def carregar(self):
        return carregar_raw(
            self.arquivos, self.pasta / "dados", 2, self.conexao,
        )

    def conferir_registros(self):
        with self.conexao.cursor() as cursor:
            for tipo, item in ARQUIVOS.items():
                cursor.execute(
                    sql.SQL("SELECT * FROM public.{}").format(
                        sql.Identifier(item["tabela_raw"])
                    )
                )
                self.assertEqual(
                    Counter(cursor.fetchall()),
                    Counter(tuple(linha) for linha in self.registros[tipo]),
                )

    def test_carga_fiel_e_reexecucao_sem_duplicar(self):
        primeiro = self.carregar()
        self.conferir_registros()
        self.assertEqual(primeiro, self.carregar())
        self.conferir_registros()
        self.assertTrue(all(r["registros"] == 3 for r in primeiro.values()))

    def test_falha_em_arquivo_posterior_desfaz_truncate_e_lotes(self):
        self.carregar()
        with tempfile.TemporaryDirectory() as pasta:
            novo_zip, _ = criar_zip(pasta, "B")
            _, novos = preservar_fonte(novo_zip, Path(pasta) / "dados")
            caminho = Path(pasta) / "dados" / novos["passagem"]["arquivo"]
            with caminho.open("a", encoding="latin-1", newline="") as arquivo:
                arquivo.write("registro;incompleto\r\n")
            novos["passagem"]["sha256"] = sha256_arquivo(caminho)
            with self.assertRaises(ErroExtracao):
                carregar_raw(novos, Path(pasta) / "dados", 2, self.conexao)
        self.conferir_registros()

    def test_cabecalho_incorreto_preserva_carga_anterior(self):
        self.carregar()
        caminho = self.pasta / "dados" / self.arquivos["trecho"]["arquivo"]
        conteudo = caminho.read_bytes().replace(
            b"Identificador do processo de viagem ", b"Identificador errado", 1
        )
        caminho.write_bytes(conteudo)
        self.arquivos["trecho"]["sha256"] = sha256_arquivo(caminho)
        with self.assertRaises(ErroExtracao):
            self.carregar()
        self.conferir_registros()

    def test_duas_cargas_concorrentes_sao_bloqueadas(self):
        self.carregar()
        outra = psycopg2.connect(**{**POSTGRES_CONFIG, "dbname": self.banco})
        try:
            with outra.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(%s)", (CHAVE_CARGA_RAW,)
                )
            with self.assertRaises(ErroExtracao):
                self.carregar()
        finally:
            outra.rollback()
            outra.close()
        self.conferir_registros()

    def test_carga_raw_preserva_silver(self):
        with self.conexao, self.conexao.cursor() as cursor:
            cursor.execute(
                "INSERT INTO silver_viagem (id_viagem,nome_orgao_superior) "
                "VALUES ('fixture', 'Orgao ficticio')"
            )
        self.carregar()
        with self.conexao.cursor() as cursor:
            cursor.execute(
                "SELECT nome_orgao_superior FROM silver_viagem "
                "WHERE id_viagem='fixture'"
            )
            self.assertEqual(cursor.fetchone(), ("Orgao ficticio",))


if __name__ == "__main__":
    unittest.main()
