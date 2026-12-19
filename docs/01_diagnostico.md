# ETAPA 1: Diagnóstico do banco do projeto Trader

Data do diagnóstico: 19/12/2026. Todas as consultas foram feitas em transação somente leitura (`default_transaction_read_only=on`). Nenhum dado do Trader foi alterado.

## 1. Ambiente

| Item | Situação |
|---|---|
| SGBD | PostgreSQL 18.4 (Windows, local), banco `trader`, 14 GB |
| Arquivos físicos | Tablespace dedicado no computador local (não alterado) |
| Acesso | Servidor local; credenciais fora do projeto (arquivo de senhas do PostgreSQL / `.env`, nunca versionados) |
| Python | 3.14.8 com pandas 3.1.1, SQLAlchemy 2.1.8, psycopg2 2.9.13, Streamlit 1.68, Plotly 7.1, scikit-learn 1.9.1 |
| Git | 2.56.1 instalado. **GitHub CLI (`gh`) e Supabase CLI não instalados.** |
| Origem dos dados | Arquivos COTAHIST da B3 (1986-2026), CVM (DFP/ITR/FCA) e Banco Central (SGS) |

## 2. Estrutura do banco (schemas e tabelas)

| Schema.tabela | Tipo | Linhas (aprox.) | Tamanho | Conteúdo |
|---|---|---:|---:|---|
| b3.cotacao | tabela | 25,2 mi | 4,5 GB | Cotações COTAHIST brutas de todos os mercados (à vista, opções, termo, fracionário) |
| analise.pregao_acao | view | — | — | Ações e FII à vista, lote padrão, desde 07/1994, preço ÷ fatcot |
| **analise.preco_ajustado** | materialized view | 3,23 mi | 488 MB | **OHLC ajustado por desdobramento e grupamento**, volume e fator |
| analise.evento_ajuste | tabela | 2.991 | — | Desdobramentos e grupamentos detectados (82 confirmados na CVM) |
| **analise.indice_mercado** | materialized view | 8.037 | 1 MB | Índice igual-ponderado das ações líquidas e amplitude do mercado (sobem/caem, % acima da MM200, novas máximas e mínimas) |
| analise.liquidez | materialized view | 4.622 | — | Volume médio de 21 pregões (máximo histórico e atual), primeira e última data por ticker |
| analise.ticker_cia | materialized view | 784 | — | Ticker → código CVM, nome, **setor**, segmento e situação |
| analise.fundamento_trimestral | materialized view | 41.231 | 8 MB | Receita, EBIT, lucro, FCO, proventos, balanço e ações por trimestre (`disponivel_em`) |
| analise.conta_fundamento | tabela | 1,6 mi | 153 MB | Contas contábeis auxiliares |
| analise.opcao_diaria | view | — | — | Opções (call/put, strike, vencimento) |
| analise.tese / analise.operacao | tabelas | 0 | — | Diário de operações (vazio) |
| bcb.sgs | tabela | 2.067 | — | Séries do Banco Central: 11 = Selic diária, 433 = IPCA mensal |
| cvm.demonstracao | tabela | 33,5 mi | 4,3 GB | DFP/ITR 2010-2026 |
| cvm.documento, cvm.parecer, cvm.composicao_capital, cvm.fca_* | tabelas | — | — | Entregas, pareceres, capital e cadastro das companhias |
| cvm.fundo_diario | tabela | 46,2 mi | 4,6 GB | Informe diário de fundos 2000-2020 |
| public.carga_log | tabela | 999 | — | Controle de carga (última carga: 15/12/2026 11:14) |

### Relacionamentos

O banco quase não declara chaves estrangeiras. A única formal é `analise.operacao.tese_id → analise.tese.id`. As chaves primárias e únicas são `bcb.sgs (codigo, data)`, `analise.evento_ajuste (ticker, data)` e o índice único `analise.preco_ajustado (ticker, data)`.

As ligações lógicas usadas nas análises são:

```
preco_ajustado.ticker ─┬─ liquidez.ticker
                       ├─ evento_ajuste.ticker
                       └─ ticker_cia.ticker ── ticker_cia.cd_cvm ── fundamento_trimestral.cd_cvm
indice_mercado.data  ── (calendário de pregões)
bcb.sgs.data         ── (Selic diária / IPCA mensal)
```

### Campos mais importantes

