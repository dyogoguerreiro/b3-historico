-- Índices para as consultas frequentes do app (as PKs já cobrem ticker+data e serie+data).
create index if not exists fato_preco_diario_data_idx on b3hist.fato_preco_diario (data);
create index if not exists fato_retorno_mensal_mes_idx on b3hist.fato_retorno_mensal (mes);
create index if not exists dim_ativo_setor_idx on b3hist.dim_ativo (setor) where no_universo;
create index if not exists dim_evento_inicio_idx on b3hist.dim_evento (inicio);
