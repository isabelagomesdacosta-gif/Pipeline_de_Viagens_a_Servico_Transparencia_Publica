"""Download, preservação dos arquivos e carga transacional da camada Raw."""

import csv
from datetime import datetime, timezone
import hashlib
import io
import itertools
import json
import logging
from pathlib import Path
import shutil
import tempfile
import time
import uuid
from zipfile import BadZipFile, ZipFile

from psycopg2 import sql
import requests

from banco import conectar
from config import (
    ARQUIVOS, CSV_ENCODING, CSV_SEPARADOR, DRIVE_FILE_ID,
    PASTA_DADOS, TAMANHO_BLOCO,
)
from mapeamento_raw import MAPEAMENTO_RAW


LOGGER = logging.getLogger(__name__)
CHAVE_CARGA_RAW = 20250106


class ErroExtracao(RuntimeError):
    """Falha da fonte ou da carga, com mensagem sem valores dos registros."""


class ResumoConteudo:
    """Reconcilia registros e duplicatas sem depender da ordem das linhas."""

    def __init__(self):
        self.registros = 0
        self.soma = 0

    def adicionar(self, linhas):
        for linha in linhas:
            texto = json.dumps(
                linha, ensure_ascii=False, separators=(",", ":"),
            )
            digest = hashlib.sha256(texto.encode("utf-8")).digest()
            self.soma += int.from_bytes(digest, "big")
            self.registros += 1

    def resultado(self):
        return {"registros": self.registros, "soma_sha256": hex(self.soma)}


def sha256_arquivo(caminho):
    with Path(caminho).open("rb") as arquivo:
        return hashlib.file_digest(arquivo, "sha256").hexdigest()


def validar_zip(caminho):
    """Exige exatamente os quatro CSVs, sem extrair caminhos do ZIP."""
    esperados = {item["csv"] for item in ARQUIVOS.values()}
    with ZipFile(caminho) as pacote:
        itens = pacote.infolist()
        if len(itens) != 4 or {i.filename for i in itens} != esperados:
            raise ErroExtracao("O ZIP deve conter exatamente os quatro CSVs.")
        if any(item.flag_bits & 1 for item in itens):
            raise ErroExtracao("O ZIP não pode exigir senha.")


def baixar_zip(destino, drive_id=DRIVE_FILE_ID, tentativas=3):
    """Baixa o arquivo público em streaming, com TLS e tentativas limitadas."""
    url = "https://drive.usercontent.google.com/download"
    parametros = {"id": drive_id, "export": "download", "confirm": "t"}
    for tentativa in range(1, tentativas + 1):
        try:
            with requests.get(
                url, params=parametros, stream=True, timeout=(15, 60),
            ) as resposta:
                resposta.raise_for_status()
                tipo = resposta.headers.get("Content-Type", "").lower()
                if "text/html" in tipo:
                    raise ErroExtracao(
                        "O Drive retornou uma página, não o ZIP público."
                    )
                with Path(destino).open("wb") as arquivo:
                    for bloco in resposta.iter_content(1024 * 1024):
                        if bloco:
                            arquivo.write(bloco)
            validar_zip(destino)
            return
        except (
            requests.RequestException, OSError, BadZipFile, ValueError,
            ErroExtracao,
        ):
            if tentativa == tentativas:
                raise ErroExtracao(
                    "Download não concluído após as tentativas previstas. "
                    "Confira a conexão e o acesso público ao arquivo no Drive."
                ) from None
            LOGGER.warning("Nova tentativa de download: %s", tentativa + 1)
            time.sleep(tentativa)


def preservar_copia(origem, destino, checksum):
    """Publica o arquivo completo e reutiliza cópias com o mesmo conteúdo."""
    if destino.exists():
        if sha256_arquivo(destino) != checksum:
            raise ErroExtracao("Arquivo preservado diverge do checksum.")
        return
    # A publicação por rename evita expor uma cópia parcialmente escrita.
    with tempfile.TemporaryDirectory(dir=destino.parent) as pasta:
        candidato = Path(pasta) / destino.name
        shutil.copyfile(origem, candidato)
        candidato.replace(destino)


