"""Golden de ampliação: perguntas que só as fontes candidatas respondem.

O golden.v1 só mede o corpus antigo, então uma fonte nova nunca ganha ponto nele: só perde, se empurrar
um trecho-ouro para fora do top-5. Este conjunto dá à trava uma forma de medir o ganho.

Mesmo método do golden.v1 (prompt, checagens automáticas de `rascunhar.py`), sobre os trechos das
candidatas em data/crawl. Tudo sai com status_revisao "pendente": a trava só usa itens "aprovado",
a não ser que `reindexar --incluir-pendentes` seja pedido.

Uso (de services/rag): uv run python -m evals.golden.ampliacao [--fonte ID ...] [--por-fonte 4]
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from evals.golden import rascunhar as R
from evals.golden.montar import rascunhar_item
from pandora_rag.config import CRAWL_DIR
from pandora_rag.generate.gateway import Gateway
from pandora_rag.index.registro import montar_registros
from pandora_rag.ingest.fontes import carregar_candidatas

SAIDA = Path(__file__).parent / "ampliacao.v1.jsonl"
SEMENTE = 20261124


def ler(caminho: Path = SAIDA) -> list[dict]:
    if not caminho.exists():
        return []
    return [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines() if x.strip()]


def gerar(ids: list[str] | None, por_fonte: int, modelo: str) -> list[dict]:
    cands = [c for c in carregar_candidatas() if (c.id in ids if ids else c.confianca == "alta")]
    existentes = ler()
    ja = {x["trechos_ouro"][0]["fonte_id"] for x in existentes}
    g = Gateway()
    novos, n = [], len(existentes)
    for c in cands:
        if c.id in ja:
            print(f"{c.id}: já tem perguntas, pulada")
            continue
        try:
            regs = montar_registros("estrutural", [c.como_fonte()], texto_dir=CRAWL_DIR / "text")
        except FileNotFoundError:
            print(f"{c.id}: texto não encontrado em data/crawl, pulada")
            continue
        pool = R.elegiveis(regs)
        random.Random(SEMENTE).shuffle(pool)
        feitos, descartes = 0, 0
        for r in pool[: por_fonte * 3]:  # sobreamostra: parte cai nas checagens
            if feitos >= por_fonte:
                break
            item, _ = rascunhar_item(g, modelo, R.SISTEMA_NORMATIVA, f"TRECHO ({r.norma}, {r.artigo}):\n{r.texto}", r.texto)
            if not item:
                descartes += 1
                continue
            n += 1
            feitos += 1
            novos.append({
                "id": f"a-{n:03d}", "tipo": "normativa", "tema": "ampliacao", "persona": None,
                "pergunta": item["pergunta"], "resposta_referencia": item["resposta"],
                "trechos_ouro": [{"fonte_id": r.fonte_id, "chunk_origem": r.id, "texto": item["trecho_ouro"]}],
                "norma": r.norma, "artigo": r.artigo, "link": r.link, "deve_abster": False,
                "autor": f"rascunho:{modelo}", "revisor": None, "status_revisao": "pendente",
                "fonte_nova": c.id,
            })
        print(f"{c.id}: {feitos} pergunta(s), {descartes} descartada(s) nas checagens")
    SAIDA.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in existentes + novos), encoding="utf-8")
    return novos


REVISAO = Path(__file__).parent / "ampliacao-revisao.md"


def marcar(ids: list[str], status: str, revisor: str) -> int:
    itens = ler()
    n = 0
    for x in itens:
        if x["id"] in ids:
            x["status_revisao"], x["revisor"] = status, revisor
            n += 1
    SAIDA.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in itens), encoding="utf-8")
    return n


def exportar_revisao() -> Path:
    """Lista legível para a revisão humana: pergunta, resposta de referência e trecho-ouro, por fonte."""
    linhas = ["# Revisão do golden de ampliação", "",
              "Para cada pergunta, confira três coisas:",
              "- o trecho-ouro responde a pergunta sozinho;",
              "- a resposta de referência diz só o que o trecho diz;",
              "- a pergunta é algo que uma pessoa endividada perguntaria.",
              "", "Depois, de `services/rag`:", "", "```bash",
              "PYTHONPATH=../.. uv run python -m evals.golden.ampliacao --aprovar a-001 a-002 --revisor SEU_NOME",
              "PYTHONPATH=../.. uv run python -m evals.golden.ampliacao --rejeitar a-003 --revisor SEU_NOME",
              "```", ""]
    fonte = None
    for x in ler():
        if x["fonte_nova"] != fonte:
            fonte = x["fonte_nova"]
            linhas += [f"## {fonte}", ""]
        linhas += [f"### {x['id']} · {x['status_revisao']}", "", f"**Pergunta:** {x['pergunta']}", "",
                   f"**Resposta de referência:** {x['resposta_referencia']}", "",
                   f"**Trecho-ouro** ({x['trechos_ouro'][0]['chunk_origem']}): {x['trechos_ouro'][0]['texto']}", ""]
    REVISAO.write_text("\n".join(linhas), encoding="utf-8")
    return REVISAO


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonte", action="append", help="id da candidata (repetível); sem ele, as de confiança alta")
    ap.add_argument("--por-fonte", type=int, default=4)
    ap.add_argument("--modelo", default="qwen25-14b")
    ap.add_argument("--aprovar", nargs="+", help="ids aprovados na revisão humana")
    ap.add_argument("--rejeitar", nargs="+", help="ids rejeitados na revisão humana")
    ap.add_argument("--revisor", help="quem revisou (obrigatório com --aprovar e --rejeitar)")
    ap.add_argument("--revisao", action="store_true", help="só regrava ampliacao-revisao.md")
    a = ap.parse_args()
    if a.aprovar or a.rejeitar:
        if not a.revisor:
            ap.error("--revisor é obrigatório")
        n = marcar(a.aprovar or [], "aprovado", a.revisor) + marcar(a.rejeitar or [], "rejeitado", a.revisor)
        print(f"{n} pergunta(s) marcada(s)")
    elif not a.revisao:
        novos = gerar(a.fonte, a.por_fonte, a.modelo)
        print(f"{len(novos)} pergunta(s) nova(s) em {SAIDA}")
    print(f"lista para revisão: {exportar_revisao()}")
