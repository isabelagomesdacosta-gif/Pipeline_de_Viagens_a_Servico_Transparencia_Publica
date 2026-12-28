-- Gold: quatro agregacoes publicadas como VIEW e como tabela.
-- O executor gold.py controla a transacao e confere a reconciliacao.

CREATE OR REPLACE VIEW public.vw_gold_orgaos_viagens AS
WITH pagamentos AS (
    SELECT id_viagem, COUNT(*) AS qtd_pagamentos,
           SUM(valor) AS valor_pagamentos
    FROM public.silver_pagamento
    GROUP BY id_viagem
), passagens AS (
    SELECT id_viagem, COUNT(*) AS qtd_passagens,
           SUM(valor_passagem) AS valor_passagens_detalhadas,
           SUM(taxa_servico) AS taxas_servico
    FROM public.silver_passagem
    GROUP BY id_viagem
), trechos AS (
    SELECT id_viagem, COUNT(*) AS qtd_trechos
    FROM public.silver_trecho
    GROUP BY id_viagem
)
SELECT v.cod_orgao_superior, v.nome_orgao_superior,
       v.nome_orgao_superior IS NOT NULL AND
       lower(v.nome_orgao_superior) NOT IN (
           'sem informação', 'sem informacao', 'não informado',
           'nao informado', 'não informada', 'nao informada',
           'sigiloso', 'sigilosa', 'inválido', 'invalido'
       ) AS orgao_identificado,
       COUNT(*) AS qtd_viagens,
       COUNT(v.valor_total) AS viagens_com_custo,
       SUM(v.valor_total) AS custo_total,
       AVG(v.valor_total) AS custo_medio_viagem,
       AVG(v.duracao_dias) AS duracao_media_dias,
       SUM(COALESCE(p.qtd_pagamentos, 0))::bigint AS qtd_pagamentos,
       SUM(p.valor_pagamentos) AS valor_pagamentos,
       SUM(COALESCE(a.qtd_passagens, 0))::bigint AS qtd_passagens,
       SUM(a.valor_passagens_detalhadas) AS valor_passagens_detalhadas,
       SUM(a.taxas_servico) AS taxas_servico,
       SUM(COALESCE(t.qtd_trechos, 0))::bigint AS qtd_trechos,
       COUNT(*) FILTER (WHERE t.id_viagem IS NULL) AS viagens_sem_trecho
FROM public.silver_viagem v
LEFT JOIN pagamentos p ON p.id_viagem = v.id_viagem
LEFT JOIN passagens a ON a.id_viagem = v.id_viagem
LEFT JOIN trechos t ON t.id_viagem = v.id_viagem
GROUP BY v.cod_orgao_superior, v.nome_orgao_superior;

CREATE OR REPLACE VIEW public.vw_gold_destinos_viagens AS
WITH destinos_unicos AS (
    SELECT DISTINCT id_viagem, destino_cidade, destino_uf
    FROM public.silver_trecho
)
SELECT d.destino_cidade, d.destino_uf,
       d.destino_cidade IS NOT NULL AS cidade_identificada,
       COUNT(*) AS qtd_viagens,
       COUNT(v.valor_total) AS viagens_com_custo,
       SUM(v.valor_total) AS soma_custo_viagens_associadas,
       AVG(v.valor_total) AS custo_medio_viagem
FROM destinos_unicos d
JOIN public.silver_viagem v ON v.id_viagem = d.id_viagem
GROUP BY d.destino_cidade, d.destino_uf;

CREATE OR REPLACE VIEW public.vw_gold_trechos_destino AS
SELECT t.destino_uf, t.meio_transporte,
       COUNT(*) AS qtd_trechos,
       COUNT(DISTINCT t.id_viagem) AS viagens_associadas
FROM public.silver_trecho t
JOIN public.silver_viagem v ON v.id_viagem = t.id_viagem
GROUP BY t.destino_uf, t.meio_transporte;

CREATE OR REPLACE VIEW public.vw_gold_pagamentos AS
SELECT p.nome_orgao_pagador, p.tipo_pagamento,
       p.nome_orgao_pagador IS NOT NULL AND
       lower(p.nome_orgao_pagador) NOT IN (
           'sem informação', 'sem informacao', 'não informado',
           'nao informado', 'não informada', 'nao informada',
           'sigiloso', 'sigilosa', 'inválido', 'invalido'
       ) AS orgao_identificado,
       COUNT(*) AS qtd_pagamentos,
       COUNT(p.valor) AS pagamentos_com_valor,
       COUNT(DISTINCT p.id_viagem) AS viagens_associadas,
       SUM(p.valor) AS valor_total,
       AVG(p.valor) AS valor_medio_pagamento
FROM public.silver_pagamento p
JOIN public.silver_viagem v ON v.id_viagem = p.id_viagem
GROUP BY p.nome_orgao_pagador, p.tipo_pagamento;

CREATE TABLE IF NOT EXISTS public.gold_orgaos_viagens AS
SELECT * FROM public.vw_gold_orgaos_viagens WITH NO DATA;
CREATE TABLE IF NOT EXISTS public.gold_destinos_viagens AS
SELECT * FROM public.vw_gold_destinos_viagens WITH NO DATA;
CREATE TABLE IF NOT EXISTS public.gold_trechos_destino AS
SELECT * FROM public.vw_gold_trechos_destino WITH NO DATA;
CREATE TABLE IF NOT EXISTS public.gold_pagamentos AS
SELECT * FROM public.vw_gold_pagamentos WITH NO DATA;

TRUNCATE TABLE public.gold_orgaos_viagens, public.gold_destinos_viagens,
               public.gold_trechos_destino, public.gold_pagamentos;

INSERT INTO public.gold_orgaos_viagens
SELECT * FROM public.vw_gold_orgaos_viagens;
INSERT INTO public.gold_destinos_viagens
SELECT * FROM public.vw_gold_destinos_viagens;
INSERT INTO public.gold_trechos_destino
SELECT * FROM public.vw_gold_trechos_destino;
INSERT INTO public.gold_pagamentos
SELECT * FROM public.vw_gold_pagamentos;
