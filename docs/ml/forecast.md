# Forecast de fluxo de caixa: formulação e baselines (#60)

Frente da Rayssa (épico #98, branch `dev/rayssa`, requisito RF13). Código em `services/ml/src/pandora_ml/forecast/`.

## 1. Formulação

| Decisão | Escolha | Por quê |
|---|---|---|
| Unidade | uma pessoa (persona) | o alerta de furo é individual |
| Frequência | diária | o furo acontece num dia (antes do salário, depois da fatura); o mensal esconde isso |
| Valor | saldo consolidado do caixa no fim do dia, em reais | `saldo_pos_transacao` da última linha do dia com `afeta_caixa = True` |
| Horizontes | 30, 60 e 90 dias | RF13 e escopo `06` |
| Período | 01/11/2025 a 31/10/2026 (365 dias) | base sintética #51, semente 42 |

Compras no cartão de crédito não mexem no caixa no dia da compra: entram quando a fatura é paga (dia 10). Dias sem transação repetem o saldo anterior; antes da primeira transação vale o `saldo_inicial` do mês 1. Um teste confere que o saldo do último dia de cada mês bate com o `saldo_final` de `serie_mensal.csv` nas 10 personas.

## 2. Backtesting com origem móvel

Para cada persona, horizonte H e origem o, o previsor vê o saldo até o (inclusive) e prevê os dias o+1 a o+H. O erro é medido na janela inteira de H dias.

- Origens a cada 7 dias, com pelo menos 90 dias de histórico, ancoradas na última origem possível.
- **Modo de desenvolvimento (padrão):** alvo até 31/07/2026. Os meses 10 a 12 (`split.json`, `temporal_previsor.teste_meses`) ficam travados para a #93.
- **Modo final (`--final`):** origens a partir de 31/07/2026, com alvos em ago–out/2026. Só para o fechamento.

Como 90 dias de horizonte precisam de 90 dias de alvo, no modo de desenvolvimento o horizonte de 90 dias tem menos origens e menos histórico (a última origem é 02/05/2026).

```bash
cd services/ml
uv run pandora-ml forecast-eda          # análise exploratória -> resultados/forecast/eda.md
uv run pandora-ml forecast-backtest     # baselines -> resultados/forecast/baselines.md e metrics.json
uv run pytest tests/test_forecast.py
```

## 3. Métricas

- **WAPE** = Σ|erro| / Σ|saldo real|. É a métrica principal: não explode quando o saldo passa perto de zero.
- **MAPE** = média de |erro| / |saldo real|, **só nos dias com |saldo| ≥ R$ 100**. O relatório diz quantos dias ficaram de fora. É a métrica da meta do escopo (≤ 15% em 30 dias), mas, com várias personas oscilando em torno de zero, ela sozinha engana.
- **MAE** em reais, para ler o erro em dinheiro.

As métricas agregadas somam erros e saldos de todas as origens antes de dividir, então origens com saldo alto não são diluídas por uma média de razões.

## 4. Baselines

| Nome | Regra |
|---|---|
| `ingenuo` | o saldo de hoje se repete |
| `sazonal_30` | sazonal ingênuo clássico: repete o ciclo dos últimos 30 dias |
| `sazonal_mensal` | repete o último mês de calendário (alinhado pelo dia do mês) e soma a variação líquida desse mês |
| `ets` | Holt-Winters aditivo (statsmodels): tendência amortecida e sazonalidade de 30 dias; tudo aditivo porque o saldo pode ser negativo |

O `sazonal_mensal` existe porque o salário cai num dia do mês, não a cada 30 dias. O período de 30 dias do `sazonal_30` e do `ets` escorrega cerca de meio dia por mês.

## 5. Revisão do risco de vazamento temporal

| Risco | Como foi tratado |
|---|---|
| Previsor ver o futuro | o previsor recebe `serie.loc[:origem]`; nada depois da origem |
| Meses de teste influenciarem as escolhas | no modo padrão a série é cortada em 31/07/2026 antes de qualquer cálculo; um teste coloca NaN depois do corte e exige que nenhum resultado fique NaN |
| EDA olhar o teste | a análise exploratória usa só os dias antes do corte |
| Tipo de renda (fixa ou variável) usar o futuro | calculado só com os meses de treino |
| Colunas de rótulo como entrada | os baselines usam só o saldo; nenhuma coluna de `colunas_nao_usar_como_feature` entra |
| Vazamento entre pessoas | não se aplica aos baselines (cada persona é prevista com o próprio histórico). Passa a valer no modelo global da #70, que deve treinar só com as personas de `treino` |
| Gerador igual ao modelo | o gerador sintético tem salário em dia fixo e contas fixas; um baseline sazonal pode parecer bom demais. Registrar na análise final (#93) |

## 6. Resultados (01/12/2026, modo de desenvolvimento)

Tabelas completas, por persona e horizonte, em [`services/ml/resultados/forecast/baselines.md`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/ml/resultados/forecast/baselines.md); análise exploratória em [`eda.md`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/ml/resultados/forecast/eda.md). Python 3.12.16, statsmodels 0.15.0. O backtest leva cerca de 4,5 minutos (quase tudo é o ETS).

### Análise exploratória (meses 1 a 9)

- **Saldo negativo é a regra:** 8 das 10 personas passam mais da metade dos dias abaixo de zero (Mariana 97%, Rosângela 99%, Patrícia 96%). Só Rafael (11%) e Fernanda (29%) vivem quase sempre no azul.
- **Renda:** 7 personas têm renda fixa (CV ≈ 0), com a maior entrada no mesmo dia todo mês (dia 5 para Fernanda, Júlia, Lucas e Patrícia; dia 10 para Rafael). Diego (CV 0,14), Mariana (0,19) e Rosângela (0,17) têm renda variável.
- **Ciclo mensal visível, ciclo semanal fraco:** a autocorrelação das variações diárias em 30 dias fica entre 0,12 e 0,39; em 7 dias fica perto de zero, exceto Diego (0,29, apostas e corridas por aplicativo).
- **Picos de gasto** nos dias 10 (fatura), 15 e 5–8 (contas e aluguel logo depois do salário).
- **Tendências fortes:** Fernanda perde cerca de R$ 2.600 por mês (rescisão sendo consumida); Diego sobe cerca de R$ 540 por mês. Um modelo que extrapola a última variação mensal sofre com essas duas personas.

### Baselines, todas as personas (WAPE / MAPE com piso de R$ 100)

| Horizonte | ingênuo | sazonal_30 | sazonal_mensal | ets |
|---|---|---|---|---|
| 30 dias | 71,0% / 150,5% | 76,3% / 167,1% | 67,1% / 159,4% | **58,2% / 124,2%** |
| 60 dias | 90,9% / 191,0% | 96,7% / 202,7% | 112,4% / 259,7% | **76,3% / 175,4%** |
| 90 dias | 101,7% / 203,7% | 107,7% / 225,5% | 144,6% / 339,8% | **86,0% / 190,3%** |

### Leitura

1. **A barra a superar na #70 é o ETS:** 58% de WAPE em 30 dias. Ele vence nos três horizontes no agregado e em 7 das 10 personas em 30 dias.
2. **Nenhum baseline chega perto da meta de 15% de MAPE.** O saldo oscila milhares de reais dentro do mês (salário, fatura, aluguel) em torno de uma média perto de zero, então o erro relativo fica enorme mesmo quando o desenho do mês está certo.
3. **Renda fixa e estável → `sazonal_mensal`.** Para Fernanda (22% de WAPE em 30 dias) e Júlia (26%), repetir o mês anterior alinhado pelo dia do salário é o melhor baseline. Ele piora rápido nos horizontes longos quando a deriva do último mês é atípica (Diego chega a 690% em 90 dias).
4. **Renda variável → `ingenuo`.** Para Diego, Mariana e Rosângela, nada bate "o saldo de hoje se repete" com folga: o ciclo mensal não é confiável.
5. **O `sazonal_30` quase nunca ganha:** o período de 30 dias escorrega em relação ao dia do salário. Para o modelo global, o calendário (dia do mês, dias até o próximo salário) deve ser feature, e não um período fixo.

### Implicações para a #70

- O LightGBM global precisa de **dia do mês, dias desde e até a próxima renda, e dia da fatura**, que são exatamente o que separa `sazonal_mensal` (bom na renda fixa) de `sazonal_30` (ruim).
- Tratar renda fixa e variável separadamente, como a #70 pede: os vencedores são diferentes.
- Prever **variações diárias** (fluxo) e acumular a partir do saldo de hoje tende a ser mais estável do que prever o nível do saldo.
- Levar ao grupo a discussão sobre a meta: com estes dados, MAPE ≤ 15% em 30 dias pede um erro médio de dezenas de reais num saldo que varia milhares no mês.

## 7. Pontos em aberto

1. **Saldo negativo é cheque especial?** Seis personas têm saldo médio negativo. O previsor trata o saldo consolidado como um número contínuo; o alerta de furo (#79) precisa decidir se o limiar é zero ou o fim do limite do cheque especial.
2. **Piso do MAPE.** R$ 100 é uma convenção; mudar com `--piso-mape`.
3. **Meta de 15% de MAPE**: com saldos perto de zero, propor ao grupo que a meta passe a ser em WAPE, ou em MAPE com piso, explicando a mudança.