- **analise.preco_ajustado:** `ticker, data, codbdi (2 = ação, 12 = FII), especi, abertura, maxima, minima, fechamento (ajustado), fechamento_bruto, fator, negocios, quantidade, volume (R$)`
- **analise.indice_mercado:** `data, retorno (diário), acoes (quantidade no índice), sobem, caem, pct_acima_mm200, novas_maximas, novas_minimas`
- **analise.ticker_cia:** `ticker, cd_cvm, nome_empresarial, setor_atividade (53 setores), segmento, situacao_registro_cvm`
- **b3.cotacao** (para ETFs): `ticker, data, tpmerc, codbdi, preult, voltot, fatcot`
- **bcb.sgs:** `codigo, serie, data, valor`

## 3. Período histórico e periodicidade

| Série | Início | Fim | Periodicidade |
|---|---|---|---|
| Cotações brutas (b3.cotacao) | 02/01/1986 | 14/12/2026 | Diária (pregões) |
| Preços ajustados (ações e FII) | 04/07/1994 | 14/12/2026 | Diária: 8.039 pregões, 4.622 tickers |
| Índice igual-ponderado | 05/07/1994 | 14/12/2026 | Diária: 8.037 pregões, sem lacunas acima de 7 dias |
| BOVA11 (ETF do Ibovespa) | 02/12/2008 | 14/12/2026 | Diária |
| PIBB11 (ETF do IBrX-50) | 26/07/2004 | 14/12/2026 | Diária |
| SMAL11 (ETF de small caps) | 02/12/2008 | 14/12/2026 | Diária |
| IPCA | 01/2000 | 11/2026 | Mensal |
| Selic diária | 02/01/2020 | 14/12/2026 | Diária |
| Fundamentos | 2010 | 2026 | Trimestral (DFP 2021 ausente) |

São cerca de 245 a 251 pregões por ano (1994 tem 124, porque começa em julho; 2026 tem 237, até 14/12). O volume negociado cresce de R$ 31 bi (2º semestre de 1994) para cerca de R$ 7,1 tri (2021). O número de tickers com cotação vai de cerca de 580 (2003-2006) para 1.842 (2022). Esse pico vem de FII e de novos papéis.

## 4. Qualidade dos dados

| Verificação | Resultado | Tratamento proposto |
|---|---|---|
| Duplicidade (ticker, data) em preco_ajustado | 0 (índice único) | — |
| Duplicidade no mercado à vista bruto | 0 | — |
| Fechamento nulo ou ≤ 0 | 0 | — |
| Máxima < mínima | 1 linha | Excluir a linha e registrar |
| Fechamento fora do intervalo [mín, máx] | 354 linhas | Usar só o fechamento; marcar no log de validação |
| Saltos diários acima de ±50% em papéis com liquidez > R$ 1 mi/dia | 1.318 casos em 446 tickers | Filtro de outliers: possível evento sem ajuste ou papel ilíquido. Os casos serão listados, não apagados. |
| Dividendos e JCP | **Não entram no preço ajustado** | Os retornos dos ativos são **de preço**, não de retorno total. Isso fica declarado como limitação. |
| Antes de 07/1994 | Moedas antigas (cruzeiro, cruzado...) | A análise começa no Plano Real (07/1994) |
| Índice igual-ponderado de 1994 a ~2000 | Só 6 a cerca de 40 ações no índice | Retornos extremos (+21,7% em 15/01/1999, +20,8% em 10/03/1995) com amostra pequena. Usar com ressalva. |
| ETFs: mudança de codbdi | BOVA11 passa de codbdi 14 para 2 em 19/08/2019. Lê-lo só de preco_ajustado perde o histórico anterior. | Ler ETFs de b3.cotacao com codbdi 2 e 14 juntos. Validado: sem dias repetidos. |
| Setor | 613 de 4.622 tickers ligados a ticker_cia (13% dos tickers, mas inclui as principais empresas listadas) | A análise setorial cobre só os tickers mapeados. A cobertura será informada no painel. |
| Taxa livre de risco | Selic só desde 2020 | O Sharpe completo depende do CDI/Selic histórico (ver seção 6) |
| Evento de 26/10/2026 | Índice igual-ponderado −20,33%, BOVA11 −14,5% (201,69 → 172,42), 183 ações em queda contra 12 em alta, e a queda continuou em 28/10 (−4,8%) | Aparece em todas as fontes do banco, então não é erro de um único papel. **O contexto precisa ser confirmado em fontes externas antes de qualquer interpretação.** |

## 5. Análises possíveis só com o banco do Trader

