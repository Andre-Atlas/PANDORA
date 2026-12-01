# Forecast: análise exploratória do saldo diário

Período analisado: 2025-11-01 a 2026-07-31 (só meses de treino; os meses de teste ficam travados).
Valores em reais. Gerado por `pandora-ml forecast-eda`.

| persona | Grupo | Renda | CV renda | Saldo médio | Desvio | Tendência/mês | % dias < 0 | % dias |saldo| < 100 | Dia da maior entrada | Dias de pico de gasto | Autocorr. 7d | Autocorr. 30d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| antonio_67 | holdout_generalizacao | fixa | 0 | -530.13 | 1,326.03 | 123.69 | 0.601 | 0.018 | 2 (8x), 3 (1x) | 2, 15, 10 | -0.014 | 0.213 |
| carla_34 | validacao | fixa | 0 | -1,133.46 | 1,294.52 | 71.58 | 0.828 | 0.033 | 7 (7x), 3 (2x) | 6, 15, 10 | -0.062 | 0.162 |
| diego_24 | treino | variavel | 0.139 | -1,705.9 | 2,128.67 | 543.52 | 0.777 | 0.055 | 3 (2x), 5 (1x), 10 (1x) | 10, 15, 8 | 0.289 | -0.051 |
| fernanda_46 | treino | fixa | 0 | 5,416.33 | 7,198.19 | -2,637.17 | 0.293 | 0.022 | 5 (9x) | 10, 12, 8 | -0.175 | 0.388 |
| julia_31 | treino | fixa | 0 | -399.61 | 1,820.41 | -155.55 | 0.59 | 0.051 | 5 (9x) | 6, 10, 12 | -0.094 | 0.218 |
| lucas_19 | validacao | fixa | 0 | -381.7 | 737.95 | -92.13 | 0.678 | 0.048 | 5 (8x), 3 (1x) | 10, 19, 15 | -0.04 | 0.226 |
| mariana_28 | treino | variavel | 0.191 | -2,275.62 | 1,615.93 | 14.76 | 0.971 | 0.004 | 6 (2x), 14 (2x), 15 (1x) | 5, 10, 20 | 0.023 | 0.125 |
| patricia_53 | treino | fixa | 0.055 | -2,452.97 | 1,245.6 | -230.37 | 0.96 | 0.022 | 5 (9x) | 10, 5, 8 | -0.029 | 0.281 |
| rafael_39 | teste | fixa | 0.024 | 1,072.24 | 1,060.27 | 86.45 | 0.11 | 0.051 | 10 (9x) | 12, 10, 15 | 0.016 | 0.288 |
| rosangela_43 | holdout_generalizacao | variavel | 0.172 | -881.93 | 414.15 | 79.52 | 0.989 | 0.018 | 17 (9x) | 8, 14, 10 | -0.118 | 0.31 |

## Como ler

- **Renda fixa ou variável:** coeficiente de variação da renda mensal <= 0,10 conta como fixa.
- **Tendência/mês:** inclinação de uma reta ajustada ao saldo. Negativa = o saldo afunda com o tempo.
- **% dias |saldo| < 100:** dias em que o MAPE fica instável (divisão por quase zero).
- **Autocorrelação** das variações diárias do saldo: 7d mede ciclo semanal; 30d, ciclo mensal
  (salário, contas fixas, fatura).
