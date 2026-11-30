"""Calibra o limiar alto (τ+) das faixas de adequação no dev.v1.

Abaixo de τ− (o limiar de abstenção atual) a recuperação é fraca; acima de τ+ ela é confiável e a
consulta web não é feita; entre os dois a pergunta é ambígua e o corpus é completado com a web.

τ+ é a menor nota do reranker a partir da qual o trecho relevante aparece no top-3 em pelo menos
`--alvo` das perguntas do dev (as que têm trecho-ouro). Grava em training/abstencao/limiar.json.

Uso (de services/rag): PYTHONPATH=../.. uv run python -m evals.abstencao_faixas [--alvo 0.9]
"""
from __future__ import annotations

import argparse
import json
from datetime import date

from evals.metrics.recuperacao import Ouro, avaliar
from evals.recuperacao_run import GOLDEN, RAIZ
from pandora_rag.montagem import montar_retriever

LIMIAR = RAIZ / "training" / "abstencao" / "limiar.json"


def pontos(conjunto: str = "dev.v1", k: int = 5) -> list[tuple[float, bool]]:
    itens = [json.loads(x) for x in (GOLDEN / f"{conjunto}.jsonl").read_text(encoding="utf-8").splitlines() if x]
    retr = montar_retriever()
    saida = []
    for x in itens:
        if x["deve_abster"]:
            continue
        hits = retr.buscar(x["pergunta"], k)
        ouros = [Ouro(t["fonte_id"], t["texto"], x.get("artigo")) for t in x["trechos_ouro"]]
        m = avaliar([(h.registro.fonte_id, h.registro.texto) for h in hits], ouros)
        saida.append((hits[0].score_rerank, bool(m["hit@3"])))
    return saida


def escolher(pts: list[tuple[float, bool]], alvo: float, minimo: int = 8) -> tuple[float | None, dict]:
    """Menor nota t com acerto no top-3 >= alvo entre as perguntas com nota >= t (e pelo menos `minimo` delas)."""
    for t in sorted({p for p, _ in pts}):
        acima = [ok for p, ok in pts if p >= t]
        if len(acima) >= minimo and sum(acima) / len(acima) >= alvo:
            return t, {"perguntas_acima": len(acima), "acerto_top3_acima": round(sum(acima) / len(acima), 3)}
    return None, {}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--alvo", type=float, default=0.9)
    a = ap.parse_args()
    pts = pontos()
    t, info = escolher(pts, a.alvo)
    total_ok = sum(ok for _, ok in pts) / len(pts)
    print(f"{len(pts)} perguntas, acerto top-3 geral {total_ok:.3f}; τ+ = {t} {info}")
    if t is not None:
        dados = json.loads(LIMIAR.read_text(encoding="utf-8"))
        dados.update({"limiar_alto": round(t, 4), "limiar_alto_alvo": a.alvo, "limiar_alto_em": f"dev.v1 ({date.today().isoformat()})",
                      "limiar_alto_info": info})
        LIMIAR.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"gravado em {LIMIAR}")
