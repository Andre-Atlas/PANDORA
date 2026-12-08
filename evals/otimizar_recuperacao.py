"""Optuna nos pesos do RRF, no `k_rerank` e no tamanho dos chunks, avaliado no dev (sem gastar o golden).

Cada tentativa monta o índice em memória com o tamanho de chunk sorteado (os embeddings ficam em cache por
conteúdo em `data/embeddings`, então cada tamanho só é vetorizado uma vez) e busca as perguntas respondíveis de
`golden/dev.v1.jsonl` com o reranker. O objetivo é a média de Hit@3 e MRR. A nota do reranker fica em cache
por (pergunta, trecho), o que deixa as tentativas seguintes bem mais rápidas.

A melhor configuração é conferida no `ampliacao.v1` (perguntas novas, fora do golden e do dev): se ela piorar
lá, é sobreajuste ao dev. O estudo fica em `data/optuna/optuna.db` e aparece no `optuna-rag` do launch.json
(porta 8081).

Uso (de services/rag):
    uv run --frozen --extra train python ../../evals/otimizar_recuperacao.py --tentativas 40
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from evals.metrics.recuperacao import Ouro, avaliar  # noqa: E402

GOLDEN = RAIZ / "evals" / "golden"
PADRAO = {"peso_vetor": 1.0, "peso_bm25": 1.0, "rrf_k": 60, "k_rerank": 30,
          "max_palavras_artigo": 320, "alvo_palavras_secao": 260, "max_palavras_bloco": 200}


def carregar(nome: str, so_aprovadas: bool = False) -> list[dict]:
    linhas = (GOLDEN / f"{nome}.jsonl").read_text(encoding="utf-8").splitlines()
    itens = [d for d in map(json.loads, filter(str.strip, linhas)) if d.get("trechos_ouro") and not d.get("deve_abster")]
    if so_aprovadas:
        itens = [d for d in itens if d.get("status_revisao") == "aprovado"]
    return itens


class RerankerComCache:
    def __init__(self, reranker) -> None:
        self.r, self.cache = reranker, {}
        self.modelo = getattr(reranker, "modelo", None)

    def pontuar(self, pergunta: str, textos: list[str]) -> list[float]:
        faltam = [t for t in textos if (pergunta, t) not in self.cache]
        if faltam:
            for t, n in zip(faltam, self.r.pontuar(pergunta, faltam), strict=True):
                self.cache[(pergunta, t)] = n
        return [self.cache[(pergunta, t)] for t in textos]


class Avaliador:
    def __init__(self, embedder, reranker) -> None:
        self.embedder, self.reranker = embedder, RerankerComCache(reranker)
        self.indices: dict[tuple, tuple] = {}

    def indice(self, artigo: int, secao: int, bloco: int):
        from pandora_rag.index.build import construir
        from pandora_rag.ingest import chunk

        chave = (artigo, secao, bloco)
        if chave not in self.indices:
            chunk.MAX_PALAVRAS_ARTIGO, chunk.ALVO_PALAVRAS_SECAO, chunk.MAX_PALAVRAS_BLOCO = artigo, secao, bloco
            try:
                store, bm25, _ = construir("estrutural", self.embedder.modelo, embedder=self.embedder)
            finally:
                chunk.MAX_PALAVRAS_ARTIGO, chunk.ALVO_PALAVRAS_SECAO, chunk.MAX_PALAVRAS_BLOCO = (
                    PADRAO["max_palavras_artigo"], PADRAO["alvo_palavras_secao"], PADRAO["max_palavras_bloco"])
            self.indices[chave] = (store, bm25)
        return self.indices[chave]

    def medir(self, cfg: dict, itens: list[dict]) -> dict[str, float]:
        from pandora_rag.retrieve.hybrid import Parametros, Retriever

        store, bm25 = self.indice(cfg["max_palavras_artigo"], cfg["alvo_palavras_secao"], cfg["max_palavras_bloco"])
        params = Parametros(peso_vetor=cfg["peso_vetor"], peso_bm25=cfg["peso_bm25"], rrf_k=cfg["rrf_k"],
                            k_rerank=cfg["k_rerank"])
        retr = Retriever(store, bm25, self.embedder, self.reranker, params)
        linhas = []
        for x in itens:
            hits = retr.buscar(x["pergunta"], 10)
            ouros = [Ouro(t["fonte_id"], t["texto"], x.get("artigo")) for t in x["trechos_ouro"]]
            linhas.append(avaliar([(h.registro.fonte_id, h.registro.texto) for h in hits], ouros))
        m = {k: statistics.mean(l[k] for l in linhas) for k in ("hit@3", "hit@5", "mrr", "precision@5")}
        m["objetivo"] = (m["hit@3"] + m["mrr"]) / 2
        m["chunks"] = len(store.registros)
        return m


def main() -> None:
    import optuna

    from pandora_rag.config import DATA_DIR
    from pandora_rag.montagem import MODELO_EMBEDDING
    from pandora_rag.index.embedder import Embedder
    from pandora_rag.retrieve.hybrid import Reranker

    ap = argparse.ArgumentParser()
    ap.add_argument("--tentativas", type=int, default=40)
    ap.add_argument("--estudo", default="recuperacao-dev-v1")
    ap.add_argument("--modelo", default=MODELO_EMBEDDING)
    args = ap.parse_args()

    destino = DATA_DIR / "optuna"
    destino.mkdir(parents=True, exist_ok=True)
    avaliador = Avaliador(Embedder(args.modelo), Reranker())
    dev = carregar("dev.v1")
    ampliacao = carregar("ampliacao.v1", so_aprovadas=True)

    def objetivo(trial: optuna.Trial) -> float:
        cfg = {
            "peso_vetor": trial.suggest_float("peso_vetor", 0.2, 2.0),
            "peso_bm25": trial.suggest_float("peso_bm25", 0.2, 2.0),
            "rrf_k": trial.suggest_int("rrf_k", 10, 100, step=10),
            "k_rerank": trial.suggest_int("k_rerank", 10, 50, step=5),
            "max_palavras_artigo": trial.suggest_categorical("max_palavras_artigo", [240, 320, 400]),
            "alvo_palavras_secao": trial.suggest_categorical("alvo_palavras_secao", [180, 260, 340]),
            "max_palavras_bloco": 200,
        }
        t0 = time.monotonic()
        m = avaliador.medir(cfg, dev)
        for k, v in m.items():
            trial.set_user_attr(k, v)
        trial.set_user_attr("segundos", round(time.monotonic() - t0, 1))
        return m["objetivo"]

    estudo = optuna.create_study(study_name=args.estudo, direction="maximize",
                                 storage=f"sqlite:///{destino / 'optuna.db'}", load_if_exists=True,
                                 sampler=optuna.samplers.TPESampler(seed=7))
    if not estudo.trials:
        estudo.enqueue_trial({k: v for k, v in PADRAO.items() if k != "max_palavras_bloco"})  # o ponto de partida
    estudo.optimize(objetivo, n_trials=args.tentativas)

    melhor = {**PADRAO, **estudo.best_params}
    resultado = {
        "estudo": args.estudo, "tentativas": len(estudo.trials), "melhor": melhor,
        "dev": {"padrao": avaliador.medir(PADRAO, dev), "melhor": avaliador.medir(melhor, dev)},
        "ampliacao": {"perguntas": len(ampliacao), "padrao": avaliador.medir(PADRAO, ampliacao),
                      "melhor": avaliador.medir(melhor, ampliacao)},
    }
    saida = RAIZ / "evals" / "homologacao" / "resultado_optuna_recuperacao.json"
    saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RAIZ / "services" / "rag" / "parametros_recuperacao.json").write_text(
        json.dumps({k: melhor[k] for k in ("peso_vetor", "peso_bm25", "rrf_k", "k_rerank")}, indent=2) + "\n",
        encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
