# Avaliação Final de ML — Task H6 (AND-10)

- **Branch:** `chore/h6-ml`
- **Executado em:** 2026-12-02
- **Restrição:** nenhum modelo treinado, dado de treino ou limiar foi alterado.

## 1. Classificador (RF02)

### Resumo Comparativo (Baseline vs LightGBM)

| Modelo | Recorte | Linhas | F1 Macro (Consumo) | F1 Macro (Todas) | Recall Essencial |
|---|---|---:|---:|---:|---:|
| Baseline (`baseline.py`) | Dataset completo | 15400 | 0.2387 | 0.3758 | N/A (não prediz) |
| Baseline (`baseline.py`) | Holdout (com MCC) | 2337 | 0.1539 | 0.3063 | N/A (não prediz) |
| Baseline (`baseline.py`) | Holdout (sem MCC) | 2337 | 0.1539 | 0.2949 | N/A (não prediz) |
| LightGBM | Validação cruzada 5-fold | 15400 | 0.9991 | 0.9991 | 0.9992 |
| LightGBM | Holdout (com MCC) | 2337 | 0.9745 | 0.9574 | 0.9994 |
| LightGBM | Holdout (sem MCC) | 2337 | 0.9745 | 0.9574 | 0.9994 |

- **Frases fora do gerador (LightGBM):** 30 frases, acurácia **0.5667** (13 erros).
- **Matrizes de confusão completas** (9 categorias de consumo e todas as categorias): registradas em `services/ml/resultados/h6_avaliacao_final.json`.

## 2. Detector de Apostas (RF04) — Semente Independente (`seed=2026`)

- **Total de transações:** 15322 | **Apostas verdadeiras:** 522

| Camada | Recall (meta >= 0,95) | Precisão (meta >= 0,90) | VP | FP | FN |
|---|---:|---:|---:|---:|---:|
| Regras por transação | 0.7299 | 1.0 | 381 | 0 | 141 |
| Regras + contrapartes (rajada noturna) | 0.9425 | 1.0 | 492 | 0 | 30 |

## 3. Detector de Anomalias (RF11) — FPR por Persona (Simulação Mês a Mês)

- **Limiar:** `0.8` | **Global:** FPR = **4.66%** (634 FP / 13603 não-fraudes), Recall = **0.7019** (73/104)

| Persona | Saídas Avaliadas | Fraudes Verdadeiras | TP | FP | TN | FN | FPR (%) | Recall | Precisão |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `rosangela_43` | 670 | 3 | 3 | 113 | 554 | 0 | 16.94% | 1.0 | 0.0259 |
| `lucas_19` | 904 | 12 | 12 | 70 | 822 | 0 | 7.85% | 1.0 | 0.1463 |
| `diego_24` | 2301 | 8 | 7 | 142 | 2151 | 1 | 6.19% | 0.875 | 0.047 |
| `rafael_39` | 1129 | 4 | 4 | 48 | 1077 | 0 | 4.27% | 1.0 | 0.0769 |
| `mariana_28` | 1454 | 4 | 4 | 60 | 1390 | 0 | 4.14% | 1.0 | 0.0625 |
| `carla_34` | 1139 | 9 | 6 | 43 | 1087 | 3 | 3.81% | 0.6667 | 0.1224 |
| `julia_31` | 1494 | 5 | 3 | 54 | 1435 | 2 | 3.63% | 0.6 | 0.0526 |
| `antonio_67` | 1320 | 22 | 17 | 31 | 1267 | 5 | 2.39% | 0.7727 | 0.3542 |
| `patricia_53` | 1984 | 35 | 15 | 44 | 1905 | 20 | 2.26% | 0.4286 | 0.2542 |
| `fernanda_46` | 1312 | 2 | 2 | 29 | 1281 | 0 | 2.21% | 1.0 | 0.0645 |

## 4. Testes e Lint

- **pytest (host macOS):** `96 passed, 7 skipped in 10.64s (test_modelo.py pulado por ausência de libomp.dylib no host macOS)`
- **ruff check .:** `ruff ausente no pyproject.toml de services/ml; rodando ruff de apps/api/.venv encontrou 146 erros pré-existentes em services/ml`
