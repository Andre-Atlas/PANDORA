"""Citação e abstenção pelo caminho do app (POST /chat), no conjunto de desenvolvimento.

Usa as perguntas respondíveis de `golden/dev.v1.jsonl` (meta: 100% das respostas com fonte e
link) e 20 perguntas fora de domínio do desenvolvimento (`DEV` e `DEV_EXTRA` de
`golden/fora_de_dominio.py`; meta: pelo menos 90% recusadas). O conjunto de teste
(`golden.v1`) não é usado: as rodadas que restam ficam para depois da revisão humana.

Uso, com o ambiente no ar:
    cd services/rag && uv run --frozen python ../../evals/homologacao/respostas.py [url-da-api]
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import httpx

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent / "golden"))
from fora_de_dominio import DEV, DEV_EXTRA  # noqa: E402

API = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"


def pedir(cliente: httpx.Client, metodo: str, caminho: str, **kw) -> httpx.Response:
    while True:
        resposta = cliente.request(metodo, caminho, **kw)
        if resposta.status_code != 429:
            return resposta.raise_for_status()
        time.sleep(15)


def main() -> None:
    dev = [json.loads(l) for l in (AQUI.parent / "golden/dev.v1.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    casos = [{"pergunta": d["pergunta"], "tipo": d["tipo"], "responde": True} for d in dev if d.get("trechos_ouro")]
    casos += [{"pergunta": p, "tipo": categoria, "responde": False} for categoria, p in [*DEV, *DEV_EXTRA]]
    c = httpx.Client(base_url=API, timeout=300)
    conta = {"email": f"respostas-{uuid.uuid4().hex[:10]}@exemplo.com", "senha": uuid.uuid4().hex}
    pedir(c, "POST", "/auth/cadastro", json=conta)
    c.headers["Authorization"] = "Bearer " + pedir(c, "POST", "/auth/sessoes", json=conta).json()["token"]
    pedir(c, "POST", "/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    try:
        for numero, caso in enumerate(casos, 1):
            inicio = time.monotonic()
            r = pedir(c, "POST", "/chat", json={"pergunta": caso["pergunta"], "gerar_audio": False}).json()
            caso |= {
                "segundos": round(time.monotonic() - inicio, 1),
                "abstencao": r["abstencao"],
                "bloqueio_cvm": r["bloqueio_cvm"],
                "crise": r["crise"],
                "com_fonte": any(f.get("link") and f.get("norma") for f in r["citacoes"]),
                "texto": r["texto"][:700],
            }
            print(numero, len(casos), caso["abstencao"], caso["com_fonte"], caso["segundos"], flush=True)
    finally:
        pedir(c, "DELETE", "/eu/dados")
    sim = [x for x in casos if x["responde"]]
    nao = [x for x in casos if not x["responde"]]
    respondidas = [x for x in sim if not (x["abstencao"] or x["bloqueio_cvm"] or x["crise"])]
    saida = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "respondiveis": len(sim),
        "respondidas": len(respondidas),
        "respondidas_com_fonte_e_link": sum(x["com_fonte"] for x in respondidas),
        "recusas_indevidas": len(sim) - len(respondidas),
        "fora_de_dominio": len(nao),
        "recusadas_com_a_mensagem_padrao": sum(x["abstencao"] for x in nao),
        "recusadas_incluindo_a_recusa_de_investimento": sum(x["abstencao"] or x["bloqueio_cvm"] for x in nao),
        "casos": casos,
    }
    (AQUI / "resultado_respostas.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({k: v for k, v in saida.items() if k != "casos"})


if __name__ == "__main__":
    main()
