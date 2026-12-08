"""Ragas de verdade, com juiz local: fidelidade, relevância da resposta, precisão e recall do contexto no dev.

Substitui a aproximação de `fidelidade.py`. Tudo roda na máquina: o juiz é o `qwen2.5:14b` no Ollama e os
embeddings da relevância são o bge-m3 da própria busca. A telemetria do ragas fica desligada
(`RAGAS_DO_NOT_TRACK=true`). Só o conjunto de desenvolvimento (`golden/dev.v1.jsonl`): o golden não é gasto.

A busca e a geração rodam no próprio processo (as mesmas funções do serviço: `Retriever.buscar` e
`answer.responder`), para os trechos completos irem ao juiz e para dar para variar k, modelo, pesos do RRF,
`k_rerank` e a checagem de citações sem subir outro serviço.

- **fidelidade** (Faithfulness): afirmações da resposta sustentadas pelos trechos dados ao modelo.
- **relevancia** (ResponseRelevancy, strictness 1): perguntas geradas a partir da resposta × a pergunta.
- **precisao_contexto** (LLMContextPrecisionWithReference): trechos úteis para a resposta de referência,
  pesando a posição.
- **recall_contexto** (LLMContextRecall): afirmações da referência que os trechos cobrem.
- **hit_3**, **hit_5**, **mrr**: recuperação contra os trechos-ouro (determinístico, sem juiz).

Abstenções ficam fora das métricas de resposta (contadas à parte).

Uso, com o Ollama no ar, de services/rag:
    uv run --frozen --extra eval --extra train python ../../evals/homologacao/ragas_local.py --nome antes --k 3
    ... --nome depois --k 5 --llm qwen25-7b --checagem --registrar
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
import types
from datetime import datetime
from pathlib import Path

os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
os.environ.setdefault("DO_NOT_TRACK", "1")

AQUI = Path(__file__).parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(RAIZ))
JUIZ = "qwen2.5:14b"


def _compatibilidade_ragas() -> None:
    """O ragas 0.4.3 importa `langchain_community.chat_models.vertexai`, que saiu do langchain-community 0.4.
    Nada aqui usa Vertex: um módulo vazio no lugar basta para o import passar."""
    nome = "langchain_community.chat_models.vertexai"
    if nome not in sys.modules:
        modulo = types.ModuleType(nome)
        modulo.ChatVertexAI = type("ChatVertexAI", (), {})
        sys.modules[nome] = modulo


def carregar_dev() -> list[dict]:
    linhas = (AQUI.parent / "golden/dev.v1.jsonl").read_text(encoding="utf-8").splitlines()
    return [d for d in map(json.loads, filter(str.strip, linhas)) if d.get("trechos_ouro") and not d.get("deve_abster")]


class EmbeddingsBge:
    """Embeddings do LangChain em cima do bge-m3 já usado pela busca."""

    def __init__(self, embedder) -> None:
        self.e = embedder

    def embed_documents(self, textos: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self.e.passagens(textos)]

    def embed_query(self, texto: str) -> list[float]:
        return list(map(float, self.e.consultas([texto])[0]))

    async def aembed_documents(self, textos: list[str]) -> list[list[float]]:
        return self.embed_documents(textos)

    async def aembed_query(self, texto: str) -> list[float]:
        return self.embed_query(texto)


def gerar_respostas(args, retriever, itens: list[dict]) -> list[dict]:
    from evals.metrics.recuperacao import Ouro, avaliar
    from pandora_rag.config import LIMIAR_ABSTENCAO
    from pandora_rag.generate.answer import responder
    from pandora_rag.generate.gateway import Gateway

    gw = Gateway()
    pontuar = retriever.reranker.pontuar if args.checagem and retriever.reranker else None
    saida = []
    for n, x in enumerate(itens, 1):
        t0 = time.monotonic()
        hits10 = retriever.buscar(x["pergunta"], max(10, args.k))
        hits = hits10[: args.k]
        ouros = [Ouro(t["fonte_id"], t["texto"], x.get("artigo")) for t in x["trechos_ouro"]]
        rec = avaliar([(h.registro.fonte_id, h.registro.texto) for h in hits10], ouros)
        resp = responder(gw, args.llm, x["pergunta"], hits, limiar_abstencao=LIMIAR_ABSTENCAO, pontuar=pontuar)
        saida.append({
            "id": x["id"], "pergunta": x["pergunta"], "referencia": x["resposta_referencia"],
            "resposta": resp.texto, "abstencao": resp.abstencao, "contextos": [h.registro.texto for h in hits],
            "hit_3": rec["hit@3"], "hit_5": rec["hit@5"], "mrr": rec["mrr"],
            "segundos": round(time.monotonic() - t0, 2),
        })
        print("gerada", n, len(itens), saida[-1]["segundos"], "abst" if resp.abstencao else "", flush=True)
    return saida


def julgar(casos: list[dict], embedder) -> list[dict]:
    _compatibilidade_ragas()
    from langchain_ollama import ChatOllama
    from ragas import EvaluationDataset, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy
    from ragas.run_config import RunConfig

    from pandora_rag.config import OLLAMA_URL

    juiz = LangchainLLMWrapper(ChatOllama(model=JUIZ, base_url=OLLAMA_URL, temperature=0, num_ctx=8192,
                                          keep_alive="2h", format="json"))
    emb = LangchainEmbeddingsWrapper(EmbeddingsBge(embedder))
    respondidos = [c for c in casos if not c["abstencao"]]
    dados = EvaluationDataset.from_list([
        {"user_input": c["pergunta"], "response": c["resposta"], "retrieved_contexts": c["contextos"],
         "reference": c["referencia"]} for c in respondidos
    ])
    metricas = [Faithfulness(), ResponseRelevancy(strictness=1), LLMContextPrecisionWithReference(), LLMContextRecall()]
    r = evaluate(dados, metrics=metricas, llm=juiz, embeddings=emb, show_progress=True,
                 run_config=RunConfig(timeout=600, max_workers=2, max_retries=3))
    tabela = r.to_pandas()
    nomes = {"faithfulness": "fidelidade", "answer_relevancy": "relevancia",
             "llm_context_precision_with_reference": "precisao_contexto", "context_recall": "recall_contexto"}
    for c, (_, linha) in zip(respondidos, tabela.iterrows(), strict=True):
        for origem, destino in nomes.items():
            valor = linha.get(origem)
            c[destino] = None if valor is None or (isinstance(valor, float) and math.isnan(valor)) else float(valor)
    return casos


def media(casos: list[dict], chave: str) -> float | None:
    v = [c[chave] for c in casos if c.get(chave) is not None]
    return round(statistics.mean(v), 3) if v else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nome", required=True)
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--llm", default="qwen25-14b")
    ap.add_argument("--checagem", action="store_true")
    ap.add_argument("--parametros", type=Path, help="JSON com pesos do RRF e k_rerank (saída do Optuna)")
    ap.add_argument("--modelo-embedding", default=None, help="outro embedding (ex.: o ajustado) — reindexa em memória")
    ap.add_argument("--limite", type=int, default=0, help="só as N primeiras perguntas (teste rápido)")
    ap.add_argument("--registrar", action="store_true", help="grava no MLflow (elpis-medicoes)")
    args = ap.parse_args()

    from pandora_rag.montagem import montar_retriever
    from pandora_rag.retrieve.hybrid import Parametros

    retriever = montar_retriever(**({"modelo": args.modelo_embedding} if args.modelo_embedding else {}))
    if args.parametros:
        retriever.params = Parametros(**{**retriever.params.__dict__, **json.loads(args.parametros.read_text())})
    itens = carregar_dev()[: args.limite or None]
    inicio = time.monotonic()
    casos = julgar(gerar_respostas(args, retriever, itens), retriever.embedder)
    resumo = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "nome": args.nome, "juiz": JUIZ, "llm": args.llm, "k": args.k, "checagem": args.checagem,
        "parametros": retriever.params.__dict__, "conjunto": "dev.v1 (respondíveis)",
        "perguntas": len(casos), "abstencoes": sum(c["abstencao"] for c in casos),
        **{m: media(casos, m) for m in ("fidelidade", "relevancia", "precisao_contexto", "recall_contexto",
                                        "hit_3", "hit_5", "mrr")},
        "mediana_geracao_s": round(statistics.median(c["segundos"] for c in casos), 2),
        "duracao_min": round((time.monotonic() - inicio) / 60, 1),
        "casos": casos,
    }
    destino = AQUI / f"resultado_ragas_{args.nome}.json"
    destino.write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in resumo.items() if k != "casos"}, ensure_ascii=False, indent=2))
    if args.registrar:
        from evals.homologacao.mlflow_registro import registrar

        metricas = {k: resumo[k] for k in ("fidelidade", "relevancia", "precisao_contexto", "recall_contexto",
                                           "hit_3", "hit_5", "mrr", "abstencoes", "mediana_geracao_s")}
        registrar(f"2-ragas-{args.nome}", metricas, "2", "ragas",
                  {"llm": args.llm, "k": args.k, "checagem": args.checagem, "juiz": JUIZ,
                   **{f"ret_{k}": v for k, v in retriever.params.__dict__.items()}}, [destino])


if __name__ == "__main__":
    main()
