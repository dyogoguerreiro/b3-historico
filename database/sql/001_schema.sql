-- Schema analítico do projeto (Supabase / PostgreSQL). Idempotente.
create schema if not exists b3hist;

create table if not exists b3hist.dim_ativo (
    ticker            text primary key,
    nome_empresarial  text,
    setor             text not null default 'Não mapeado',
    segmento          text,
    tipo              text not null check (tipo in ('Ação', 'FII', 'ETF')),
    cd_cvm            integer,
    primeira_data     date,
    ultima_data       date,
    pregoes           integer,
    vol_medio_21      numeric(20, 2),
    vol_atual_21      numeric(20, 2),
    no_universo       boolean not null default false,
    serie_diaria      boolean not null default false,
    saltos_suspeitos  integer not null default 0
);

create table if not exists b3hist.fato_indice_diario (
    serie       text not null check (serie in ('IBOV', 'BOVA11', 'PIBB11', 'SMAL11', 'EQW')),
    data        date not null,
    fechamento  double precision not null check (fechamento > 0),
    retorno     double precision,
    fonte       text not null,
    primary key (serie, data)
);

create table if not exists b3hist.fato_preco_diario (
    ticker               text not null references b3hist.dim_ativo (ticker),
    data                 date not null,
    fechamento           double precision not null,   -- série encadeada (sem saltos suspeitos)
    fechamento_ajustado  double precision not null,   -- preço ajustado do Trader
    volume               double precision,
    retorno              double precision,
    primary key (ticker, data)
);

create table if not exists b3hist.fato_retorno_mensal (
    ticker   text not null references b3hist.dim_ativo (ticker),
    mes      date not null,
    retorno  double precision,
    volume   double precision,
    primary key (ticker, mes)
);

create table if not exists b3hist.fato_amplitude (
    data             date primary key,
    acoes            integer,
    sobem            integer,
    caem             integer,
    pct_acima_mm200  double precision,
    novas_maximas    integer,
    novas_minimas    integer
);

create table if not exists b3hist.fato_mercado_diario (
    data               date primary key,
    volume             double precision,
    ativos_negociados  integer
);

create table if not exists b3hist.fato_macro_diario (
    data           date primary key,
    cdi_dia        double precision not null,
    cdi_aa         double precision,
    selic_meta_aa  double precision
);

create table if not exists b3hist.fato_macro_mensal (
    mes       date primary key,
    ipca_mes  double precision,
    ipca_12m  double precision,
    cdi_mes   double precision,
    cdi_12m   double precision
);

create table if not exists b3hist.dim_evento (
    id         text primary key,
    nome       text not null,
    categoria  text not null,
    inicio     date not null,
    fim        date not null,
    descricao  text not null,
    fontes     jsonb not null default '[]'::jsonb,
    check (fim >= inicio)
);

create table if not exists b3hist.meta_carga (
    id            bigint generated always as identity primary key,
    tabela        text not null,
    linhas        bigint not null,
    origem        text,
    status        text not null check (status in ('ok', 'erro')),
    mensagem      text,
    executado_em  timestamptz not null default now()
);