def preservar_fonte(zip_local=None, pasta_dados=PASTA_DADOS):
    """Guarda ZIP e CSVs originais em uma pasta identificada pelo SHA-256."""
    pasta_dados = Path(pasta_dados).resolve()
    temporarios = pasta_dados / "temporarios"
    temporarios.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temporarios) as pasta:
        temporario = Path(pasta) / "fonte.zip"
        if zip_local is None:
            LOGGER.info("Baixando o ZIP público do Drive.")
            baixar_zip(temporario)
        else:
            LOGGER.info("Preparando o ZIP local informado.")
            shutil.copyfile(Path(zip_local).resolve(), temporario)
            validar_zip(temporario)
        checksum = sha256_arquivo(temporario)
        destino = pasta_dados / "raw" / checksum
        destino.mkdir(parents=True, exist_ok=True)
        zip_destino = destino / "fonte.zip"
        preservar_copia(temporario, zip_destino, checksum)

        arquivos = {}
        with ZipFile(temporario) as pacote:
            for tipo, item in ARQUIVOS.items():
                nome = item["csv"]
                # O destino usa apenas os nomes fixos do mapeamento.
                candidato = Path(pasta) / nome
                with pacote.open(nome) as origem:
                    with candidato.open("wb") as saida:
                        shutil.copyfileobj(origem, saida, length=1024 * 1024)
                digest = sha256_arquivo(candidato)
                csv_destino = destino / nome
                preservar_copia(candidato, csv_destino, digest)
                arquivos[tipo] = {
                    "arquivo": str(csv_destino.relative_to(pasta_dados)),
                    "sha256": digest, "bytes": csv_destino.stat().st_size,
                }
        return checksum, arquivos


def conferir_cabecalho(caminho, tipo):
    with Path(caminho).open(encoding=CSV_ENCODING, newline="") as arquivo:
        leitor = csv.reader(arquivo, delimiter=CSV_SEPARADOR, strict=True)
        cabecalho = next(leitor, None)
    esperado = [par[0] for par in MAPEAMENTO_RAW[tipo]]
    if cabecalho != esperado:
        raise ErroExtracao(f"Cabeçalho diferente do esperado em {tipo}.")


def conferir_estrutura(cursor):
    """Confere ordem, nomes e tipos das colunas antes do TRUNCATE."""
    for tipo, item in ARQUIVOS.items():
        cursor.execute(
            "SELECT column_name, data_type, character_maximum_length, "
            "is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s "
            "ORDER BY ordinal_position", (item["tabela_raw"],),
        )
        esperado = [
            (par[1], "character varying", None, "YES")
            for par in MAPEAMENTO_RAW[tipo]
        ]
        if cursor.fetchall() != esperado:
            raise ErroExtracao(f"Estrutura Raw incompatível em {tipo}.")


def carregar_tabela(cursor, caminho, tipo, tamanho_bloco):
    tabela = ARQUIVOS[tipo]["tabela_raw"]
    colunas = [par[1] for par in MAPEAMENTO_RAW[tipo]]
    comando = sql.SQL(
        "COPY public.{} ({}) FROM STDIN WITH "
        "(FORMAT CSV, DELIMITER ';', QUOTE '\"', ENCODING 'UTF8')"
    ).format(
        sql.Identifier(tabela),
        sql.SQL(", ").join(sql.Identifier(coluna) for coluna in colunas),
    ).as_string(cursor)
    resumo = ResumoConteudo()
    with Path(caminho).open(encoding=CSV_ENCODING, newline="") as arquivo:
        leitor = csv.reader(arquivo, delimiter=CSV_SEPARADOR, strict=True)
        next(leitor)
        while linhas := list(itertools.islice(leitor, tamanho_bloco)):
            for numero, linha in enumerate(linhas, resumo.registros + 1):
                invalida = len(linha) != len(colunas)
                if invalida or any("\x00" in valor for valor in linha):
                    raise ErroExtracao(
                        f"Registro {numero} inválido em {tipo}."
                    )
            with io.StringIO(newline="") as buffer:
                escritor = csv.writer(
                    buffer, delimiter=CSV_SEPARADOR, quoting=csv.QUOTE_ALL,
                    lineterminator="\n",
                )
                escritor.writerows(linhas)
                buffer.seek(0)
                cursor.copy_expert(comando, buffer)
            resumo.adicionar(linhas)
            LOGGER.info("%s: %s registros lidos.", tabela, resumo.registros)
    cursor.execute(
        sql.SQL("SELECT COUNT(*) FROM public.{}").format(
            sql.Identifier(tabela)
        )
    )
    if cursor.fetchone()[0] != resumo.registros:
        raise ErroExtracao(f"Contagem divergente em {tipo}.")
    return resumo.resultado()


