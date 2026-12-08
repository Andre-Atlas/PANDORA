"""Fidelidade, precisão do contexto e relevância da resposta no conjunto de desenvolvimento.

Mede as três métricas da seção 2 do escopo sem a biblioteca Ragas: ela não está no projeto e o escopo
pede o método, não o pacote. As definições seguem as dela, com uma troca declarada na relevância.

- **Fidelidade:** o juiz (modelo local) separa a resposta em afirmações e diz se cada uma está
  sustentada pelos trechos citados. Nota = afirmações sustentadas / afirmações.
- **Precisão do contexto:** média da precisão acumulada nas posições em que o trecho é relevante
  (o link do trecho é o da norma esperada no conjunto). Determinística, sem juiz.
- **Relevância da resposta:** o juiz dá 0, 1 ou 2 pela resposta atender à pergunta. Troca: o Ragas
  gera perguntas a partir da resposta e compara por vetores; aqui o juiz nota direto.

O juiz é da mesma família do modelo que responde (`qwen2.5:14b`), o que tende a favorecer a nota.
Só usa o conjunto de desenvolvimento (`golden/dev.v1.jsonl`); o de teste fica para depois da
revisão humana.

Uso, com o RAG (:8010) e o Ollama no ar:
    cd services/rag && uv run --frozen python ../../evals/homologacao/fidelidade.py
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

AQUI = Path(__file__).parent
RAG = os.environ.get("PANDORA_RAG_URL", "http://127.0.0.1:8010")
SAIDA = os.environ.get("PANDORA_SAIDA", "resultado_fidelidade.json")
K = int(os.environ.get("PANDORA_K", "3"))
OLLAMA = "http://localhost:11434"
JUIZ = "qwen2.5:14b"

PROMPT_FIDELIDADE = """Você confere uma resposta contra os trechos de fonte que a sustentam.
1. Separe a RESPOSTA em afirmações factuais curtas (números, prazos, direitos, normas). Ignore saudações e avisos.
2. Para cada afirmação, diga se ela está sustentada pelos TRECHOS (true) ou se traz algo que os trechos não dizem ou contradizem (false).
Responda só JSON: {{"afirmacoes": [{{"texto": "...", "sustentada": true}}]}}

TRECHOS:
{trechos}

RESPOSTA:
{resposta}"""

PROMPT_RELEVANCIA = """Dê uma nota à RESPOSTA pelo quanto ela atende à PERGUNTA.
2 = responde diretamente ao que foi perguntado; 1 = responde só em parte ou desvia; 0 = não responde (recusa, fora do assunto).
Responda só JSON: {{"nota": 0}}

PERGUNTA: {pergunta}

RESPOSTA:
{resposta}"""


def juiz(cliente: httpx.Client, prompt: str) -> dict:
    r = cliente.post(
        f"{OLLAMA}/api/chat",
        json={
            "model": JUIZ,
            "messages": [{"role": "user", "content": prompt}],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0, "num_ctx": 4096},
            "keep_alive": "10m",
        },
    )
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


def precisao_do_contexto(links_obtidos: list[str], link_ouro: set[str]) -> float | None:
    relevantes = [1 if link in link_ouro else 0 for link in links_obtidos]
    if not any(relevantes):
        return 0.0 if links_obtidos else None
    acumulado, soma = 0, 0.0
    for posicao, relevante in enumerate(relevantes, 1):
        acumulado += relevante
        if relevante:
            soma += acumulado / posicao
    return soma / sum(relevantes)


def main() -> None:
    dev = [json.loads(linha) for linha in (AQUI.parent / "golden/dev.v1.jsonl").read_text(encoding="utf-8").splitlines() if linha.strip()]
    casos = [d for d in dev if d.get("trechos_ouro") and not d.get("deve_abster")]
    cliente = httpx.Client(timeout=600)
    saida = []
    for numero, caso in enumerate(casos, 1):
        r = cliente.post(f"{RAG}/responder", json={"pergunta": caso["pergunta"], "k": K}).json()
        item = {"id": caso["id"], "pergunta": caso["pergunta"], "abstencao": r["abstencao"], "texto": r["texto"]}
        if not r["abstencao"] and r["citacoes"]:
            trechos = "\n\n".join(f"[{c['n']}] {c['norma']} {c.get('artigo') or ''}: {c['trecho']}" for c in r["citacoes"])
            afirmacoes = juiz(cliente, PROMPT_FIDELIDADE.format(trechos=trechos, resposta=r["texto"])).get("afirmacoes", [])
            validas = [a for a in afirmacoes if isinstance(a, dict) and "sustentada" in a]
            item["afirmacoes"] = len(validas)
            item["sustentadas"] = sum(1 for a in validas if a["sustentada"] is True)
            item["nao_sustentadas"] = [a.get("texto") for a in validas if a["sustentada"] is not True]
            item["precisao_contexto"] = precisao_do_contexto([c["link"] for c in r["citacoes"]], {caso["link"]})
        item["relevancia"] = juiz(cliente, PROMPT_RELEVANCIA.format(pergunta=caso["pergunta"], resposta=r["texto"])).get("nota")
        saida.append(item)
        print(numero, len(casos), item.get("sustentadas"), item.get("afirmacoes"), item.get("precisao_contexto"), item["relevancia"], flush=True)

    com_afirmacoes = [i for i in saida if i.get("afirmacoes")]
    fidelidade_por_resposta = [i["sustentadas"] / i["afirmacoes"] for i in com_afirmacoes]
    precisoes = [i["precisao_contexto"] for i in saida if i.get("precisao_contexto") is not None]
    relevancias = [i["relevancia"] / 2 for i in saida if isinstance(i.get("relevancia"), int)]
    total_afirmacoes = sum(i["afirmacoes"] for i in com_afirmacoes)
    resumo = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "juiz": JUIZ,
        "rag": RAG,
        "k": K,
        "conjunto": "dev.v1 (respondíveis)",
        "perguntas": len(casos),
        "respondidas": len(com_afirmacoes),
        "fidelidade_media_por_resposta": round(statistics.mean(fidelidade_por_resposta), 3) if fidelidade_por_resposta else None,
        "fidelidade_por_afirmacao": round(sum(i["sustentadas"] for i in com_afirmacoes) / total_afirmacoes, 3) if total_afirmacoes else None,
        "respostas_totalmente_sustentadas": sum(1 for i in com_afirmacoes if i["sustentadas"] == i["afirmacoes"]),
        "precisao_do_contexto": round(statistics.mean(precisoes), 3) if precisoes else None,
        "relevancia_da_resposta": round(statistics.mean(relevancias), 3) if relevancias else None,
        "casos": saida,
    }
    (AQUI / SAIDA).write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    print({k: v for k, v in resumo.items() if k != "casos"})


if __name__ == "__main__":
    inicio = time.monotonic()
    main()
    print(f"{time.monotonic() - inicio:.0f} s", file=sys.stderr)
