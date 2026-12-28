"""Tipos e limites da camada Silver definidos no enunciado."""


CAMPOS_SILVER = {
    "viagem": (
        ('id_viagem', 'texto', 20, True),
        ('num_proposta', 'texto', 20, False),
        ('situacao', 'texto', 50, False),
        ('viagem_urgente', 'texto', 5, False),
        ('cod_orgao_superior', 'texto', 20, False),
        ('nome_orgao_superior', 'texto', 255, True),
        ('nome_viajante', 'texto', 255, False),
        ('cargo', 'texto', 255, False),
        ('data_inicio', 'data', None, False),
        ('data_fim', 'data', None, False),
        ('destinos', 'texto', 4000, False),
        ('motivo', 'texto', 4000, False),
        ('valor_diarias', 'decimal', 10, False),
        ('valor_passagens', 'decimal', 10, False),
        ('valor_devolucao', 'decimal', 10, False),
        ('valor_outros_gastos', 'decimal', 10, False),
        ('valor_total', 'decimal', 12, False),
        ('duracao_dias', 'inteiro', None, False),
    ),
    "pagamento": (
        ('id_viagem', 'texto', 20, True),
        ('num_proposta', 'texto', 20, False),
        ('nome_orgao_pagador', 'texto', 255, False),
        ('nome_ug_pagadora', 'texto', 255, False),
        ('tipo_pagamento', 'texto', 50, True),
        ('valor', 'decimal', 10, False),
    ),
    "passagem": (
        ('id_viagem', 'texto', 20, True),
        ('meio_transporte', 'texto', 50, False),
        ('pais_origem_ida', 'texto', 60, False),
        ('uf_origem_ida', 'texto', 40, False),
        ('cidade_origem_ida', 'texto', 80, False),
        ('pais_destino_ida', 'texto', 60, False),
        ('uf_destino_ida', 'texto', 40, False),
        ('cidade_destino_ida', 'texto', 80, False),
        ('valor_passagem', 'decimal', 10, False),
        ('taxa_servico', 'decimal', 10, False),
        ('data_emissao', 'data', None, False),
    ),
    "trecho": (
        ('id_viagem', 'texto', 20, True),
        ('sequencia_trecho', 'inteiro', None, False),
        ('origem_data', 'data', None, False),
        ('origem_uf', 'texto', 40, False),
        ('origem_cidade', 'texto', 80, False),
        ('destino_data', 'data', None, False),
        ('destino_uf', 'texto', 40, False),
        ('destino_cidade', 'texto', 80, False),
        ('meio_transporte', 'texto', 50, False),
        ('numero_diarias', 'decimal', 10, False),
    ),
}


NAO_NEGATIVOS = {
    "viagem": {"valor_diarias"},
    "pagamento": {"valor"},
    "passagem": {"valor_passagem", "taxa_servico"},
    "trecho": {"numero_diarias"},
}


CALCULADOS = {"valor_total", "duracao_dias"}


FINANCEIROS = {
    "viagem": (
        "valor_diarias", "valor_passagens", "valor_devolucao",
        "valor_outros_gastos", "valor_total",
    ),
    "pagamento": ("valor",),
    "passagem": ("valor_passagem", "taxa_servico"),
    "trecho": (),
}


def colunas_silver(tipo):
    return [campo[0] for campo in CAMPOS_SILVER[tipo]]
