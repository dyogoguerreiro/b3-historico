# Relatório de qualidade dos dados

Gerado pelo ETL em 19/12/2026 10:08. Resultado: **APROVADO**.

## Regras de integridade

| Regra | Resultado | Detalhe |
|---|---|---|
| indice_diario: chave única ['serie', 'data'] | OK | 0 duplicados |
| indice_diario: sem nulos em ['fechamento'] | OK | 0 nulos |
| indice_diario: preços positivos | OK | fechamento > 0 |
| IBOV cobre 1994-07 até o último pregão | OK | 1994-07-04 → 2026-12-18 |
| IBOV sem quebra de escala residual | OK | máx |retorno| = 33.41% |
| IBOV B3 x Yahoo (conferência) | OK | 8038 dias comuns, razão mediana 1.0000, correlação dos retornos 0.9990 |
| precos_diario: chave única ['ticker', 'data'] | OK | 0 duplicados |
| precos_diario: sem nulos em ['fechamento'] | OK | 0 nulos |
| retorno_mensal: chave única ['ticker', 'mes'] | OK | 0 duplicados |
| ativos: chave única ['ticker'] | OK | 0 duplicados |
| macro_diario: chave única ['data'] | OK | 0 duplicados |
| CDI diário plausível (0 a 1% a.d.) | OK | faixa |
| Datas não futuras | OK | 2026-12-18 |
| Retornos finitos | OK | sem inf |
| Saltos suspeitos registrados (informativo) | OK | 3913 retornos excluídos em 487 ativos |

## Linhas por tabela processada

| Tabela | Linhas |
|---|---:|
| indice_diario | 30.448 |
| amplitude | 8.037 |
| mercado_diario | 8.039 |
| macro_diario | 8.147 |
| macro_mensal | 390 |
| eventos | 15 |
| ativos | 4.622 |
| precos_diario | 797.065 |
| retorno_mensal | 140.148 |
| saltos_suspeitos | 3.913 |

## Saltos suspeitos excluídos das estatísticas

3913 retornos diários em 487 ativos (o preço é mantido; só o retorno do dia sai das estatísticas). A regra está em `etl/transform.py`.

| Período | Retornos excluídos |
|---|---:|
| 1994–1999 | 298 |
| 2000–2009 | 1784 |
| 2010–2019 | 1353 |
| 2020–2026 | 478 |

Maiores casos (retorno original):

| Ticker | Data | Retorno |
|---|---|---:|
| TOYB3 | 27/08/2015 | +26.999.900,0% |
| TOYB4 | 26/08/2015 | +24.999.900,0% |
| CSI 6 | 07/07/1994 | +14.999.400,0% |
| ENMA3B | 20/05/2008 | +10.076.823,1% |
| TLCP4 | 04/05/2005 | +4.982.400,0% |
| TNCP3 | 14/08/2007 | +4.963.668,1% |
| BRAP4 | 05/07/2004 | +4.908.156,9% |
| BRAP3 | 05/07/2004 | +4.905.614,3% |
| TLCP3 | 09/05/2005 | +4.877.948,8% |
| TNCP4 | 14/08/2007 | +4.798.013,2% |

## Universo de ativos

- Ativos no Trader com preço ajustado: 4.622
- Universo líquido (média de 21 pregões ≥ R$ 1 mi em algum momento e ≥ 252 pregões): 1.357
- Com série diária no app (300 mais líquidos): 300
- Com setor mapeado (CVM/FCA) no universo: 438
