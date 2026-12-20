# B3 · Análise Histórica — altas, baixas, crises e ciclos (1994–2026)

Plataforma de análise histórica da Bolsa brasileira desenvolvida como **projeto de conclusão do módulo de Python**.
O projeto reúne um pipeline ETL com validação, análises estatísticas reproduzíveis e oito dashboards interativos
em Streamlit com visual de terminal financeiro. Os dados vão do Plano Real (07/1994) até 12/2026.

**Aplicação online:** https://b3-historico.streamlit.app

![Visão geral](docs/figuras/fig01_home.png)

## Entrega acadêmica

| Material | Arquivo |
|---|---|
| Trabalho acadêmico (Word) | [docs/trabalho_academico.docx](docs/trabalho_academico.docx) |
| Trabalho acadêmico (PDF) | [docs/trabalho_academico.pdf](docs/trabalho_academico.pdf) |
| Apresentação (PowerPoint, 16 slides) | [docs/apresentacao_b3_historico.pptx](docs/apresentacao_b3_historico.pptx) |
| Capturas dos 8 dashboards | [docs/figuras/](docs/figuras/) |
| Diagnóstico e planejamento | [docs/01_diagnostico.md](docs/01_diagnostico.md) · [docs/02_planejamento.md](docs/02_planejamento.md) |
| Relatório de qualidade dos dados | [docs/qualidade_dados.md](docs/qualidade_dados.md) |

**Autor:** Dyogo de Andrade Guerreiro · Fortaleza, 2026

## O que a plataforma responde

| Dashboard | Pergunta |
|---|---|
| **Visão geral** | Como o Ibovespa evoluiu, quanto rendeu (nominal e real) e quais foram os melhores e piores anos? |
| **Altas e baixas** | Quais meses e anos tiveram as maiores altas e quedas? Quantas correções e bear markets houve e quanto tempo cada um levou para se recuperar? |
| **Crises e eventos** | O que o índice fez antes, durante e depois de 15 crises (de 1994 a 2026), com contexto e fontes? |
| **Volatilidade e risco** | Volatilidade móvel, drawdown, Sharpe/Sortino contra o CDI, VaR/CVaR, assimetria e curtose. |
| **Ciclos de mercado** | Datação de bull e bear markets (regra dos 20%), recuperações, consolidações e períodos de alta volatilidade, com conferência por K-Means. |
| **Comparação histórica** | Dois períodos lado a lado em Base 100 e desempenho sob juros altos ou baixos e inflação alta ou controlada. |
| **Análise de ativos** | Ranking, risco × retorno, correlação e setores de mais de 1.300 ações e FII líquidos. |
| **Notícias** | Quais notícias do Brasil e do mundo (juros, câmbio, fiscal, commodities, geopolítica, empresas) podem mexer com a bolsa hoje? |
| **Sinais dos agentes** | O que os agentes de mercado, técnico, fundamentos, notícias e risco recomendam no último pregão (carteira simulada)? |
| **Metodologia e dados** | Fontes, fórmulas, regras de integridade, validação do ETL e limitações. |

Principais resultados (Ibovespa, 04/07/1994 a 18/12/2026):
- **Retorno e risco:** CAGR de **12,5% a.a.**, volatilidade de **31,6% a.a.** e Max Drawdown de **−65%** (1997–98).
- **Anos extremos:** o melhor ano foi **1999 (+151,9%)** e o pior, **2008 (−41,2%)**.
- **Comparação com a renda fixa:** o Sharpe contra o CDI foi de apenas **0,08**. No período todo, o índice praticamente empatou com a renda fixa ajustada ao risco.
- **Recuperação mais longa:** depois do topo de 2008, o índice levou cerca de **9 anos** (2.195 pregões a partir do fundo) para voltar ao mesmo nível.

## Atualização diária automática

Desde 20/12/2026 o app faz parte do projeto **TRADER**. Todo dia às 07:30 uma tarefa do Windows roda `etl/diario.py` do TRADER:
baixa o pregão novo da B3 (COTAHIST diário), atualiza Selic/IPCA (Banco Central), DFP/ITR da CVM e proventos aos sábados,
remonta a base de análise, coleta as notícias, roda os agentes (modo simulado) e executa `python -m etl.run_pipeline --load`,
que publica tudo no Supabase. O app online lê do Supabase, então mostra os dados do último pregão sem novo deploy.

## Tecnologias

Python 3.12+ · Pandas · NumPy · SciPy · scikit-learn · Plotly · Streamlit · PostgreSQL · Supabase · SQLAlchemy · psycopg2 · PyArrow · pytest · Git/GitHub

## Arquitetura

```
Trader (PostgreSQL local, somente leitura) ─┐
B3 (Ibovespa oficial) · Banco Central (SGS) ├─► etl/extract → data/raw → etl/transform + validate → data/processed
Yahoo Finance (só conferência)             ─┘                                              │
                                                                     etl/load (upsert) ────┘──► Supabase (schema b3hist, RLS)
                                                                                                        │ papel leitor_app (SELECT)
                                                                                                        ▼
                                                                                         Streamlit Community Cloud (app.py)
```

