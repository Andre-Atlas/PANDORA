"""Tempo de resposta pelo app: pergunta fria, com preparo durante a digitação, repetida e com arquivo.

Metas do escopo: p95 de até 8 s no texto e 12 s com imagem ou voz (RNF06); pergunta repetida
em menos de 200 ms e pelo menos 30% menos chamadas repetidas (RNF08).

As perguntas são as respondíveis de `golden/dev.v1.jsonl`, uma a cada duas. Antes das fases
`fria` e `preparo` o índice do RAG é recarregado, o que esvazia o cache. Na fase `preparo`, o
roteiro chama `POST /chat/preparar` com a pergunta inteira, espera o tempo de quem termina de
digitar e só então pergunta: é o melhor caso, em que o texto não muda depois do preparo.

Uso, com o ambiente no ar:
    cd services/rag && uv run --frozen python ../../evals/homologacao/latencia.py
"""

from __future__ import annotations

import json
import statistics
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import httpx

AQUI = Path(__file__).parent
ARQUIVOS = AQUI.parents[1] / "docs/entregas/05-agentes-multimodais/demo/arquivos_exemplo"
API = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
RAG = "http://127.0.0.1:8010"
PAUSA_ATE_ENVIAR_S = 3.0  # os 600 ms que a tela espera, mais o tempo de a pessoa tocar em enviar
COM_ARQUIVO = [
    ("jornada2_boleto_adulterado.pdf", "application/pdf", "Posso pagar esse boleto?"),
    ("jornada4_boleto_condominio_legitimo.png", "image/png", "Esse boleto parece certo?"),
    ("jornada3_print_whatsapp_pix_injection.png", "image/png", "Recebi essa mensagem, o que faço?"),
    ("jornada2_pergunta_voz.wav", "audio/wav", ""),
    ("jornada4_pergunta_voz.wav", "audio/wav", ""),
]


def pedir(cliente: httpx.Client, metodo: str, caminho: str, **kw) -> tuple[httpx.Response, float]:
    """A resposta e os segundos só da tentativa que passou pelo limite de requisições."""
    while True:
        inicio = time.monotonic()
        resposta = cliente.request(metodo, caminho, **kw)
        if resposta.status_code != 429:
            return resposta.raise_for_status(), time.monotonic() - inicio
        time.sleep(15)


def cache_do_rag() -> dict:
    return httpx.get(f"{RAG}/saude", timeout=10).json()["cache"]


def esvaziar_cache() -> None:
    httpx.post(f"{RAG}/recarregar", timeout=300).raise_for_status()


def resumo(casos: list[dict]) -> dict:
    tempos = sorted(x["segundos"] for x in casos)
    posicao = max(0, -(-95 * len(tempos) // 100) - 1)  # p95 pelo método do posto mais próximo
    return {
        "n": len(tempos),
        "mediana_s": round(statistics.median(tempos), 2),
        "p95_s": round(tempos[posicao], 2),
        "maximo_s": round(tempos[-1], 2),
    }


def perguntar(c: httpx.Client, pergunta: str) -> dict:
    r, segundos = pedir(c, "POST", "/chat", json={"pergunta": pergunta, "gerar_audio": False})
    d = r.json()
    return {"pergunta": pergunta, "segundos": round(segundos, 2), "abstencao": d["abstencao"], "modelo": d["modelo"]}


def main() -> None:
    dev = [json.loads(l) for l in (AQUI.parent / "golden/dev.v1.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    perguntas = [d["pergunta"] for d in dev if d.get("trechos_ouro")][::2]
    c = httpx.Client(base_url=API, timeout=300)
    conta = {"email": f"latencia-{uuid.uuid4().hex[:10]}@exemplo.com", "senha": uuid.uuid4().hex}
    pedir(c, "POST", "/auth/cadastro", json=conta)
    c.headers["Authorization"] = "Bearer " + pedir(c, "POST", "/auth/sessoes", json=conta)[0].json()["token"]
    pedir(c, "POST", "/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    fases: dict[str, list[dict]] = {"fria": [], "preparo": [], "repetida": [], "com_arquivo": []}
    try:
        esvaziar_cache()
        for n, p in enumerate(perguntas, 1):
            fases["fria"].append(perguntar(c, p))
            print("fria", n, len(perguntas), fases["fria"][-1]["segundos"], flush=True)

        esvaziar_cache()
        for n, p in enumerate(perguntas, 1):
            pedir(c, "POST", "/chat/preparar", json={"pergunta": p})
            time.sleep(PAUSA_ATE_ENVIAR_S)
            fases["preparo"].append(perguntar(c, p))
            print("preparo", n, len(perguntas), fases["preparo"][-1]["segundos"], flush=True)

        antes = cache_do_rag()
        for n, p in enumerate(perguntas, 1):
            fases["repetida"].append(perguntar(c, p))
            print("repetida", n, len(perguntas), fases["repetida"][-1]["segundos"], flush=True)
        depois = cache_do_rag()

        for rodada in range(2):
            for nome, tipo, pergunta in COM_ARQUIVO:
                r, segundos = pedir(
                    c,
                    "POST",
                    "/chat/anexos",
                    files={"arquivo": (nome, (ARQUIVOS / nome).read_bytes(), tipo)},
                    data={"pergunta": pergunta},
                )
                fases["com_arquivo"].append(
                    {"arquivo": nome, "rodada": rodada + 1, "segundos": round(segundos, 2), "modelo": r.json()["modelo"]}
                )
                print("arquivo", nome, round(segundos, 2), flush=True)
    finally:
        pedir(c, "DELETE", "/eu/dados")

    consultas = depois["consultas"] - antes["consultas"]
    acertos = depois["acertos"] - antes["acertos"]
    guardadas = [x for x, fria in zip(fases["repetida"], fases["preparo"], strict=True) if not fria["abstencao"]]
    saida = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "pausa_depois_do_preparo_s": PAUSA_ATE_ENVIAR_S,
        "resumo": {fase: resumo(casos) for fase, casos in fases.items()},
        "cache_na_repeticao": {
            "perguntas": len(perguntas),
            "consultas_ao_cache": consultas,
            "acertos": acertos,
            "chamadas_ao_modelo_evitadas_pct": round(100 * acertos / consultas, 1) if consultas else 0.0,
            "respondidas_antes": resumo(guardadas) if guardadas else None,
        },
        "fases": fases,
    }
    (AQUI / "resultado_latencia.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in saida.items() if k != "fases"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
