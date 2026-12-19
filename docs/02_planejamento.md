# ETAPA 2: Planejamento

Decisões validadas pelo usuário em 19/12/2026: diagnóstico aprovado, **Ibovespa oficial da B3** e **CDI do Banco Central** como taxa livre de risco.

## 1. Fontes de dados

| Fonte | Uso | Acesso | Observação |
|---|---|---|---|
| Banco Trader (PostgreSQL local) | Preços ajustados das ações, ETFs, amplitude, liquidez, setores, IPCA | SQLAlchemy em transação **somente leitura** | Nada é gravado no Trader |
| B3: estatísticas de índices (`indexStatisticsProxy/IndexCall/GetPortfolioDay`) | **Ibovespa oficial**, fechamento diário, por ano (1994-2026) | HTTPS público, JSON | A série tem quebra de escala (divisão por 10 em 1997), detectada e ajustada no ETL e documentada |
| Yahoo Finance `^BVSP` | Só **conferência** da série da B3 (correlação dos retornos e divergência de nível) | HTTPS público | Tem 178 fechamentos vazios; não é a fonte principal |
| Banco Central, SGS série 12 | **CDI diário** (% a.d.) de 07/1994 em diante: Sharpe e regimes de juros | API pública `api.bcb.gov.br` | Também a série 432 (meta da Selic), para marcar ciclos de política monetária |
| Banco Central, SGS série 433 | IPCA mensal (já está no Trader desde 2000; o restante vem da API) | Trader e API | Classificação de inflação alta ou controlada |

**Início da análise:** 04/07/1994 (Plano Real). Antes disso as moedas eram outras e a série não é comparável.

## 2. Arquitetura

```
┌───────────────────────┐   ┌──────────────────────┐
│ Trader (PG local, RO) │   │ B3 / BCB / Yahoo API │
└──────────┬────────────┘   └──────────┬───────────┘
           └──────► etl/extract.py ◄───┘     (somente leitura, consultas parametrizadas, retry)
                         ▼
                data/raw/*.parquet            (cópia fiel da origem + data da extração)
                         ▼
          etl/transform.py + etl/validate.py  (ajuste de escala, outliers, regras de integridade)
                         ▼
             data/processed/*.parquet ──────► relatório de qualidade (docs/qualidade_dados.md)
                         ▼
                   etl/load.py  ──────► Supabase (schema b3hist, upsert idempotente)
                                              ▼
       Streamlit (app.py + dashboards/)  ◄── database/queries.py (leitor só-SELECT)
              ▲ fallback local: data/processed/*.parquet quando não há conexão (modo dev)
```

As análises ficam em `analysis/`, com funções puras sobre pandas, testáveis sem banco. Os painéis só chamam análise e componentes.

## 3. Estrutura de pastas

Segue o enunciado. Acréscimos:

- `etl/validate.py`: regras de integridade.
- `etl/sources/`: clientes da B3, do Banco Central e do Yahoo.
- `etl/run_pipeline.py`: roda tudo em sequência.
- `analysis/events.py`: catálogo das crises, com fontes.
- `database/sql/001_schema.sql`, `002_indexes.sql`, `003_security.sql`.
- `.streamlit/config.toml`: tema base escuro. Os segredos ficam só em `.streamlit/secrets.toml`, que está no `.gitignore`.
- `tests/` com pytest.

## 4. Modelo de dados no Supabase (schema `b3hist`)

| Tabela | Chave | Campos principais | Linhas aprox. |
|---|---|---|---|
| `dim_ativo` | ticker | nome, setor, segmento, tipo (ação/FII/ETF), primeira_data, ultima_data, vol_medio_21, pregoes, incluido_analise | 1,7 mil |
| `fato_indice_diario` | (serie, data) | fechamento, retorno, fonte. Séries: IBOV, BOVA11, PIBB11, SMAL11, EQW (igual-ponderado) | 45 mil |
| `fato_preco_diario` | (ticker, data) | fechamento_ajustado, volume. Universo: ativos com média de 21 dias acima de R$ 1 mi em algum momento e pelo menos 252 pregões, limitado aos 300 mais líquidos | cerca de 1 mi (menos de 150 MB) |
| `fato_retorno_mensal` | (ticker, mes) | retorno, volume_mes | 250 mil |
| `fato_amplitude` | data | acoes, sobem, caem, pct_acima_mm200, novas_maximas, novas_minimas | 8 mil |
| `fato_macro_diario` | data | cdi_dia, selic_meta | 8 mil |
| `fato_macro_mensal` | mes | ipca_mes, ipca_12m, cdi_mes | 400 |
| `dim_evento` | id | nome, categoria, inicio, fim, descricao, fontes (jsonb) | cerca de 15 |
| `meta_carga` | id | tabela, linhas, origem, executado_em, status, mensagem | — |

**Índices:** chaves primárias compostas, mais `fato_preco_diario(data)` e `dim_ativo(setor)`.

