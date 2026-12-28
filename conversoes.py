"""Conversões explícitas e validação dos campos Raw para a camada Silver."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from esquema_silver import CALCULADOS, CAMPOS_SILVER, NAO_NEGATIVOS


_AUSENTES = {
    "", "sem informação", "sem informacao", "não informado", "nao informado",
    "não informada", "nao informada", "n/a", "null",
}
_VALOR = re.compile(r"^[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?$")
_DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_INTEIRO = re.compile(r"^[+-]?\d+$")
_CENTAVO = Decimal("0.01")
ROTULOS_ORGAO_DESCONHECIDO = {
    "sem informação", "sem informacao", "não informado", "nao informado",
    "não informada", "nao informada",
}


def texto_opcional(valor):
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ValueError("esperado texto da camada Raw")
    valor = valor.strip()
    return None if valor.casefold() in _AUSENTES else valor


def converter_decimal(valor, precisao=10):
    """Converte decimal brasileiro sem float nem arredondamento silencioso."""
    texto = texto_opcional(valor)
    if texto is None:
        return None
    if not _VALOR.fullmatch(texto):
        raise ValueError("formato decimal brasileiro inválido")
    numero = Decimal(texto.replace(".", "").replace(",", "."))
    limite = Decimal(10) ** (precisao - 2)
    if not numero.is_finite() or abs(numero) >= limite:
        raise ValueError("valor fora do limite de DECIMAL")
    try:
        quantizado = numero.quantize(_CENTAVO)
    except InvalidOperation:
        raise ValueError("precisão decimal inválida") from None
    if quantizado != numero:
        raise ValueError("mais de duas casas decimais significativas")
    return quantizado


def converter_data(valor):
    texto = texto_opcional(valor)
    if texto is None:
        return None
    if not _DATA.fullmatch(texto):
        raise ValueError("data fora do formato DD/MM/AAAA")
    try:
        return datetime.strptime(texto, "%d/%m/%Y").date()
    except ValueError:
        raise ValueError("data inexistente no calendário") from None


def converter_inteiro(valor):
    texto = texto_opcional(valor)
    if texto is None:
        return None
    if not _INTEIRO.fullmatch(texto):
        raise ValueError("formato inteiro inválido")
    numero = int(texto)
    if not -(2 ** 31) <= numero < 2 ** 31:
        raise ValueError("valor fora do limite de INTEGER")
    return numero


def calcular_total(registro):
    campos = (
        "valor_diarias", "valor_passagens", "valor_outros_gastos",
        "valor_devolucao",
    )
    if any(registro[campo] is None for campo in campos):
        return None
    return (
        registro["valor_diarias"] + registro["valor_passagens"]
        + registro["valor_outros_gastos"] - registro["valor_devolucao"]
    )


def converter_registro(tipo, original):
    """Retorna valores tipados ou uma lista de motivos para rejeição."""
    convertido, erros = {}, []
    for campo, formato, limite, obrigatorio in CAMPOS_SILVER[tipo]:
        if campo in CALCULADOS:
            continue
        try:
            valor = original.get(campo)
            if formato == "decimal":
                valor = converter_decimal(valor, limite)
            elif formato == "data":
                valor = converter_data(valor)
            elif formato == "inteiro":
                valor = converter_inteiro(valor)
            else:
                preservar_rotulo = (
                    tipo == "viagem" and campo == "nome_orgao_superior"
                    and isinstance(valor, str)
                    and valor.strip().casefold() in ROTULOS_ORGAO_DESCONHECIDO
                )
                valor = valor.strip() if preservar_rotulo else texto_opcional(
                    valor
                )
                if valor is not None and len(valor) > limite:
                    raise ValueError("texto excede o tamanho definido")
            if obrigatorio and valor is None:
                raise ValueError("campo obrigatório ausente")
            if (
                campo in NAO_NEGATIVOS[tipo] and valor is not None
                and valor < 0
            ):
                raise ValueError("valor negativo não permitido")
            convertido[campo] = valor
        except ValueError as erro:
            erros.append({"campo": campo, "motivo": str(erro)})
    if erros:
        return None, erros
    if tipo == "viagem":
        inicio, fim = convertido["data_inicio"], convertido["data_fim"]
        if inicio is not None and fim is not None and fim < inicio:
            return None, [{
                "campo": "data_fim", "motivo": "fim anterior ao início",
            }]
        convertido["valor_total"] = calcular_total(convertido)
        convertido["duracao_dias"] = (
            (fim - inicio).days if inicio is not None and fim is not None
            else None
        )
    return convertido, []
