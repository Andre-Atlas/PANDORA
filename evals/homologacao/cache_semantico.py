"""Cache semântico: quantas reescritas acertam e quantas perguntas de sentido diferente acertam por engano.

Para cada pergunta respondível de `golden/dev.v1.jsonl`, o modelo local escreve duas variações, gravadas em
`cache_variacoes.jsonl` (geradas uma vez; rode com `--gerar` para refazer):
- `parafrase`: o mesmo pedido com outras palavras (deve acertar o cache);
- `oposta`: muda um detalhe decisivo (negação, com/sem, número, prazo) e pede outra resposta (não pode acertar).

Compara o cache lexical antigo (palavras de conteúdo iguais) com o semântico (bge-m3, cosseno ≥ 0,95 e as
palavras decisivas iguais), usando o mesmo embedder da busca.

Uso: cd services/rag && uv run --frozen python ../../evals/homologacao/cache_semantico.py [--gerar]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import httpx

AQUI = Path(__file__).parent
VARIACOES = AQUI / "cache_variacoes.jsonl"
OLLAMA = "http://localhost:11434"
PROMPT = """Reescreva a PERGUNTA de duas formas, em português do Brasil, como uma pessoa comum escreveria.
- "parafrase": o mesmo pedido, com outras palavras, que deve ter exatamente a mesma resposta.
- "oposta": quase as mesmas palavras, mas mude um detalhe decisivo (troque "com" por "sem", acrescente ou tire
  uma negação, troque um número ou um prazo) para que a resposta certa seja outra.
Responda só JSON: {{"parafrase": "...", "oposta": "..."}}

PERGUNTA: {pergunta}"""


def gerar() -> None:
    dev = [json.loads(l) for l in (AQUI.parent / "golden/dev.v1.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    saida = []
    for d in [d for d in dev if d.get("trechos_ouro")]:
        r = httpx.post(f"{OLLAMA}/api/chat", timeout=300, json={
            "model": "qwen2.5:14b", "stream": False, "format": "json", "keep_alive": "2h",
            "messages": [{"role": "user", "content": PROMPT.format(pergunta=d["pergunta"])}],
            "options": {"temperature": 0, "seed": 7}})
        v = json.loads(r.json()["message"]["content"])
        saida.append({"id": d["id"], "pergunta": d["pergunta"], "parafrase": v["parafrase"], "oposta": v["oposta"]})
        print(len(saida), flush=True)
    VARIACOES.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in saida), encoding="utf-8")


def medir() -> dict:
    from pandora_rag.generate.answer import Citacao, Resposta
    from pandora_rag.generate.cache import CacheDeRespostas
    from pandora_rag.index.embedder import Embedder
    from pandora_rag.montagem import MODELO_EMBEDDING

    itens = [json.loads(l) for l in VARIACOES.read_text(encoding="utf-8").splitlines() if l.strip()]
    emb = Embedder(MODELO_EMBEDDING)
    resposta = Resposta("ok [1]", False, [Citacao(1, "Lei", None, "https://x", "t")], citacao_valida=True)
    resultado = {}
    for nome, vetorizar in (("lexical", None), ("semantico", lambda p: emb.consultas([p])[0])):
        cache = CacheDeRespostas(maximo=1000, vetorizar=vetorizar)
        for x in itens:
            cache.guardar(cache.chave(x["pergunta"]), resposta)
        parafrases = sum(cache.obter(cache.chave(x["parafrase"])) is not None for x in itens)
        opostas = [x for x in itens if cache.obter(cache.chave(x["oposta"])) is not None]
        resultado[nome] = {"perguntas": len(itens), "parafrases_acertadas": parafrases,
                           "parafrases_pct": round(100 * parafrases / len(itens), 1),
                           "opostas_acertadas_por_engano": len(opostas),
                           "opostas_por_engano": [x["oposta"] for x in opostas]}
    return resultado


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gerar", action="store_true")
    args = ap.parse_args()
    if args.gerar or not VARIACOES.exists():
        gerar()
    saida = {"executado_em": datetime.now().isoformat(timespec="seconds"), **medir()}
    (AQUI / "resultado_cache_semantico.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(saida, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
