# Material da apresentação: medições e traces

## Prints

| Arquivo | O que mostra |
|---|---|
| `prints/mlflow-medicoes.png` | As 29 medições de `evals/homologacao/` no MLflow, uma execução por `resultado_*.json` |
| `prints/mlflow-classificador.png` | As 14 execuções do classificador de gastos, com o antes e o depois de cada mudança |
| `prints/optuna.png` | Os 30 ensaios de ajuste do classificador no Optuna |
| `prints/mlflow-traces.png` | Lista de traces da Elpis (perguntas de teste, dados sintéticos) |
| `prints/mlflow-trace-langgraph.png` | Um trace aberto: grafo de agentes, busca, rerank, modelo e checagem de citações |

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
