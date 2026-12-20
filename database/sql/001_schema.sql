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

-- Notícias do dia (coletadas no Trader por trader/noticias.py; o app mostra os últimos 90 dias)
create table if not exists b3hist.fato_noticia (
    id         text primary key,
    publicado  timestamptz,
    regiao     text not null,
    fonte      text not null,
    titulo     text not null,
    link       text not null,
    temas      text,
    tickers    text,
    tom        smallint not null default 0,
    impacto    smallint not null default 0
);

-- Sinais dos agentes (trader/agentes.py, modo simulado) e patrimônio da carteira simulada
create table if not exists b3hist.fato_sinal (
    id                bigint primary key,
    data              date not null,
    ticker            text not null,
    acao              text not null,
    preco_ref         double precision,
    stop              double precision,
    alvo              double precision,
    quantidade        integer,
    nota              double precision,
    nota_tecnico      double precision,
    nota_fundamentos  double precision,
    nota_noticias     double precision,
    motivos           text,
    regime            text,
    status            text
);

create table if not exists b3hist.fato_patrimonio_agentes (
    data           date primary key,
    caixa          double precision,
    posicoes       double precision,
    total          double precision,
    exposicao_pct  double precision,
    regime         text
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
