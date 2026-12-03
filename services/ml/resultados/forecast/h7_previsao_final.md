# H7 · Avaliação Final da Previsão de Caixa (`RF13`)

**Fonte:** `evals/homologacao/previsao.py` → `evals/homologacao/resultado_previsao.json`  
**Comparação:** `services/ml/resultados/forecast/baselines.md` (`pandora-ml forecast-backtest`)  
**Modelo avaliado:** `pandora_api.dominio.previsao.prever` (detecção de recorrentes + ETS semanal simples sobre fluxos residuais, faixa de 80% com `Z_80 = 1,2816`)

---

## 1. Resumo executivo e calibração da faixa de 80%

| Recorte | Janelas | MAPE saídas | MAPE entradas | Cobertura faixa 80% | WAPE saldo | MAPE saldo (`\|saldo\| ≥ R$ 100`) |
|---|---:|---:|---:|---:|---:|---:|
| Escopo (`2026-08-01`, 30d) | 3 | 26,39% | 11,02% | **94,44%** | 47,33% | 94,12% |
| Janela deslizante (30d) | 18 | 21,55% | 17,73% | **81,67%** | 69,69% | 183,96% |
| Horizonte 60d | 15 | 17,67% | 19,41% | **82,89%** | 107,45% | 271,55% |
| Horizonte 90d | 12 | 16,36% | 19,16% | **80,37%** | 147,47% | 329,40% |

- **Calibração da faixa de 80%:** Na janela deslizante (540 dias avaliados em 30d), a cobertura real da faixa `[inferior_centavos, superior_centavos]` é **81,67%** (82,89% em 60d e 80,37% em 90d), aderente ao alvo nominal de 80%.
- **Alerta de furo de caixa:** Nas 18 janelas avaliadas (`2026-05-01` a `2026-10-01`), todas as três personas do escopo (`carla_34`, `julia_31`, `mariana_28`) já iniciam o período com saldo negativo (`janelas_ja_negativas = 18`). O alerta disparou em 18/18 janelas (`alarmes_falsos = 0`), mas `furos_novos = 0` impede medir a antecedência de ≥ 15 dias em contas que começam no azul.

---

## 2. Comparação por persona e horizonte contra `baselines.md` (WAPE / MAPE de saldo diário)

> **Nota metodológica:** `baselines.md` avalia origens a cada 7 dias até `2026-07-31` (modo de desenvolvimento, treino/validação), enquanto `previsao.py` avalia origens mensais de `2026-05-01` a `2026-10-01` (6 origens em 30d, 5 em 60d, 4 em 90d). Em ambos os casos, o MAPE de saldo considera apenas dias com `|saldo| ≥ R$ 100`.

### 30 dias

| Persona | `prever` (WAPE / MAPE) | Cobertura 80% (`prever`) | `ingenuo` (`baselines.md`) | `sazonal_30` | `sazonal_mensal` | `ets` (`baselines.md`) |
|---|---:|---:|---:|---:|---:|---:|
| `carla_34` | 78,34% / 300,83% | 67,78% | 82,4% / 211,5% | 110,9% / 308,6% | 113,1% / 340,5% | **68,5% / 202,1%** |
| `julia_31` | 65,24% / 115,61% | 87,78% | 80,3% / 164,7% | 53,5% / 123,9% | **25,9% / 48,7%** | 64,7% / 120,3% |
| `mariana_28` | **63,96% / 133,23%** | 89,44% | 78,0% / 131,0% | 84,1% / 124,4% | 109,5% / 193,3% | 80,8% / 138,1% |

### 60 dias

| Persona | `prever` (WAPE / MAPE) | Cobertura 80% (`prever`) | `ingenuo` (`baselines.md`) | `sazonal_30` | `sazonal_mensal` | `ets` (`baselines.md`) |
|---|---:|---:|---:|---:|---:|---:|
| `carla_34` | 161,61% / 465,20% | 57,67% | 119,6% / 318,9% | **112,4% / 285,7%** | 182,2% / 486,6% | 113,7% / 331,2% |
| `julia_31` | 99,53% / 190,79% | 98,33% | 95,9% / 194,3% | 66,6% / 145,0% | **49,7% / 84,0%** | 87,8% / 180,4% |
| `mariana_28` | **68,24% / 157,77%** | 92,67% | 85,6% / 139,7% | 93,7% / 147,5% | 160,0% / 275,0% | 89,4% / 151,9% |

