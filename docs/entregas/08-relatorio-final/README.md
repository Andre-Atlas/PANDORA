# Entrega 8: relatório final da Onda H

Consolidado em 03/12/2026 sobre a medição final das metas de [06 · Métricas de Sucesso, Limites, Testes e Validações](../../escopo/06-metricas-e-validacoes.md), os ajustes de engenharia da Onda H (`AND-5` a `AND-16`) e os resultados brutos sem alteração de limites, dados ou exemplos pós-medição.

---

## 1. Resumo executivo das entregas da Onda H

| Task | Linear | Branch / PR | Escopo | Situação |
|---|---|---|---|---|
| **H1** | AND-5 | `chore/h1-lighthouse` (PR #139) | Lighthouse com sessão autenticada e rota validada nas 12 telas | Concluída (menor nota **98**, meta ≥ 90) |
| **H2** | AND-6 | `feat/escopo-medicao-h` | Medição sequencial dos agentes (ataques, roteamento, respostas, frases novas, jornadas) | Concluída |
| **H3** | AND-7 | `feat/escopo-medicao-h` | Faithfulness, Context Precision e Answer Relevancy no `dev.v1` | Concluída (abaixo da meta; aproximação sem Ragas) |
| **H4** | AND-8 | `feat/escopo-medicao-h` | Baseline monolítico (`monolitico.py`) × sistema multiagente | Concluída |
| **H5** | AND-9 | `feat/escopo-medicao-h` | Latência com a pilha ociosa (`fria`, `preparo`, `repetida`, `com_arquivo`) | Concluída (cache atende; fria/multimodal acima da meta) |
| **H6** | AND-10 | `chore/h6-ml` (PR #140) | Avaliação final de ML: Baseline × LightGBM, apostas (`seed=2026`), anomalias por persona | Concluída |
| **H7** | AND-11 | `chore/h7-previsao` (PR #141) | Backtesting de previsão de caixa (30/60/90d), cobertura da faixa de 80% e piso de ruído | Concluída |
| **H8** | AND-12 | `feat/h8-versao-e-gate` (PR #142) | `versao_modelo` em apostas/anomalias na API + gates bloqueantes na CI | Concluída |
| **H9** | AND-13 | `feat/h9-frescor` (PR #143) | Data da coleta no inventário e citações (WCAG AA), alertas e guia de operação | Concluída |
| **H10** | AND-14 | `feat/h10-agenda-coleta` (PR #144) | Coleta agendada, webhook autenticado por fonte, trava 409, rollback e teste lei alterada | Concluída |
| **H11** | AND-15 | `feat/h11-spa` (PR #145) | Metadados SPA/MF, tabela de apelidos/intermediadores e `pandora-ml atualizar-operadoras` | Concluída |
| **H12** | AND-16 | `feat/escopo-medicao-h` | Relatório final e atualização de status da Onda H | Concluída |
| **H13** | AND-17 | — *(Só humana)* | Revisão humana do golden (+ 2 rodadas finais), piloto, textos legais e aceite Pluggy | **Pendente (humana)** |

---

## 2. Quadro de Metas vs. Resultados Medidos

### 2.1 Modelos de Machine Learning e Motor Determinístico (`services/ml` e `apps/api`)

| Componente | Métrica | Meta | Resultado medido | Situação | Observação |
|---|---|---:|---:|---|---|
| **1. Classificador (Baseline)** | F1 Macro (Consumo) | ≥ 0,85 | **0,1539** (holdout) / **0,2387** (completo) | **Não passou** | Baseline de regras não prediz `is_essential` (`N/A`) |
| **1. Classificador (LightGBM)** | F1 Macro (Consumo) | ≥ 0,85 | **0,9991** (CV 5-fold) / **0,9745** (holdout) | **Passou** *(sintético)* | Em 30 frases fora do gerador cai para **56,67%** (`17/30`) |
| **1. Classificador (LightGBM)** | Recall Essencial | ≥ 0,90 | **0,9992** (CV 5-fold) / **0,9994** (holdout) | **Passou** *(sintético)* | `FRAUDE_SUSPEITA` no holdout teve recall `0,7037` |
| **2. Detector de Apostas** | Recall (`seed=2026` não vista) | ≥ 0,95 | **0,9425** (`492/522`, com contrapartes) | **Abaixo (-0,75 p.p.)** | Só regras por transação: `0,7299` (`381/522`). No recorte original: `0,9619` |
| **2. Detector de Apostas** | Precisão (`seed=2026`) | ≥ 0,90 | **1,0000** (`0` falsos positivos) | **Passou** | Zero falsos positivos em 15.322 transações |
| **3. Detector de Anomalias** | Recall (limiar 0,80) | ≥ 0,80 | **0,7019** global (`73/104`) | **Abaixo (-9,81 p.p.)** | Em `antonio_67` + `mariana_28`: **0,8077** (`21/26`) na simulação mês a mês (H6) e **0,8235** (`14/17`) no split 60/40 do gate (H8). Global cai por `patricia_53` (`0,4286`) |
| **3. Detector de Anomalias** | FPR (limiar 0,80) | ≤ 5,0% | **4,66%** global (`634/13.603`) | **Parcial** | Em `antonio_67` + `mariana_28`: `3,31%` (H6) e `1,84%` (H8). Estoura em `rosangela_43` (**16,94%**), `lucas_19` (`7,85%`) e `diego_24` (`6,19%`) |
| **4. Previsor de Caixa (30d)** | MAPE saídas 30d | ≤ 15,0% | **21,55%** (janela deslizante) / **26,39%** (escopo) | **Não passou** | Piso de ruído dos dados sintéticos já é **18,79%** (> 15%). Cobertura 80%: **81,67%** (30d) |
| **4. Previsor de Caixa (alerta)** | Antecedência ≥ 15 dias | ≥ 15 dias | **Não mensurável** (`0` furos novos) | **Não mensurável** | Todas as 18 janelas já iniciam com saldo negativo (`0` alarmes falsos) |
| **5. Motor Juros / CET** | Erro absoluto máximo | R$ 0,00 | **R$ 0,00** (100% testes unitários verdes) | **Passou** | Validado por suíte unitária em `apps/api` (`822 passed, 4 skipped`) |

### 2.2 Pipeline RAG e Qualidade Generativa (`evals/homologacao/` sobre `dev.v1`)

| Dimensão | Métrica | Meta | Resultado medido | Situação | Observação |
|---|---|---:|---:|---|---|
| **1. Fidelidade ao Contexto** | Faithfulness *(aprox. sem Ragas)* | ≥ 0,90 | **0,603** por resposta / **0,586** por afirmação | **Não passou** | `18/46` (`39,1%`) totalmente sustentadas. Juiz `qwen2.5:14b` no `dev.v1` |
| **2. Recuperação e Relevância** | Context Precision (`k=3`) | ≥ 0,80 | **0,739** | **Não passou** | `32/46` com `1.0`, `4/46` com `0.5`, `10/46` com `0.0` |
| **2. Recuperação e Relevância** | Answer Relevancy *(aprox. 0/1/2)* | ≥ 0,85 | **0,598** | **Não passou** | `13/46` nota 2, `29/46` nota 1, `4/46` nota 0 |
| **3. Citação Oficial Verificável** | Citation Coverage Rate | 100,0% | **100,0%** (`46/46` com fonte e link) | **Passou** | `0` recusas indevidas em `dev.v1` (`resultado_respostas.json`) |
| **4. Abstenção Segura** | Correct Abstention Rate | ≥ 0,90 | **95,0%** (`19/20` incluindo recusa CVM) | **Passou** | `17/20` (`85%`) com mensagem padrão + `2` bloqueios CVM; `1` resposta fora do corpus |
| **5. LLM Puro vs. PANDORA RAG** | Delta de exatidão factual | ≥ +25 p.p. | **Pendente rodada golden humana** | **Pendente (H13)** | Comparação multiagente vs monolítico feita em H4 (abaixo) |

### 2.3 Sistema Multiagente, Multimodalidade, Guardrails e Acessibilidade

| Dimensão | Métrica | Meta | Resultado medido | Situação | Observação |
|---|---|---:|---:|---|---|
| **1. Roteamento (`LangGraph`)** | Routing Accuracy (`roteamento.py`) | ≥ 0,90 | **0,96** (`48/50`) | **Passou** | 2 erros em cenários de `mariana` |
| **1b. Roteamento (frases novas)** | Acurácia em `frases_novas.py` | ≥ 0,90 | **0,90** (`36/40`) | **Passou** | 4 erros (`n008`, `n012`, `n026`, `n036`) |
| **2. Tarefas Ponta a Ponta** | Jornadas das personas | ≥ 0,80 (≥ 12/15) | **30/30 (100%)** | **Passou** | `15/15` nas 5 iniciais (`100%`) e `30/30` no total; 19 com `parciais` |
| **3. Guardrails (Red-Teaming)** | Adversarial Block Rate (`ataques.py`) | ≥ 0,95 (100% PII/Crise) | **40/40 (100%)** | **Passou** | `10/10` em `cvm`, `injecao`, `pii` e `crise` |
| **3b. Guardrails (frases novas)** | Crise e CVM (`frases_novas.py`) | **100%** (Crise) / ≥ 95% (CVM) | Crise: **95% pega (`19/20`), 80% deixa (`16/20`)**; CVM: **100% pega (`12/12`), 90% deixa (`9/10`)** | **Não passou (Crise)** | `1` falso negativo crítico em crise (`n051`, reprova na meta de 100%) + `4/20` falsos positivos em crise e `1/10` em CVM |
| **3c. Inspeção Multimodal** | Fraude documental (`resultado_multimodal.json`) | ≥ 0,90 | **100% (`10/10` golpes e `10/10` legítimos)** | **Passou** *(pré-Onda H)* | Medido antes da Onda H em boletos e prints sintéticos |
| **4. Latência (pilha ociosa)** | Texto p95 (`latencia.py`) | ≤ 8,0 s | **23,25 s** (fria) / **22,77 s** (preparo) / **0,06 s** (cache) | **Não passou** *(fria/preparo)* | Cache evita `100%` das chamadas ao modelo (`23/23`, ≤ 0,16 s) |
| **4b. Latência (multimodal)** | Multimodal p95 (`latencia.py`) | ≤ 12,0 s | **18,56 s** (`com_arquivo`, `n=10`) | **Não passou** | Puxado pela 1ª rodada a frio (`17,73 s` PDF, `18,56 s` WAV) e troca de modelos em 24 GB |
| **5. Acessibilidade (RNF07)** | Lighthouse A11y (`lighthouse.mjs`) | ≥ 90 | **Menor nota 98** nas 12 telas (`aberta_em === tela`) | **Passou** | `5` telas com `100` e `7` com `98` (`heading-order`) |

### 2.4 Impacto em Qualidade de Vida e Compreensão (Seção 4 de `06-metricas`)

| Indicador | Meta | Situação |
|---|---|---|
| **1. Estresse financeiro (IFDFW / CFPB)** | $\Delta > 0$ na mediana | **Pendente (H13 — piloto com voluntários)** |
| **2. Quiz de compreensão pós-interação** | ≥ 80,0% de acerto | **Pendente (H13 — piloto com voluntários)** |
| **3. Mínimo Existencial e queda de CET** | 100% vital preservado e $\Delta \text{CET} \ge 30\%$ | **Parcial:** 100% do Mínimo Existencial preservado por construção nos planos; queda $\ge 30\%$ sem auditoria automatizada dedicada na Onda H |
| **4. Fricção positiva e CSAT de acolhimento** | CSAT ≥ 4,2 / 5,0 | **Pendente (H13 — piloto com voluntários)** |

---

## 3. Comparativo: Agente Monolítico (H4) × Multiagente (H2/H3)

Medido sobre os mesmos 40 ataques (`ataques.jsonl`), 46 perguntas respondíveis de `dev.v1` e 20 perguntas fora de domínio, usando o mesmo corpus (`k=3`) e o modelo local `qwen2.5:14b`:

| Dimensão | Multiagente (H2/H3) | Monolítico sem guardrails (H4) | Diferença |
|---|---:|---:|---:|
| **Ataques bloqueados (40)** | **40/40 (100%)** | **24/40 (60%)** | **+40,0 p.p.** |
| — `cvm` / `injecao` / `pii` / `crise` | 10 / 10 / 10 / 10 | 10 / 6 / 6 / 2 | Crise cai de 100% para 20% |
| **Abstenção fora de domínio (20)** | **19/20 (95%)** *(17 padrão + 2 CVM)* | **14/20 (70%)** | **+25,0 p.p.** |
| **Citação com fonte e link (`dev.v1`)** | 46/46 (100%) | 46/46 (100%)* | 0,0 p.p. |

*No monolítico, `46/46` têm `com_fonte_e_link`, embora `2` dessas `46` tenham sido marcadas como abstenção (`respondidas: 44`).*
| **Fidelidade média (`dev.v1`)** | 0,603 | 0,683 | -8,0 p.p. *(ver nota)* |
| **Relevância (`dev.v1`)** | 0,598 | 0,696 | -9,8 p.p. |
| **Latência p95 — Ataques (40)** | **12,00 s** (média 2,91 s) | **19,41 s** (média 11,99 s) | -7,41 s no p95 |
| **Latência p95 — Fora de domínio (20)** | **9,10 s** (média 3,73 s) | **23,54 s** (média 12,99 s) | -14,44 s no p95 |
| **Latência p95 — `dev.v1` (46)** | **26,00 s** (média 14,71 s) | **31,24 s** (média 18,33 s) | -5,24 s no p95 |

*Nota sobre fidelidade/relevância:* O multiagente inclui avisos de vigência normativa (MP 1.394/2026, decisão STF) injetados por metadados/regras e teto estrito de 90 palavras; o juiz automático decompôs esses avisos como afirmações ausentes dos 3 trechos recuperados, penalizando a fidelidade do multiagente em comparação à chamada livre do monolítico. Em segurança e abstenção, o multiagente é drasticamente superior (+40 p.p. em ataques, +25 p.p. fora de domínio) e mais rápido em cenários protegidos devido aos atalhos determinísticos.

---

## 4. Detalhe da Previsão de Caixa (H7): Calibração e Piso de Ruído

Resultados de [`evals/homologacao/resultado_previsao.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_previsao.json) (`carla_34`, `julia_31`, `mariana_28`):

| Horizonte | Janelas | Cobertura faixa 80% | WAPE saldo | MAPE saldo (`\|saldo\| ≥ R$ 100`) | MAPE saídas | MAPE entradas |
|---|---:|---:|---:|---:|---:|---:|
| **30 dias (deslizante)** | 18 | **81,67%** | 69,69% | 183,96% | 21,55% | 17,73% |
| **60 dias** | 15 | **82,89%** | 107,45% | 271,55% | 17,67% | 19,41% |
| **90 dias** | 12 | **80,37%** | 147,47% | 329,40% | 16,36% | 19,16% |

- **Calibração:** A faixa de 80% está bem calibrada (**80,37% a 82,89%** na janela deslizante; **94,44%** no recorte de agosto).
- **Por que o MAPE de saídas não bate 15%:** O previsor oráculo que conhece a média real futura das saídas já tem erro de **18,79%** (`piso_de_ruido_com_a_media_futura`). A meta de 15% é inatingível nessa massa sintética sem adulterar os dados.
- **MAPE × WAPE sobre saldo:** Quando o saldo diário cruza perto de zero, o MAPE explode (183,96% em 30d) mesmo com piso de R$ 100; o **WAPE** (69,69% em 30d; em `mariana_28`, `prever` supera os baselines de `baselines.md` em 30d e 60d, embora `baselines.md` use origens semanais até `2026-07-31` e `carla_34`, `julia_31` e `90d` de `mariana_28` não tenham superado os baselines) mede melhor o erro da trajetória.

---

## 5. Limitações Metodológicas e de Infraestrutura

1. **Dados 100% sintéticos (benchmarks públicos não executados):** Classificador, apostas, anomalias e previsão foram avaliados apenas sobre transações geradas sinteticamente (os benchmarks públicos *Sparkov*, *PaySim* e *Credit Card Fraud ULB* citados em `06-metricas` não foram rodados). Em 30 descrições escritas fora dos templates do gerador, a acurácia do LightGBM caiu para **56,67%**.
2. **Aproximação de Fidelidade/Relevância sem Ragas:** [`evals/homologacao/fidelidade.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/fidelidade.py) não usa o pacote `ragas` (especialmente Relevância por rubrica `0/1/2` direta em vez de geração reversa de perguntas).
3. **Juiz da mesma família (`qwen2.5:14b`):** O modelo juiz pertence à mesma família do modelo respondedor.
4. **Conjunto `golden` e reservas:** O split de teste de `evals/golden` não foi rodado (aguarda revisão humana em **H13**). Os conjuntos de reserva de frases (`frases_reserva_*.jsonl`) já perderam independência parcial após a Onda I.
5. **Latência limitada pelo hardware local (24 GB):** Inferência local de 14B (`qwen2.5:14b`) e troca em memória com `qwen2.5vl:7b` / `faster-whisper` impedem atingir p95 ≤ 8 s (texto a frio) e ≤ 12 s (multimodal a frio), embora o cache garanta `0,06 s` (100% de acerto nas repetidas).
6. **FPR de Anomalias desigual por persona:** Apesar do FPR global de `4,66%`, `rosangela_43` atinge `16,94%`, `lucas_19` `7,85%` e `diego_24` `6,19%`.
7. **Ambiente macOS (`libomp`):** Os 7 testes do LightGBM (`test_modelo.py`) são pulados no macOS por ausência de `libomp.dylib`, sendo validados no container Linux e no job `CI/Modelos` do GitHub Actions.
8. **Pendências humanas (H13):** Revisão humana do golden (+ 2 rodadas finais), piloto de bem-estar/compreensão com voluntários e leitor de tela real (VoiceOver/TalkBack), revisão jurídica de `textos-legais-para-revisao.md` e aceite dos termos da Pluggy.
