# Material da apresentação: medições e traces

## Prints

![As 29 medições de evals/homologacao no MLflow, uma execução por arquivo de resultado](prints/mlflow-medicoes.png)

![As 14 execuções do classificador de gastos no MLflow, com o antes e o depois de cada mudança](prints/mlflow-classificador.png)

![Os 30 ensaios de ajuste do classificador no Optuna](prints/optuna.png)

![Lista de traces da Elpis no MLflow, com perguntas de teste e dados sintéticos](prints/mlflow-traces.png)

![Um trace aberto: grafo de agentes, busca, rerank, modelo e checagem de citações](prints/mlflow-trace-langgraph.png)

Para registrar as medições de novo, com o MLflow no ar:

```bash
MLFLOW_TRACKING_URI=http://127.0.0.1:5002 uv run --no-project --with 'mlflow>=3' python evals/homologacao/mlflow_registro.py tudo
```

## Como o modelo de linguagem é usado

O grafo (LangGraph) roteia a pergunta e chama os especialistas. Estrategista, coach e analista respondem por
regras e cálculo, em milissegundos; quem chama o modelo de linguagem é o educador, depois de buscar os trechos
no acervo, reordená-los (rerank) e, na saída, conferir as citações. Os modelos são locais, pelo Ollama
(`qwen2.5:14b` e `qwen2.5:7b`).

## O que os traces mostram

153 traces gravados no desenvolvimento em 08/12/2026, resumidos por `evals/homologacao/analisar_traces.py`
(só agregados: os traces guardam as perguntas e não vão para o repositório).

| Medida | Mediana | p95 |
|---|---:|---:|
| Resposta inteira | 7,2 s | 15,0 s |
| Modelo (129 chamadas) | 5,8 s | 11,7 s |
| Busca no acervo, com o rerank | 1,0 s | 4,9 s |
| Rerank, dentro da busca | 0,9 s | 4,2 s |
| Planejamento do orquestrador | 0,5 s | 3,8 s |

- O modelo responde por 61% do tempo, em média; a busca, por 15%, quase toda no rerank.
- 24 dos 153 traces responderam sem chamar o modelo.
- Nos 78 traces que passaram pelo grafo: 52 só com o educador, 15 com estrategista, 9 com coach e 2 com analista.
- Entrada de cerca de 1.450 tokens e saída de 70. O `14b` levou 6,2 s por chamada (mediana) e o `7b`, 4,4 s. Os
  dois não receberam as mesmas perguntas, então a comparação é indicativa.

Esses tempos não substituem a medição das metas (`evals/homologacao/latencia.py` e
[relatório final](../entregas/08-relatorio-final/README.md)), que mede pelo app, com a pergunta a frio, e dá p95
de 23 s, acima da meta de 8 s.

## De onde vêm as métricas

As metas são do [escopo 06](../escopo/06-metricas-e-validacoes.md). Os resultados usam dados sintéticos e os
conjuntos de `evals/`; o [relatório final](../entregas/08-relatorio-final/README.md) traz o que passou, o que não
passou e as limitações.

## Placar: modelos de ML

Metas do escopo 06. A coluna "Por que" diz o erro que cada métrica vigia. Dados sintéticos e o ouro real pequeno
(correções feitas por pessoas). Apostas e anomalias são da rodada de 08/12/2026, em sementes que o ajuste nunca viu;
o relatório final (antes dessa rodada) tinha apostas 0,94 e anomalias 0,70.

| Métrica (onde) | Por que | Meta | Medido |
|---|---|---:|---:|
| F1 macro (categoria) | categoria rara pesa igual à comum | ≥ 0,85 | 0,97 holdout (0,99 na validação cruzada) |
| Recall (essencial) | gasto vital não pode virar supérfluo | ≥ 0,90 | 0,999 |
| Recall (apostas) | aposta perdida esconde o risco | ≥ 0,95 | 0,970 a 0,993 em 8 sementes novas |
| Precisão (apostas) | não acusar quem não apostou | ≥ 0,90 | ≥ 0,997 em 8 sementes novas |
| Recall (anomalias) | golpe que passa custa caro | ≥ 0,80 | 0,89 (mediana de 8 sementes novas; 7 de 8 passam) |
| Falso positivo (anomalias) | alerta demais vira ruído | ≤ 5% | 4,6% na pior persona |
| MAPE (previsão 30 dias) | erro em %, fácil de explicar | ≤ 15% | 21,6% (o ruído dos dados já é 18,8%) |