### 90 dias

| Persona | `prever` (WAPE / MAPE) | Cobertura 80% (`prever`) | `ingenuo` (`baselines.md`) | `sazonal_30` | `sazonal_mensal` | `ets` (`baselines.md`) |
|---|---:|---:|---:|---:|---:|---:|
| `carla_34` | 251,25% / 541,49% | 54,17% | 103,6% / 240,1% | **88,2% / 206,1%** | 236,7% / 571,8% | 118,8% / 284,7% |
| `julia_31` | 132,27% / 233,76% | 91,94% | 102,0% / 216,7% | 74,7% / 161,5% | **73,0% / 122,1%** | 112,1% / 245,2% |
| `mariana_28` | 85,57% / 210,28% | 95,00% | 78,8% / 126,5% | **77,8% / 125,5%** | 148,3% / 251,6% | 80,9% / 134,5% |

**Leitura por persona:**
- **`mariana_28` (renda variável MEI):** A separação de recorrentes + ETS semanal do `prever` supera todos os baselines de `baselines.md` em WAPE de saldo nos horizontes de 30d (**63,96%** vs 78,0% ingênuo / 80,8% ETS) e 60d (**68,24%** vs 85,6% ingênuo / 89,4% ETS), e fica em **85,57%** em 90d (próximo de `sazonal_30` 77,8% e `ets` 80,9%), mantendo cobertura de 89,44%–95,00%.
- **`julia_31` (renda fixa):** Em 30d, `prever` (65,24% WAPE) fica próximo do `ets` (64,7%) e melhor que `ingenuo` (80,3%), com cobertura de 87,78%–98,33%. `sazonal_mensal` lidera nessa persona em `baselines.md` por repetir o ciclo mensal exato de entradas/contas fixas.
- **`carla_34` (renda fixa com entrada atípica em jun/2026):** Em `2026-06-01`, `entradas_reais = R$ 6.309,00` contra o padrão de `R$ 2.850,00`, elevando o erro de entradas em junho (47,20%) e julho (133,60%, quando o modelo propaga a entrada extra) e derrubando a cobertura da faixa de 80% nessas duas janelas para 6,67% (média de 67,78% em 30d).

---

## 3. Piso de ruído (18,8%), MAPE × WAPE e limitações dos dados sintéticos

1. **Piso de ruído intrínseco de 18,79% (~18,8%):**  
   A função `piso_de_ruido` em `evals/homologacao/previsao.py` calcula o MAPE de um previsor oráculo que conhece de antemão a média exata das saídas reais futuras de cada persona nas 6 janelas de 30 dias. Esse piso é **18,79%** — acima da meta de **15%** definida em `docs/escopo/06-metricas-e-validacoes.md`. Como nenhum previsor causal (que só enxerga o passado) consegue superar de forma sustentada a variância inerente ao próprio gerador sintético, a meta de MAPE ≤ 15% não é alcançável nesta massa sintética sem alterar os dados ou o modelo artificialmente. Os resultados são relatados sem ajustes.

2. **MAPE × WAPE no saldo diário:**  
   No saldo diário, o valor real passa frequentemente perto de zero (conforme `eda.md`, até 5,5% dos dias têm `|saldo| < R$ 100`), o que faz o MAPE (`mean(|erro| / |real|)`) explodir mesmo com o piso de R$ 100 (ex.: **183,96% MAPE** contra **69,69% WAPE** na janela deslizante de 30d; **300,83% MAPE** contra **78,34% WAPE** em `carla_34`). Por esse motivo, o **WAPE** (`sum(|erro|) / sum(|real|)`) é a métrica adequada para avaliar a trajetória de saldo diário, enquanto o MAPE de fluxos agregados (`saídas` e `entradas` em 30d) evita a divisão por saldo próximo de zero, mas permanece limitado pelo piso de ruído de 18,79% do gerador sintético.

3. **Dados sintéticos e validação de antecedência:**  
   Além da dispersão estocástica elevada nas saídas, as três personas do escopo iniciam todas as 18 janelas no vermelho (`saldo_na_origem_centavos < 0`). A validação final da meta de MAPE ≤ 15% e da antecedência de ≥ 15 dias em contas que entram no vermelho após a origem depende de dados reais de extrato bancário.