```
app.py                 ponto de entrada (navegação multipágina)
config/settings.py     configuração e leitura segura de variáveis de ambiente
database/              conexões, consultas parametrizadas, repositório e SQL (schema, índices, segurança)
etl/                   extract, transform, validate, load, run_pipeline e clientes das fontes (etl/sources)
analysis/              funções puras de retornos, drawdown, volatilidade, ciclos, crises, ativos e mercado
components/            design system: theme.py (tokens + template Plotly), cards, charts, filters, layout
dashboards/            as 8 páginas
assets/styles/theme.css  folha de estilo global
tests/                 pytest: cálculos financeiros, ETL, segurança e dados
docs/                  diagnóstico, planejamento, qualidade dos dados, eventos e trabalho acadêmico
```

## Como executar localmente

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # e preencha as variáveis

# 1) ETL: lê o Trader (só leitura) e as APIs públicas, valida e grava data/processed
python -m etl.run_pipeline
# 2) App: em modo dev, sem Supabase configurado, lê data/processed
streamlit run app.py
# 3) Testes
pytest
```

## Banco de dados (Supabase)

1. Crie o projeto no Supabase e copie a *connection string* do **Session pooler** para `SUPABASE_ADMIN_DB_URL` no `.env` local.
2. Rode `python -m etl.run_pipeline --load`. O comando aplica `database/sql/001_schema.sql`, `002_indexes.sql` e `003_security.sql` e carrega as tabelas com upsert idempotente, registrando cada carga em `b3hist.meta_carga`.
3. No SQL Editor do Supabase, defina a senha do papel do app: `alter role leitor_app with password '...';`.
4. No Streamlit Cloud, em **Settings → Secrets**, cadastre:
   ```toml
   APP_ENV = "prod"
   SUPABASE_READER_DB_URL = "postgresql+psycopg2://leitor_app.<project-ref>:<senha>@aws-0-<regiao>.pooler.supabase.com:6543/postgres?sslmode=require"
   ```

O modelo de dados fica no schema `b3hist`:
- dimensões: `dim_ativo` e `dim_evento`;
- fatos de índices e ativos: `fato_indice_diario`, `fato_preco_diario`, `fato_retorno_mensal`, `fato_amplitude` e `fato_mercado_diario`;
- fatos macroeconômicos: `fato_macro_diario` e `fato_macro_mensal`;
- controle de cargas: `meta_carga`.

Por causa do limite de 500 MB do plano gratuito, a série diária é carregada só para os 300 ativos mais líquidos. Os rankings usam os retornos mensais de todo o universo.

## Segurança

- **Credenciais:** nenhuma credencial no código. Elas ficam no `.env` local e nos Secrets do Streamlit Cloud, e o `.gitignore` bloqueia `.env` e `secrets.toml`. Um teste automatizado procura padrões de segredo nos arquivos do repositório.
- **Privilégio mínimo:** o app conecta como `leitor_app`, papel só de SELECT, com `default_transaction_read_only` e `statement_timeout`. RLS está ligado em todas as tabelas, e os papéis `anon` e `authenticated` (API pública do Supabase) não têm acesso ao schema.
- **Consultas e entradas:** todas as consultas são parametrizadas (`sqlalchemy.text` com parâmetros vinculados), e os nomes de tabela passam por uma whitelist. Os tickers digitados são validados antes da consulta.
- **Proteção do Trader:** o banco original é acessado com `default_transaction_read_only=on`, e qualquer escrita falharia no próprio PostgreSQL.
- **Mensagens de erro:** são genéricas para o usuário. O app não mostra host, usuário ou stack trace (`showErrorDetails = "none"`).

## Dados e limitações

- **Ibovespa:** série oficial da B3. Antes de 03/03/1997 está em outra escala e é dividida por 10 para manter a continuidade. Foi conferida contra o Yahoo Finance: razão mediana 1,0000 e correlação dos retornos 0,999.
- **Ações e FII:** retorno **de preço**, ajustado por desdobramentos e grupamentos, sem dividendos nem JCP. O Ibovespa, por outro lado, é um índice de retorno total.
- **Saltos suspeitos:** 3.913 retornos diários de ativos foram marcados como suspeitos e excluídos das estatísticas, com a regra documentada em [docs/qualidade_dados.md](docs/qualidade_dados.md). Nenhum dado foi inventado.
- **Crises:** a análise descreve associação temporal e não demonstra causalidade.

Mais detalhes estão em [docs/01_diagnostico.md](docs/01_diagnostico.md), [docs/02_planejamento.md](docs/02_planejamento.md) e na página **Metodologia e dados** do app.

## Fontes

- B3, estatísticas históricas de índices (Ibovespa).
- Banco Central do Brasil, SGS: séries 12 (CDI), 432 (meta Selic) e 433 (IPCA).
- Banco do projeto Trader: COTAHIST da B3 e dados cadastrais da CVM (DFP/ITR/FCA).
- Fontes jornalísticas e institucionais citadas em cada evento: `docs/eventos_pesquisa.json`.

> Projeto acadêmico. Não é recomendação de investimento.
