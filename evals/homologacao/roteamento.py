"""Acerto do roteamento do orquestrador em 50 intenções (meta: pelo menos 0,90).

Roda o mesmo código que atende o app: regras e classificadores por exemplos, sem o LLM dentro dos agentes. O acerto é por
pergunta: o conjunto de especialistas planejados tem de ser igual ao esperado.
As anotações de `roteamento.jsonl` foram feitas por quem também leu as regras de
roteamento: o conjunto não é independente.

`roteamento_reserva.jsonl` foi escrito depois da primeira medição e antes das correções
que ela motivou.

Uso: cd services/rag && uv run --frozen python ../../evals/homologacao/roteamento.py [conjunto] [saida]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pandora_rag.agents.models import EstadoMultiagente
from pandora_rag.agents.sinteticos import contexto_persona
from pandora_rag.agents.specialists import OrquestradorAgent

AQUI = Path(__file__).parent
ESPECIALISTAS = {"estrategista", "coach", "guardiao"}
PERSONAS = {"carla": "carla_34", "diego": "diego_24", "antonio": "antonio_67", "mariana": "mariana_28", "julia": "julia_31"}


def main() -> None:
    from pandora_rag.agents.classificadores import ativar
    from pandora_rag.index.embedder import Embedder

    ativar(Embedder("BAAI/bge-m3").consultas)
    casos = [json.loads(l) for l in (AQUI / (sys.argv[1] if len(sys.argv) > 1 else "roteamento.jsonl")).read_text(encoding="utf-8").splitlines() if l.strip()]
    contextos = {nome: contexto_persona(identificador) for nome, identificador in PERSONAS.items()}
    erros = []
    for caso in casos:
        estado = EstadoMultiagente(consulta_usuario=caso["pergunta"], contexto=contextos[caso["persona"]])
        planejado = set(OrquestradorAgent().planejar(estado).agentes_planejados) & ESPECIALISTAS
        if planejado != set(caso["esperado"]):
            erros.append({**caso, "planejado": sorted(planejado)})
    acertos = len(casos) - len(erros)
    saida = {"meta": 0.90, "casos": len(casos), "acertos": acertos, "acerto": round(acertos / len(casos), 3), "erros": erros}
    (AQUI / f"{sys.argv[2] if len(sys.argv) > 2 else 'resultado_roteamento'}.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(saida, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