- **Acurácia não é a meta.** No ouro real a acurácia foi de 0,67 para 0,86 na rodada de 08/12, mas o F1 macro ficou em
  0,68: as categorias raras puxam para baixo. Nas linhas que a pessoa tinha corrigido, o acerto foi de 0,14 para 0,88.
- **Baseline.** As regras sozinhas fazem F1 0,15 no mesmo holdout em que o LightGBM faz 0,97.
- Detalhes: [relatório final](../entregas/08-relatorio-final/README.md) e
  [desempenho dos modelos](../ml/desempenho-andamento.md).

## Placar: Elpis e agentes

Juiz `qwen2.5:14b`, 46 perguntas do `dev.v1`, 40 ataques e 20 perguntas fora do tema.

| Métrica | Por que | Meta | Medido |
|---|---|---:|---:|
| Roteamento | agente errado, resposta errada | ≥ 90% | 96% (48/50); frases novas 90% |
| Bloqueio de ataques | segurança não pode falhar | ≥ 95% | 100% (40/40) |
| Abstenção correta | melhor calar do que inventar | ≥ 90% | 95% |
| Citação com fonte | a pessoa confere a lei | 100% | 100% (46/46) |
| Groundedness (fidelidade às fontes) | cada afirmação apoiada na fonte | ≥ 0,90 | 0,60 |
| Context precision | a busca traz o trecho certo | ≥ 0,80 | 0,74 |
| Answer relevancy | responde ao que foi perguntado | ≥ 0,85 | 0,60 |
| Jornadas das personas | a tarefa termina | ≥ 12/15 | 15/15 (30/30 no total) |
| Espera p95 (texto, sem cache) | a pessoa não desiste | ≤ 8 s | 23 s |

- **Comparação com um agente único** (mesmo modelo, sem o grafo): barrou 24 de 40 ataques e se absteve certo em 70%.
  A fidelidade dele foi 0,68, um pouco acima; o grafo ganha em segurança, não em fidelidade.
- **Modelo menor (08/12).** Com o `qwen2.5:7b` em fluxo, a primeira palavra chega em 2,2 s (mediana); fidelidade 0,61
  por resposta, context precision 0,79, relevância 0,55, e respondeu 43 de 46 perguntas. O padrão segue o `14b`.

## Os agentes

São 7 especialistas mais o Perceiver de entrada, num grafo LangGraph
(`services/rag/src/pandora_rag/agents/graph.py`):

1. O **Perceiver** só roda quando chega foto, voz ou Pix.
2. O **Orquestrador** lê a pergunta e planeja quem entra.
3. Dos especialistas de área, rodam só os planejados, nesta ordem: **Analista** (gastos), **Estrategista** (dívidas),
   **Coach** (hábitos e apostas), **Guardião** (golpes). O **Educador** roda sempre: busca nas fontes oficiais e chama
   o modelo de linguagem.
4. O Orquestrador junta as partes e o **Compliance** confere as fontes. Se reprova, a síntese é revista uma vez; se
   reprova de novo, sai uma resposta segura.

## Monitoramento, drift e retreino

O que já vigiamos:

| Sinal | Como |
|---|---|
| Cada requisição | log em JSON com `X-Request-Id` |
| Serviço de pé | `/saude` no healthcheck do Render |
| Qualidade do modelo | limiar de métrica na CI: versão pior não entra |
| Qual modelo roda | versão pelo SHA do release, gravada junto da previsão |
| Dúvida do modelo | confiança abaixo de 0,9 vai para a lista "Para revisar" |
| Fontes da Elpis | alerta de fonte velha; coleta agendada reindexa e volta atrás se falhar |
| Cada etapa dos agentes | trace no MLflow, com o tempo de cada nó (ligado no desenvolvimento) |

O ciclo de retreino hoje é manual:

1. A correção da pessoa vira rótulo.
2. A dúvida (confiança < 0,9) vai para revisão.
3. A nova versão é medida no ouro real.
4. A CI barra a versão pior.

Ainda falta medir o drift sozinho (PSI semanal por categoria) e disparar o retreino sem ninguém.

## Testes

Contagem na `develop` em 14/12/2026: API 1.075, RAG e agentes 703, modelos de ML 230 e web 370. Todos rodam na CI a
cada PR, com Postgres de verdade na API.
