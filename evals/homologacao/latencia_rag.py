"""Latência da Elpis medida direto no serviço do RAG: tempo total e tempo até a primeira palavra.

Complementa `latencia.py` (que passa pela API e precisa de conta e banco): aqui o caminho é só o
`/agente` do RAG, o mesmo que a tela usa por trás da API. As perguntas são as mesmas: as respondíveis
de `golden/dev.v1.jsonl`, uma a cada duas. Antes da fase o índice é recarregado, o que esvazia o cache,
então toda pergunta é "fria" no sentido do escopo (sem cache; o modelo pode estar carregado).

- `--fluxo` usa `POST /agente/fluxo` (SSE): mede a primeira palavra (primeiro evento `parcial`) e o total.
- `--descarregar` tira os modelos do Ollama da memória antes da primeira pergunta: o pior caso, logo
  depois de ligar a máquina ou de uma leitura de imagem.

Uso, com o RAG no ar (8011 é o `rag-rastreado` do launch.json):
    cd services/rag && uv run --frozen python ../../evals/homologacao/latencia_rag.py --rag http://127.0.0.1:8011 \
        --saida resultado_latencia_rag_antes.json [--fluxo] [--descarregar]
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

import httpx

AQUI = Path(__file__).parent
OLLAMA = "http://localhost:11434"


def perguntas() -> list[str]:
    dev = [json.loads(l) for l in (AQUI.parent / "golden/dev.v1.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return [d["pergunta"] for d in dev if d.get("trechos_ouro")][::2]


def resumo(tempos: list[float]) -> dict:
    tempos = sorted(tempos)
    posicao = max(0, -(-95 * len(tempos) // 100) - 1)  # p95 pelo posto mais próximo, como em latencia.py
    return {"n": len(tempos), "mediana_s": round(statistics.median(tempos), 2), "p95_s": round(tempos[posicao], 2),
            "maximo_s": round(tempos[-1], 2)}


def descarregar_modelos() -> list[str]:
    nomes = [m["name"] for m in httpx.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", [])]
    for nome in nomes:
        httpx.post(f"{OLLAMA}/api/generate", json={"model": nome, "keep_alive": 0}, timeout=60)
    return nomes


def perguntar_json(c: httpx.Client, pergunta: str) -> dict:
    t0 = time.monotonic()
    r = c.post("/agente", json={"mensagem": pergunta})
    r.raise_for_status()
    total = time.monotonic() - t0
    d = r.json()
    return {"pergunta": pergunta, "segundos": round(total, 2), "primeira_palavra_s": round(total, 2),
            "abstencao": d.get("abstencao"), "modelo": d.get("modelo_llm") or d.get("modelo")}


def perguntar_fluxo(c: httpx.Client, pergunta: str) -> dict:
    t0 = time.monotonic()
    primeira = None
    final: dict = {}
    evento = ""
    with c.stream("POST", "/agente/fluxo", json={"mensagem": pergunta}) as r:
        r.raise_for_status()
        for linha in r.iter_lines():
            if linha.startswith("event:"):
                evento = linha[6:].strip()
            elif linha.startswith("data:"):
                if evento == "parcial" and primeira is None:
                    primeira = time.monotonic() - t0
                elif evento == "final":
                    final = json.loads(linha[5:])
    total = time.monotonic() - t0
    return {"pergunta": pergunta, "segundos": round(total, 2),
            "primeira_palavra_s": round(primeira if primeira is not None else total, 2),
            "abstencao": final.get("abstencao"), "modelo": final.get("modelo_llm") or final.get("modelo")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rag", default="http://127.0.0.1:8011")
    ap.add_argument("--saida", default="resultado_latencia_rag.json")
    ap.add_argument("--fluxo", action="store_true")
    ap.add_argument("--descarregar", action="store_true")
    args = ap.parse_args()
    c = httpx.Client(base_url=args.rag, timeout=300)
    c.post("/recarregar", timeout=300).raise_for_status()
    descarregados = descarregar_modelos() if args.descarregar else []
    casos = []
    lista = perguntas()
    for n, p in enumerate(lista, 1):
        casos.append((perguntar_fluxo if args.fluxo else perguntar_json)(c, p))
        print(n, len(lista), casos[-1]["primeira_palavra_s"], casos[-1]["segundos"], flush=True)
    saida = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "rag": args.rag,
        "fluxo": args.fluxo,
        "descarregados_antes": descarregados,
        "resumo": {"fria": resumo([x["segundos"] for x in casos]),
                   "primeira_palavra": resumo([x["primeira_palavra_s"] for x in casos])},
        "fases": {"fria": casos},
    }
    destino = AQUI / args.saida
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(saida["resumo"], ensure_ascii=False))


if __name__ == "__main__":
    main()