def carregar_raw(arquivos, pasta_dados=PASTA_DADOS,
                 tamanho_bloco=TAMANHO_BLOCO, conexao=None):
    """Substitui as quatro Raw em uma transação e desfaz a carga se falhar."""
    if tamanho_bloco <= 0:
        raise ValueError("O tamanho do bloco deve ser positivo.")
    for tipo in ARQUIVOS:
        caminho = Path(pasta_dados) / arquivos[tipo]["arquivo"]
        if sha256_arquivo(caminho) != arquivos[tipo]["sha256"]:
            raise ErroExtracao(f"Checksum do CSV diferente em {tipo}.")
        conferir_cabecalho(caminho, tipo)
    propria = conexao is None
    conexao = conectar() if propria else conexao
    resultados = {}
    try:
        with conexao:
            with conexao.cursor() as cursor:
                cursor.execute("SET LOCAL lock_timeout = '10s'")
                cursor.execute(
                    "SELECT pg_try_advisory_xact_lock(%s)", (CHAVE_CARGA_RAW,)
                )
                if not cursor.fetchone()[0]:
                    raise ErroExtracao("Já existe uma carga Raw em execução.")
                conferir_estrutura(cursor)
                tabelas = sql.SQL(", ").join(
                    sql.Identifier("public", item["tabela_raw"])
                    for item in ARQUIVOS.values()
                )
                cursor.execute(sql.SQL("TRUNCATE TABLE {}").format(tabelas))
                for tipo in ARQUIVOS:
                    caminho = Path(pasta_dados) / arquivos[tipo]["arquivo"]
                    resultados[tipo] = carregar_tabela(
                        cursor, caminho, tipo, tamanho_bloco,
                    )
        return resultados
    finally:
        if propria:
            conexao.close()


def salvar_manifesto(caminho, manifesto):
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    temporario.replace(caminho)


def executar_pipeline(zip_local=None, pasta_dados=PASTA_DADOS,
                      tamanho_bloco=TAMANHO_BLOCO):
    agora = datetime.now(timezone.utc)
    identificador = agora.strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8]
    pasta_dados = Path(pasta_dados).resolve()
    pasta_execucao = pasta_dados / "execucoes" / identificador
    pasta_execucao.mkdir(parents=True, exist_ok=False)
    caminho = pasta_execucao / "manifesto.json"
    manifesto = {
        "execucao": identificador, "inicio_utc": agora.isoformat(),
        "status": "iniciada", "dados_confirmados": False,
        "origem": "drive" if zip_local is None else "zip_local",
        "drive_file_id": DRIVE_FILE_ID if zip_local is None else None,
        "tamanho_bloco": tamanho_bloco,
    }
    salvar_manifesto(caminho, manifesto)
    try:
        checksum, arquivos = preservar_fonte(zip_local, pasta_dados)
        manifesto.update({"zip_sha256": checksum, "arquivos": arquivos})
        salvar_manifesto(caminho, manifesto)
        resultados = carregar_raw(arquivos, pasta_dados, tamanho_bloco)
        manifesto.update({
            "status": "concluida", "dados_confirmados": True,
            "resultados": resultados,
            "fim_utc": datetime.now(timezone.utc).isoformat(),
        })
        salvar_manifesto(caminho, manifesto)
        LOGGER.info("Carga confirmada. Manifesto: %s", caminho)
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