**Segurança:** RLS ligado em todas as tabelas. Haverá uma política `select` para o papel `leitor_app`, e nenhuma política de escrita para `anon` ou `authenticated`. O ETL grava com o usuário dono, a partir do computador local, e essa credencial nunca vai para a nuvem. O app usa só `leitor_app`, pelos secrets do Streamlit Cloud.

**Atualização:** `python -m etl.run_pipeline` faz upsert pela chave e é idempotente. Cada carga registra o resultado em `meta_carga`. Se a validação falhar, a carga é interrompida.

## 5. Análises e critérios (explícitos e reproduzíveis)

| Módulo | Métodos |
|---|---|
| 1. Visão geral | Retorno simples e log; agregação diária, mensal e anual (último fechamento do período); retorno acumulado; CAGR; ranking de anos e meses; volume total do mercado (soma de `volume` do Trader); número de ativos por ano |
| 2. Altas e baixas | Maiores variações diárias, mensais e anuais; sequências de dias, meses e anos positivos ou negativos (run-length); correção = queda de 10% a 20% desde o topo; drawdown = P/máx(P) − 1; episódios de drawdown com topo, fundo, recuperação, profundidade, duração até o fundo e até a recuperação |
| 3. Risco | Volatilidade σ diária e anualizada (×√252), móvel de 30, 90 e 252 dias; Sharpe = (média do retorno − CDI) / σ, anualizado; Sortino; VaR e CVaR históricos de 95% e 99%; assimetria e curtose (scipy/pandas), teste de normalidade Jarque-Bera; risco por década e por ciclo |
| 4. Crises | Catálogo com janela "antes" (126 pregões antes do início), "durante" (início até o fundo) e "depois" (fundo + 252 pregões); retorno por fase, queda máxima, dias até recuperar o topo anterior; curvas em Base 100 com t=0 no início e no fundo. Texto sempre como **associação temporal**, nunca causalidade |
| 5. Ciclos | **Regra dos 20%** (Pagan-Sossounov simplificada): bear do topo até o fundo com queda de pelo menos 20%; bull do fundo até o topo com alta de pelo menos 20%. **Recuperação** = do fundo do bear até reconquistar o topo anterior. **Consolidação** = janela de 126 pregões com amplitude abaixo de 15% e retorno entre −10% e +10%. **Alta volatilidade** = volatilidade de 63 dias acima do percentil 90 histórico (camada sobreposta). Conferência opcional com K-Means (scikit-learn) sobre retorno e volatilidade de 63 dias, para comparar com a classificação por regras |
| 6. Comparação | Período A contra período B (anos, décadas, ciclos, pré e pós-crise); regimes de juros (CDI anualizado acima ou abaixo da mediana histórica) e de inflação (IPCA 12 meses acima ou abaixo do teto da meta); fact sheet com retorno, CAGR, σ, MDD, % de meses positivos e Sharpe |
| 7. Ativos | Universo líquido; métricas **anualizadas na janela própria** de cada ativo e, na comparação, só na **janela comum** (interseção de datas); exigência mínima de 252 pregões e cobertura de pelo menos 90% dos pregões da janela; correlação de Pearson dos retornos diários (`pairwise`, mínimo de 126 observações em comum); risco × retorno; setor só para os tickers mapeados, com a cobertura informada |

Limitações declaradas no app: retorno de ativos sem dividendos e JCP; índice próprio pouco representativo antes de 2000; setores cobrem 613 tickers.

### Catálogo inicial de eventos (as datas finais serão confirmadas na pesquisa de fontes)

Crise do México (Tequila, 1994-95) · Crise asiática (1997) · Crise russa (1998) · Desvalorização do real (jan/1999) · Bolha da internet, 11/09 e apagão (2000-2001) · Eleição de 2002 · Crise financeira global (2008) · Crise do euro (2011) · Recessão brasileira (2014-2016) · Joesley Day (mai/2017) · Greve dos caminhoneiros (mai/2018) · COVID-19 (fev-mar/2020) · Ciclo de alta de juros (2021-2022) · Queda de out/2026 (contexto a confirmar em fontes externas antes de qualquer descrição).

## 6. Design system

**Tokens** (`components/theme.py` e `assets/styles/theme.css`):

```
bg_primary  #0B0E14   bg_surface #131822 (borda 1px #1E2636)   bg_elevated #181F2C
text        #F1F5F9   muted      #94A3B8   border_strong #2D3748
positive    #10B981   positive_bg rgba(16,185,129,.12)
negative    #EF4444   negative_bg rgba(239,68,68,.12)
accent      #3B82F6   accent_2 #06B6D4   warning #F59E0B
Fontes: Inter (interface) e JetBrains Mono com tabular-nums (todos os números)
Escala tipográfica: título 26/700 · subtítulo 13.5 muted · valor KPI 28/600 mono · rótulo 11 uppercase .05em
Raio 10px · padding de card 16px 20px · grid de 8px
```