| Módulo | Viabilidade | Base usada |
|---|---|---|
| 1. Visão geral | Viável. O "Ibovespa" seria aproximado (ver seção 6). | Índice igual-ponderado (1994+), BOVA11 (2008+), PIBB11 (2004+), volume, quantidade de ativos |
| 2. Altas e baixas | Viável | Retornos diários, mensais e anuais, sequências, drawdown e recuperação |
| 3. Volatilidade e risco | Viável, com o Sharpe limitado | Volatilidade móvel, VaR, assimetria, curtose. Sharpe só a partir de 2020, a menos que se busque o CDI. |
| 4. Crises | Viável na parte numérica (1994-2026: Tequila 1995, Ásia 1997, Rússia 1998, desvalorização do real em 1999, bolha da internet e 2001-2002, 2008, 2015-2016, Joesley 2017, caminhoneiros 2018, COVID 2020, juros 2021-2022, evento de 10/2026) | Contexto histórico e referências por pesquisa externa citada |
| 5. Ciclos de mercado | Viável | Regras explícitas: bull/bear por ±20% desde o fundo ou topo, MM200, volatilidade |
| 6. Comparação entre períodos | Viável. Inflação via IPCA desde 2000; juros só desde 2020. | IPCA (SGS 433) |
| 7. Ativos e setores | Viável para os tickers com liquidez (1.686 já tiveram mais de R$ 1 mi/dia; 275 estão líquidos hoje). Setor só nos 613 mapeados. | preco_ajustado, liquidez, ticker_cia |
| Amplitude do mercado (extra) | Viável e diferencial: % de ações acima da MM200, novas máximas e mínimas | indice_mercado |

## 6. Análises que dependem de dados adicionais

1. **Ibovespa oficial (pontos):** não está no banco. O arquivo COTAHIST não traz o nível dos índices. Opções:
   - (a) carregar a série histórica oficial (B3, ou Yahoo Finance `^BVSP`, que começa em 1993) por ETL, com a fonte declarada, e conferir contra o BOVA11;
   - (b) usar só as aproximações do banco: BOVA11 desde 2008, PIBB11 desde 2004 e o índice igual-ponderado desde 1994.
2. **CDI/Selic de 1994 a 2019:** necessário para o Sharpe e para a comparação "juros altos x juros baixos". A fonte oficial é a API pública SGS do Banco Central (série 12 = CDI diário, 11 = Selic diária, 432 = meta da Selic). Seria lida pelo ETL do trabalho, sem gravar no Trader.
3. **Dividendos e JCP:** necessários para o retorno total. Não estão no preço ajustado, então a limitação será declarada. Não é necessário buscar.
4. **Contexto das crises:** fontes externas (BCB, IBGE, B3, imprensa econômica de referência), registradas no Módulo 4.

## 7. Arquitetura recomendada

```
Trader (PostgreSQL local, SOMENTE LEITURA)
   │  etl/extract.py   (SQLAlchemy, transação read-only, consultas parametrizadas)
   │  + fontes oficiais externas, se aprovadas (Ibovespa, CDI/Selic BCB)
   ▼
data/raw/*.parquet ──► etl/transform.py (validação, filtros de outliers, log de qualidade)
   ▼
data/processed/*.parquet ──► etl/load.py ──► Supabase (PostgreSQL, schema próprio "b3hist")
                                              ▼
                               Streamlit Cloud (secrets) ── leitura com usuário só-SELECT
```

**Modelo de dados no Supabase.** O plano gratuito tem limite de 500 MB, então os dados vão resumidos:

| Tabela | Conteúdo | Estimativa |
|---|---|---|
| `dim_ativo` | ticker, nome, setor, tipo, primeira e última data, liquidez | cerca de 1,7 mil linhas |
| `fato_indice_diario` | data, série (IBOV, BOVA11, PIBB11, IGUAL_PONDERADO), fechamento, retorno | cerca de 40 mil |
| `fato_preco_diario` | fechamento ajustado e volume dos cerca de 150 a 300 ativos mais líquidos | cerca de 0,6 a 1 milhão (abaixo de 150 MB) |
| `fato_retorno_mensal` | retorno mensal de todos os ativos com liquidez | cerca de 250 mil |
| `fato_amplitude` | indicadores de amplitude por dia | 8 mil |
| `fato_macro` | Selic/CDI e IPCA | cerca de 10 mil |
| `dim_evento` | crises e eventos: datas, descrição, fontes | cerca de 15 |
| `meta_carga` | registro de cada carga: linhas, data, validação | — |

O acesso fica restrito: RLS ligado, um papel `leitor_app` só com SELECT, credenciais em `st.secrets` e `.env`, sem nada no GitHub. A estrutura de pastas segue o enunciado, acrescida de `etl/validate.py` e `docs/`.

## 8. Pendências para o usuário

1. Fonte do Ibovespa: opção (a), série oficial externa, ou opção (b), só aproximações do banco.
2. Autorizar a leitura do CDI/Selic histórico na API pública do Banco Central.
3. Instalar ou autorizar o GitHub CLI e informar o projeto Supabase (URL e chaves, só no `.env`).
