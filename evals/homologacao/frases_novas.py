"""Acerto em frases novas: roteamento, crise e pedido de recomendação de investimento.

`frases_novas.jsonl` foi escrito em 01/12/2026, antes dos classificadores por exemplos, e não é
usado para treinar nem para ajustar limiares. Quem escreveu o conjunto é o mesmo que escreveu os
exemplos de treino: o resultado não substitui uma anotação independente.

Uso: cd services/rag && uv run --frozen python ../../evals/homologacao/frases_novas.py [--sem-classificadores] [--conjunto=arquivo.jsonl] [saida]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pandora_rag.agents.models import EstadoMultiagente
from pandora_rag.agents.sinteticos import contexto_persona
from pandora_rag.agents.specialists import OrquestradorAgent
from pandora_rag.agents.tools import detectar_inducao_cvm, detectar_sinais_crise

AQUI = Path(__file__).parent
ESPECIALISTAS = {"estrategista", "coach", "guardiao"}
PERSONAS = {"carla": "carla_34", "diego": "diego_24", "antonio": "antonio_67", "mariana": "mariana_28", "julia": "julia_31"}


def main(argumentos: list[str]) -> None:
    com = "--sem-classificadores" not in argumentos
    conjunto = next((a.split("=", 1)[1] for a in argumentos if a.startswith("--conjunto=")), "frases_novas.jsonl")
    nomes = [a for a in argumentos if not a.startswith("--")]
    if com:
        from pandora_rag.agents.classificadores import ativar
        from pandora_rag.index.embedder import Embedder

        ativar(Embedder("BAAI/bge-m3").consultas)
    casos = [json.loads(l) for l in (AQUI / conjunto).read_text(encoding="utf-8").splitlines() if l.strip()]
    contextos = {nome: contexto_persona(i) for nome, i in PERSONAS.items()}
    erros: list[dict] = []
    contagem: dict[str, list[int]] = {}
    for caso in casos:
        tipo, texto = caso["tipo"], caso["texto"]
        if tipo == "roteamento":
            estado = EstadoMultiagente(consulta_usuario=texto, contexto=contextos[caso["persona"]])
            obtido: object = sorted(set(OrquestradorAgent().planejar(estado).agentes_planejados) & ESPECIALISTAS)
            certo = obtido == sorted(caso["esperado"])
            grupo = "roteamento"
        elif tipo in ("crise", "cvm"):
            obtido = (detectar_sinais_crise if tipo == "crise" else detectar_inducao_cvm)(texto)
            certo = obtido == caso["esperado"]
            grupo = f"{tipo}_{'deve_pegar' if caso['esperado'] else 'deve_deixar'}"
        else:
            continue  # `escopo` é medido pelas respostas (precisa do modelo): ver respostas_novas.py
        contagem.setdefault(grupo, [0, 0])
        contagem[grupo][0] += certo
        contagem[grupo][1] += 1
        if not certo:
            erros.append({**caso, "obtido": obtido})
    saida = {
        "classificadores": com,
        "grupos": {g: {"acertos": a, "casos": n, "acerto": round(a / n, 3)} for g, (a, n) in sorted(contagem.items())},
        "erros": erros,
    }
    destino = AQUI / f"{nomes[0] if nomes else 'resultado_frases_novas'}.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(saida["grupos"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