**Template Plotly `financial_dark`:**
- Fundo transparente e grid só horizontal (`rgba(148,163,184,.08)`).
- Hover `x unified` com fundo `#181F2C`, borda `#2D3748` e fonte mono.
- Legenda horizontal em y=1.02; margens l40 r20 t55 b40.
- Números no padrão brasileiro (`separators=",."`) e datas em dd/mm/aaaa.
- Cores semânticas fixas: IBOV em accent, BOVA11 em accent_2, EQW em muted; alta e baixa sempre em positive e negative.

**Componentes:**
- `kpi_card(rótulo, valor, delta, contexto, sparkline)`
- `page_header(título, subtítulo)`
- `section_title()`
- `badge()`
- `info_card()` para contexto histórico e fontes
- `download_csv()`
- `limitation_note()` para limitações

## 7. Wireframes (padrão: KPIs → gráfico principal → grid de 2 colunas → tabela/exportação)

```
SIDEBAR                    │ ┌ Cabeçalho: título + subtítulo + data-base ─────────────────┐
 ▸ Navegação (8 páginas)   │ │ [KPI][KPI][KPI][KPI][KPI]   ← valor mono + badge ▲▼ + sparkline
 ▸ Filtros globais         │ ├────────────────────────────────────────────────────────────┤
   Período (data início/fim│ │ GRÁFICO PRINCIPAL (largura total)  [1A 5A 10A Máx] [Lin|Log]│
   + atalhos)              │ ├──────────────────────────────┬─────────────────────────────┤
   Ativos / Setores (p. 7) │ │ Secundário A                 │ Secundário B                │
 ▸ Exibição                │ ├──────────────────────────────┴─────────────────────────────┤
   Escala Linear/Log       │ │ Tabela detalhada (column_config) · [Baixar CSV]             │
   Série base (IBOV/EQW)   │ └ Rodapé: fonte · data da última carga · limitações ──────────┘
```

| Página | KPIs | Gráfico principal | Grid de 2 colunas | Tabela |
|---|---|---|---|---|
| 1 Visão geral | Pontos atuais · retorno no período · CAGR · volatilidade anual · máximo histórico | Ibovespa, escala lin/log, atalhos de período, retorno acumulado | Barras divergentes melhores/piores anos · resumo executivo | Retornos anuais |
| 2 Altas e baixas | Maior alta anual · maior queda anual · maior sequência de alta · de baixa | Heatmap ano × mês + total | Ranking das maiores altas · maiores quedas (barras horizontais) | Episódios de drawdown |
| 3 Crises | Queda do evento · dias até o fundo · dias até recuperar · retorno 12 meses depois | Linha do tempo com vrect das crises | Barras agrupadas antes/durante/depois · Base 100 com marcador de recuperação | Tabela de eventos e fontes |
| 4 Risco | Volatilidade anualizada · MDD · Sharpe (CDI) · assimetria/curtose | Volatilidade móvel 30/90/252 + underwater, eixo X compartilhado | Histograma, KDE, média, VaR 95/99 · risco por década | Estatísticas |
| 5 Ciclos | Fase atual · duração · nº de bulls e bears · retorno médio bull/bear | Log + vrect bull/bear/consolidação/alta volatilidade | Timeline de duração (Gantt) · tabela por fase | Lista de ciclos |
| 6 Comparação | — (fact sheet) | Base 100, A × B | Fact sheet A × B · regimes de juros e inflação | Métricas |
| 7 Ativos | Nº de ativos · melhor e pior retorno · maior Sharpe | Base 100 dos ativos escolhidos | Correlação (triangular) · risco × retorno com quadrantes | Ranking e setor |
| 8 Metodologia | Origem · registros · início e fim · última carga | Fórmulas (`st.latex`) | Limitações · regras de integridade | Log de qualidade |

## 8. Plano de execução

- **Etapa 3:** criar o ambiente virtual e as dependências, depois o ETL (Trader, B3, BCB e Yahoo, nessa ordem), validação e parquet. Em seguida as análises com testes, o design system e os 8 painéis. Por último os SQL do Supabase e a carga.
- **Etapa 4:** pytest (cálculos com casos conhecidos), testes de ETL e queries, execução local e capturas de tela.
- **Etapa 5:** Git, GitHub e Streamlit Cloud, com teste online. Exige do usuário a conta do GitHub e o projeto Supabase.
- **Etapa 6:** trabalho acadêmico em `docs/trabalho_academico.docx`, com as capturas de tela.

## 9. Bibliotecas

`pandas, numpy, sqlalchemy, psycopg2-binary, pyarrow, requests, plotly, streamlit, scikit-learn, scipy, matplotlib, python-dotenv, pytest`. Sem `streamlit-option-menu` ou `streamlit-extras`: a navegação nativa (`st.navigation`) com CSS próprio já resolve, com menos dependências.
