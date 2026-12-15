"""Resume os traces da Elpis gravados no MLflow local: onde o tempo vai, que caminho o grafo faz, o que o modelo gasta.

Só imprime números agregados. Nenhuma pergunta, trecho ou resposta sai daqui, porque os traces guardam o que
as pessoas escreveram e o repositório é público.

    python3 evals/homologacao/analisar_traces.py services/rag/data/mlflow/mlflow.db
"""

from __future__ import annotations

import collections
import json
import sqlite3
import statistics
import sys

AGENTES = ("estrategista", "coach", "analista", "guardiao", "educador")


def resumo(nome: str, valores: list[float]) -> str:
    ordenados = sorted(valores)
    p95 = ordenados[round(0.95 * (len(ordenados) - 1))]
    return f"{nome:28s} n={len(valores):4d}  mediana={statistics.median(valores):6.2f}s  p95={p95:6.2f}s"


def main(caminho: str) -> None:
    banco = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
    total = dict(banco.execute("SELECT request_id, execution_time_ms / 1000.0 FROM trace_info"))
    spans: dict[str, list[tuple[str, float, str]]] = collections.defaultdict(list)
    for trace, nome, duracao, conteudo in banco.execute(
        "SELECT trace_id, name, duration_ns / 1e9, content FROM spans"
    ):
        spans[trace].append((nome, duracao or 0.0, conteudo))

    print(f"{len(total)} traces")
    print(resumo("total", list(total.values())))
    for nome in ("recuperacao", "rerank", "llm", "orquestrador_planejar", "educador"):
        valores = [d for t in total for n, d, _ in spans[t] if n == nome]
        if valores:
            print(resumo(nome, valores))
    for nome in ("recuperacao", "llm"):
        fatias = [sum(d for n, d, _ in spans[t] if n == nome) / total[t] for t in total if total[t]]
        print(f"fatia média do tempo em {nome}: {100 * statistics.mean(fatias):.0f}%")
    print("sem chamada ao modelo:", sum(all(n != "llm" for n, _, _ in spans[t]) for t in total))

    caminhos = collections.Counter(
        "+".join(a for a in AGENTES if any(n == a for n, _, _ in spans[t]))
        for t in total
        if any(n == "LangGraph" for n, _, _ in spans[t])
    )
    for agentes, quantos in caminhos.most_common():
        print(f"caminho {agentes or '(nenhum agente)'}: {quantos}")

    por_modelo: dict[str, list[tuple[float, float, float]]] = collections.defaultdict(list)
    for t in total:
        for nome, duracao, conteudo in spans[t]:
            if nome != "llm":
                continue
            atributos = json.loads(conteudo)["attributes"]
            modelo = json.loads(atributos.get("mlflow.spanInputs", "{}")).get("modelo", "?")
            entrada, saida = (float(json.loads(atributos.get(k, "0"))) for k in ("tokens_in", "tokens_out"))
            por_modelo[modelo].append((duracao, entrada, saida))
    for modelo, chamadas in sorted(por_modelo.items()):
        print(resumo(f"llm {modelo}", [d for d, _, _ in chamadas]))
        print(
            f"  tokens: entrada {statistics.median(e for _, e, _ in chamadas):.0f}, "
            f"saída {statistics.median(s for _, _, s in chamadas):.0f}, "
            f"{statistics.median(s / d for d, _, s in chamadas if d):.1f} tokens/s"
        )


if __name__ == "__main__":
    main(sys.argv[1])
