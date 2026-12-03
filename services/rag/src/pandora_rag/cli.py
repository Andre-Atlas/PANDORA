"""Linha de comando: coletar, extrair, indexar, buscar, perguntar e orquestrar agentes."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Annotated, Optional

import typer

from pandora_rag.montagem import LLM_PADRAO, MODELO_EMBEDDING, montar_retriever

app = typer.Typer(help="RAG híbrido do PANDORA", no_args_is_help=True)


def _fontes_escolhidas(ids: list[str] | None):
    from pandora_rag.ingest.fontes import carregar_fontes

    fontes = carregar_fontes()
    if not ids:
        return fontes
    desconhecidas = sorted(set(ids) - {f.id for f in fontes})
    if desconhecidas:
        raise typer.BadParameter(f"fontes que não estão em fontes.yaml: {desconhecidas}")
    return [f for f in fontes if f.id in set(ids)]


@app.command()
def coletar(fonte: Optional[list[str]] = typer.Option(None, "--fonte", "-f", help="id da fonte (repetível); sem ele, todas")) -> None:
    """Baixa as fontes de fontes.yaml (condicional, com robots.txt e ritmo por domínio) e atualiza corpus.lock."""
    from pandora_rag.ingest.collect import coletar as _coletar, mudaram

    logging.basicConfig(level=logging.WARNING)
    situacao = _coletar(_fontes_escolhidas(fonte))
    for f, s in situacao.items():
        typer.echo(f"{f:22} {s}")
    typer.echo(f"\n{len(mudaram(situacao))} fonte(s) com texto novo ou alterado")


@app.command("coletar-catalogo")
def coletar_catalogo_cmd(
    alvo: Annotated[list[str] | None, typer.Option("--alvo", help="Coleta só estes ids de alvo")] = None,
) -> None:
    """Coleta os alvos dos 31 itens do catálogo (HTML, PDF, API) e atualiza catalogo.lock.json."""
    from pandora_rag.coleta.executor import coletar_catalogo, ler_lock
    from pandora_rag.coleta.inventario import alertas_do_lock

    logging.basicConfig(level=logging.WARNING)
    for id_alvo, situacao in coletar_catalogo(apenas=set(alvo) if alvo else None).items():
        typer.echo(f"{id_alvo:34} {situacao}")
    alertas = alertas_do_lock(ler_lock())
    if alertas:
        typer.echo(f"\nALERTAS ({len(alertas)}):")
        for a in alertas:
            typer.echo(f"  [{a['tipo']}] {a['alvo']}: {a['detalhe']}")


@app.command()
def inventario(
    md: Annotated[str | None, typer.Option("--md", help="Grava a tabela em Markdown neste caminho")] = None,
) -> None:
    """Mostra os 31 itens com formato, frequência e situação (coletada, manual, mista, falha, pendente)."""
    from pandora_rag.coleta.catalogo import carregar_catalogo
    from pandora_rag.coleta.executor import ler_lock, situacao_do_item
    from pandora_rag.coleta.inventario import (
        alertas_do_lock,
        coletado_em_do_item,
        markdown,
        resumo,
    )

    itens, lock = carregar_catalogo(), ler_lock()
    if md:
        Path(md).write_text(markdown(itens, lock), encoding="utf-8")
        typer.echo(f"inventário gravado em {md}")
    for item in itens:
        typer.echo(
            f"{item.numero:2} {situacao_do_item(item, lock):9} {coletado_em_do_item(item, lock):10} "
            f"{item.frequencia:10} {','.join(item.formatos):12} {item.nome[:70]}"
        )
    typer.echo(f"\n{len(itens)} itens: {resumo(itens, lock)}")
    alertas = alertas_do_lock(lock)
    if alertas:
        typer.echo(f"\nALERTAS ({len(alertas)}):")
        for a in alertas:
            typer.echo(f"  [{a['tipo']}] {a['alvo']}: {a['detalhe']}")


@app.command()
def extrair() -> None:
    """Extrai o texto limpo de data/raw para data/text."""
    from pandora_rag.ingest.extract import extrair as _extrair
    from pandora_rag.ingest.extract import salvar_texto
    from pandora_rag.ingest.fontes import carregar_fontes

    for f in carregar_fontes():
        blocos = _extrair(f)
        salvar_texto(f, blocos)
        typer.echo(f"{f.id:18} {len(blocos):5} blocos")


@app.command()
def indexar(modelo: str = MODELO_EMBEDDING, estrategia: str = "estrutural", tabela: str = "chunks", recriar: bool = True,
            incremental: bool = typer.Option(False, help="re-embeda só as fontes que mudaram, sem apagar a tabela")) -> None:
    """Gera embeddings e grava os chunks no pgvector.

    Sem --incremental, apaga e recria a tabela: com o serviço no ar, prefira `reindexar`."""
    from pandora_rag.config import DB_URL
    from pandora_rag.index.build import embeddings
    from pandora_rag.index.embedder import Embedder
    from pandora_rag.index.registro import montar_registros
    from pandora_rag.index.store import PgVectorStore

    registros = montar_registros(estrategia)
    emb = Embedder(modelo)
    if incremental:
        from pandora_rag.index.incremental import atualizar

        pg = PgVectorStore(DB_URL, tabela, emb.dim)
        pg.criar_esquema(recriar=False)
        rel = atualizar(pg, registros, lambda regs: emb.passagens([r.texto_indexado(True) for r in regs]))
        typer.echo(f"'{tabela}': {rel.resumo()}")
        return
    vetores = embeddings(registros, emb)
    pg = PgVectorStore(DB_URL, tabela, emb.dim)
    pg.criar_esquema(recriar=recriar)
    pg.inserir(registros, vetores)
    typer.echo(f"{pg.contar()} chunks em '{tabela}' (corpus {registros[0].versao_corpus}, modelo {modelo})")


def _retriever(modelo: str, tabela: str, rerank: bool):
    return montar_retriever(modelo, tabela, rerank)


@app.command()
def buscar(
    pergunta: str,
    k: int = 5,
    tabela: str = "chunks",
    rerank: bool = False,
    modelo: str = MODELO_EMBEDDING,
) -> None:
    """Mostra os chunks recuperados, sem gerar resposta."""
    for n, h in enumerate(_retriever(modelo, tabela, rerank).buscar(pergunta, k), start=1):
        r = h.registro
        typer.echo(
            f"[{n}] {r.norma} {r.artigo or ''}  score={h.score:.4f} vet={h.score_vetor} bm25={h.score_bm25}\n"
            f"    {r.link}\n    {r.texto[:200]!r}"
        )


@app.command()
def ask(
    pergunta: str,
    llm: str = LLM_PADRAO,
    k: int = 5,
    tabela: str = "chunks",
    rerank: bool = True,
    modelo: str = MODELO_EMBEDDING,
    saida_json: bool | None = False,
) -> None:
    """Consulta completa: busca, resposta fundamentada e fontes."""
    from pandora_rag.config import LIMIAR_ABSTENCAO
    from pandora_rag.generate.answer import responder
    from pandora_rag.generate.gateway import Gateway
    from pandora_rag.generate.pii import mascarar

    retr = _retriever(modelo, tabela, rerank)
    hits = retr.buscar(pergunta, k)
    resp = responder(Gateway(), llm, pergunta, hits, limiar_abstencao=LIMIAR_ABSTENCAO if rerank else None)
    if saida_json:
        pergunta_limpa, _ = mascarar(pergunta)
        typer.echo(
            json.dumps(
                {
                    "pergunta": pergunta_limpa,
                    "resposta": resp.texto,
                    "abstencao": resp.abstencao,
                    "citacoes": [c.__dict__ for c in resp.citacoes],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    typer.echo(f"PERGUNTA: {pergunta}\n\nCHUNKS RECUPERADOS:")
    for n, h in enumerate(hits, start=1):
        typer.echo(
            f"  [{n}] {h.registro.norma} {h.registro.artigo or ''}  score={h.score:.3f}\n"
            f"      \"{' '.join(h.registro.texto.split())[:220]}...\""
        )
    typer.echo(f"\nRESPOSTA ({resp.modelo}, {resp.latencia_s:.1f}s, US$ {resp.custo_usd:.4f}):\n{resp.texto}\n\nFONTES:")
    for c in resp.citacoes:
        typer.echo(
            f"  [{c.n}] {c.norma} {c.artigo or ''}\n      {c.link}\n"
            f"      trecho: \"{' '.join(c.trecho.split())[:220]}...\""
        )
    if resp.abstencao:
        typer.echo("  (abstenção: sem trecho que sustente a resposta)")


@app.command()
def agent(
    pergunta: str = typer.Argument("", help="Consulta ou pergunta financeira do usuário"),
    persona: Annotated[
        Optional[str], typer.Option(help="Persona sintética para demonstração (dados de exemplo, não reais)")
    ] = None,
    llm: str = "qwen25-7b",
    offline: bool = False,
    documento_ocr: str | None = None,
    linha_digitavel: str | None = None,
    banco_alegado: str | None = None,
    beneficiario_pf: bool = False,
    imagem: Path | None = None,
    pdf: Path | None = None,
    extrato: Path | None = None,
    audio: Path | None = None,
    qrcode_pix: str | None = None,
    vlm: str = "qwen25-vl-7b",
    tts_saida: Annotated[
        Path | None,
        typer.Option("--tts-saida", "--saida-audio", help="Caminho WAV para gravar a resposta falada auditada"),
    ] = None,
    saida_json: bool = False,
) -> None:
    """Executa uma consulta completa no StateGraph (LangGraph) com suporte multimodal."""
    from pandora_rag.agents.artifact_store import ArtifactStore
    from pandora_rag.agents.graph import GrafoPandora, construir_retriever_padrao
    from pandora_rag.agents.sinteticos import contexto_persona
    from pandora_rag.generate.gateway import Gateway

    retr, origem = construir_retriever_padrao(usar_reranker=False, preferir_embutido=offline)
    gw = Gateway() if (llm and not offline) else None
    grafo = GrafoPandora(retriever=retr, gateway=gw, origem_retriever=origem)
    store = ArtifactStore()
    try:
        res = grafo.executar(
            consulta=pergunta,
            persona_id=persona,
            contexto=contexto_persona(persona),
            documento_ocr=documento_ocr,
            linha_digitavel=linha_digitavel,
            banco_alegado=banco_alegado,
            beneficiario_pf=beneficiario_pf,
            llm=None if offline else llm,
            caminho_imagem=imagem,
            caminho_pdf=pdf,
            caminho_extrato=extrato,
            caminho_audio=audio,
            qrcode_pix=qrcode_pix,
            vlm=None if offline else vlm,
            gerar_audio_tts=tts_saida is not None,
            artifact_store=store,
        )
        if tts_saida is not None and res.audio_saida is not None:
            tts_saida.parent.mkdir(parents=True, exist_ok=True)
            tts_saida.write_bytes(store.obter_bytes(res.audio_saida.artefato_id))
    finally:
        store.expurgar_tudo()

    if saida_json:
        typer.echo(res.model_dump_json(indent=2))
        return
    typer.echo(
        f"ORIGEM RAG: {origem} | MODO: {res.modo} | LLM: {res.modelo_llm} | "
        f"TOOL CALLS: {res.total_tool_calls} | AGENTES: {' -> '.join(res.agentes_acionados)}"
    )
    typer.echo("\nTRACE DE COLABORAÇÃO:")
    for m in res.trace:
        typer.echo(f"  [{m.ordem}] {m.origem} -> {m.destino} ({m.tipo}): {m.resumo}")
    typer.echo(f"\nRESPOSTA FINAL:\n{res.resposta_final}")
    if tts_saida is not None:
        typer.echo(f"\nÁUDIO TTS GRAVADO EM: {tts_saida}")


@app.command()
def demo(
    llm: str = "qwen25-7b",
    offline: bool = False,
    saida_dir: Path | None = None,
) -> None:
    """Executa as 4 jornadas demonstrativas das personas no LangGraph e exporta o trace completo."""
    from pandora_rag.agents.graph import GrafoPandora, construir_retriever_padrao
    from pandora_rag.agents.scenarios import CENARIOS_DEMO, executar_demonstracao
    from pandora_rag.generate.gateway import Gateway

    retr, origem = construir_retriever_padrao(usar_reranker=False, preferir_embutido=offline)
    gw = Gateway() if (llm and not offline) else None
    grafo = GrafoPandora(retriever=retr, gateway=gw, origem_retriever=origem)
    resultados = executar_demonstracao(grafo, llm=None if offline else llm, saida_dir=saida_dir)
    typer.echo(f"Demonstração concluída ({len(resultados)} jornadas, retriever={origem}):")
    for cen, res in zip(CENARIOS_DEMO, resultados, strict=True):
        typer.echo(f"\n=== {cen.titulo} ===")
        typer.echo(
            f"Agentes: {' -> '.join(res.agentes_acionados)} "
            f"({len(res.trace)} interações, LLM={res.modelo_llm}, tool_calls={res.total_tool_calls})"
        )
        typer.echo(res.resposta_final)
    if saida_dir:
        typer.echo(f"\nArtefatos gravados em: {saida_dir}")


@app.command("demo-multimodal")
def demo_multimodal_cmd(
    llm: str = "qwen25-7b",
    vlm: str = "qwen25-vl-7b",
    saida_dir: Path = Path("../../docs/entregas/05-agentes-multimodais/demo"),
) -> None:
    """Executa ao vivo as 4 jornadas multimodais (Texto, PDF, Imagem, Áudio PT-BR) e exporta evidências."""
    from pandora_rag.agents.demo_multimodal import executar_demonstracao_multimodal

    jornadas = executar_demonstracao_multimodal(saida_dir=saida_dir, llm=llm, vlm=vlm)
    typer.echo(f"Demonstração multimodal concluída ({len(jornadas)} jornadas ao vivo):")
    for j in jornadas:
        res = j["resultado"]
        typer.echo(
            f"- {j['id']}: modo={res['modo']}, tool_calls={res['total_tool_calls']}, "
            f"latencia={res['latencia_s']}s, aprovado={res['veredito']['aprovado']}"
        )
    typer.echo(f"Artefatos gravados em: {saida_dir}")


@app.command("gerar-trilha")
def gerar_trilha(
    saida: str = "",
    llm: str = LLM_PADRAO,
    k: int = 4,
    tentativas: int = 3,
    etapa: str | None = None,
) -> None:
    """Gera e valida o conteúdo da trilha (explicação e perguntas com fontes) e salva em JSON."""
    from pandora_rag.config import LIMIAR_ABSTENCAO, REPO_ROOT
    from pandora_rag.montagem import montar_gateway
    from pandora_rag.trilha import ROTEIRO, gerar_etapa, montar_documento

    destino = Path(saida) if saida else REPO_ROOT / "apps" / "api" / "src" / "pandora_api" / "dados" / "trilha.v1.json"
    retr, gw = montar_retriever(), montar_gateway()

    etapas, falhas = [], 0
    for e in ROTEIRO:
        if etapa and e["id"] != etapa:
            continue
        r = gerar_etapa(retr, gw, llm, e, LIMIAR_ABSTENCAO, k, tentativas)
        etapas.append(r)
        ctl = r["_controle"]
        typer.echo(
            f"{e['n']}. {e['t']:24} perguntas={len(r['licao']['perguntas'])} "
            f"descartadas={len(ctl['perguntas_descartadas'])} problemas={ctl['problemas'] or '-'}"
        )
        for d in ctl["perguntas_descartadas"]:
            typer.echo(f"     descartada: {' | '.join(d['erros'])}  ({(d['pergunta'] or '')[:70]})")
        falhas += bool(ctl["problemas"])
    versao = retr.registros[0].versao_corpus if retr.registros else "?"
    doc = montar_documento(etapas, versao, gw.config["modelos"][llm]["id"])
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"salvo em {destino} (corpus {versao}, hash {doc['hash'][:12]})")
    if falhas:
        raise typer.Exit(1)


@app.command()
def descobrir(
    max_paginas: int = typer.Option(150, help="limite de páginas visitadas pelo crawler"),
    crawler: bool = typer.Option(True, help="rastreia as sementes de sementes.yaml"),
    bcb: bool = typer.Option(True, help="busca normativos novos na API do BCB"),
    classificar: bool = typer.Option(True, help="sugere camada, modalidade e urgência com o LLM local"),
    llm: str = LLM_PADRAO,
) -> None:
    """Acha fontes oficiais novas e grava em fontes.candidatas.yaml. Nada entra no índice aqui."""
    from pandora_rag.ingest import descobrir as d
    from pandora_rag.ingest.collect import ler_lock
    from pandora_rag.ingest.fontes import carregar_candidatas, carregar_fontes, salvar_candidatas
    from pandora_rag.ingest.web import ClienteEducado

    logging.basicConfig(level=logging.WARNING)
    fontes, cands = carregar_fontes(), carregar_candidatas()
    urls, hashes, ids = d.conhecidos(fontes, cands, ler_lock())
    config = d.carregar_sementes()
    classificador = None
    if classificar:
        from pandora_rag.montagem import montar_gateway

        gw = montar_gateway()
        classificador = lambda titulo, blocos: d.classificar_com_llm(gw, llm, titulo, blocos)  # noqa: E731
    novas, pulos = [], {}
    with ClienteEducado() as cli:
        if crawler:
            from pandora_rag.config import CRAWL_DIR, TEXT_DIR

            quase = d.QuaseDuplicatas.do_corpus([TEXT_DIR, CRAWL_DIR / "text"])
            r = d.rastrear(config, cli, urls, hashes, ids, classificador, max_paginas, quase=quase)
            novas += r.candidatas
            pulos.update(r.pulos)
            typer.echo(f"crawler: {r.visitadas} páginas, {len(r.candidatas)} candidatas, {r.repetidas} já conhecidas")
        if bcb and config.bcb:
            r = d.buscar_normativos_bcb(cli, config.bcb, ids, urls | {c.url for c in novas})
            novas += r.candidatas
            pulos.update(r.pulos)
            typer.echo(f"API do BCB: {r.visitadas} consultas, {len(r.candidatas)} candidatas, {r.repetidas} já conhecidas")
    salvar_candidatas(cands + novas)
    for c in novas:
        typer.echo(f"  + {c.id:40} {c.confianca:5} {c.tipo:10} {c.camada_dominio}  {c.url}")
    for url, motivo in list(pulos.items())[:25]:
        typer.echo(f"  - pulada: {motivo[:90]}  {url}")
    typer.echo(f"\n{len(novas)} candidata(s) nova(s); {len(cands) + len(novas)} em fontes.candidatas.yaml")


@app.command()
def lacunas(buscar: bool = typer.Option(False, help="procura normativos no BCB com os termos das lacunas"),
            minimo: int = 2) -> None:
    """Agrupa as perguntas sem resposta (data/lacunas.jsonl) em consultas para achar fontes."""
    from pandora_rag.ingest.lacunas import agrupar, ler_lacunas

    registros = ler_lacunas()
    grupos = agrupar(registros, minimo)
    typer.echo(f"{len(registros)} pergunta(s) sem resposta registradas")
    for consulta, n in grupos:
        typer.echo(f"  {n:3}x  {consulta}")
    if not buscar or not grupos:
        return
    from pandora_rag.ingest import descobrir as d
    from pandora_rag.ingest.collect import ler_lock
    from pandora_rag.ingest.fontes import carregar_candidatas, carregar_fontes, salvar_candidatas
    from pandora_rag.ingest.web import ClienteEducado

    fontes, cands = carregar_fontes(), carregar_candidatas()
    urls, _, ids = d.conhecidos(fontes, cands, ler_lock())
    config = d.carregar_sementes().bcb
    novas = []
    with ClienteEducado() as cli:
        for consulta, _ in grupos[:5]:
            cfg = {**config, "texto_livre": consulta, "dias": 3650}
            r = d.buscar_normativos_bcb(cli, cfg, ids, urls | {c.url for c in novas})
            for c in r.candidatas:
                c.origem = "lacuna"
                c.motivos.append(f"achada pela lacuna: {consulta}")
            novas += r.candidatas
    salvar_candidatas(cands + novas)
    typer.echo(f"{len(novas)} candidata(s) nova(s) a partir das lacunas")


@app.command()
def reindexar(
    modelo: str = MODELO_EMBEDDING,
    promover: bool = typer.Option(True, help="testa e promove as candidatas de confiança alta"),
    rerank: bool = typer.Option(False, help="avalia com reranker (mais lento, mais fiel ao serviço)"),
    tolerancia: float = typer.Option(0.01, help="queda máxima aceita em cada métrica"),
    recarregar: bool = typer.Option(True, help="pede ao serviço no ar para recarregar o índice"),
    retestar: bool = typer.Option(False, help="testa de novo candidatas recusadas pela trava há menos de 30 dias"),
    incluir_pendentes: bool = typer.Option(False, help="usa também as perguntas de ampliação ainda não revisadas"),
    simular: bool = typer.Option(False, help="roda os testes e o relatório sem promover nem trocar o índice"),
) -> None:
    """Indexa o que mudou numa tabela sombra, passa pela trava do golden e só então troca o índice."""
    import os

    from pandora_rag.ingest.pipeline import reindexar as _reindexar

    logging.basicConfig(level=logging.WARNING)
    r = _reindexar(modelo, promover=promover, rerank=rerank, tolerancia=tolerancia, recarregar_servico=recarregar,
                   token=os.environ.get("PANDORA_RAG_TOKEN_ADMIN"), eco=typer.echo, retestar=retestar,
                   incluir_pendentes=incluir_pendentes, simular=simular)
    typer.echo(f"\n{r.motivo}")
    if r.promovidas:
        typer.echo(f"promovidas: {', '.join(r.promovidas)}")
    for cid, motivo in r.barradas.items():
        typer.echo(f"  ficou como candidata: {cid} ({motivo[:100]})")
    if r.relatorio:
        typer.echo(f"relatório: {r.relatorio}")
    if r.veredito and not r.veredito.passou:
        raise typer.Exit(1)


@app.command()
def monitorar(
    modelo: str = MODELO_EMBEDDING,
    bcb: bool = typer.Option(True, help="também procura normativos novos no BCB"),
    recarregar: bool = typer.Option(True, help="pede ao serviço no ar para recarregar o índice"),
) -> None:
    """Rotina semanal: recoleta as fontes, busca normativos novos e reindexa só se algo mudou."""
    import os

    from pandora_rag.ingest import descobrir as d
    from pandora_rag.ingest.collect import coletar as _coletar, ler_lock, mudaram
    from pandora_rag.ingest.fontes import carregar_candidatas, carregar_fontes, salvar_candidatas
    from pandora_rag.ingest.pipeline import reindexar as _reindexar
    from pandora_rag.ingest.web import ClienteEducado

    logging.basicConfig(level=logging.WARNING)
    situacao = _coletar()
    falhas = {f: s for f, s in situacao.items() if s.startswith("falha")}
    alteradas = mudaram(situacao)
    typer.echo(f"coleta: {len(situacao)} fontes, {len(alteradas)} com texto novo/alterado, {len(falhas)} falha(s)")
    for f, s in falhas.items():
        typer.echo(f"  falha {f}: {s[:120]}")
    lock_atual = ler_lock()
    for fid, reg in sorted(lock_atual.get("fontes", {}).items()):
        falhas_seq = reg.get("falhas_consecutivas") or 0
        if falhas_seq >= 2:
            erro = reg.get("erro", "")[:100]
            typer.echo(f"  ALERTA [falha_repetida] {fid}: {falhas_seq}x seguidas ({erro})")
        if reg.get("alerta"):
            typer.echo(f"  ALERTA [layout_ou_tamanho] {fid}: {reg['alerta']}")
    novas = []
    if bcb:
        fontes, cands = carregar_fontes(), carregar_candidatas()
        urls, _, ids = d.conhecidos(fontes, cands, ler_lock())
        cfg = d.carregar_sementes().bcb
        if cfg:
            with ClienteEducado() as cli:
                novas = d.buscar_normativos_bcb(cli, {**cfg, "dias": 60}, ids, urls).candidatas
            salvar_candidatas(cands + novas)
            typer.echo(f"normativos novos no BCB: {len(novas)}")
    from datetime import date

    pendentes = [c for c in carregar_candidatas() if c.testavel(date.today().isoformat())]
    if not alteradas and not pendentes:
        typer.echo("nada mudou: índice mantido")
        return
    r = _reindexar(modelo, recarregar_servico=recarregar, token=os.environ.get("PANDORA_RAG_TOKEN_ADMIN"), eco=typer.echo)
    typer.echo(f"\n{r.motivo}" + (f"\nrelatório: {r.relatorio}" if r.relatorio else ""))
    if r.veredito and not r.veredito.passou:
        raise typer.Exit(1)


@app.command()
def consultas(dias: int = typer.Option(7, help="quantos dias para trás")) -> None:
    """Resumo da consulta monitorada (data/consultas_web.jsonl): uso, respostas e páginas mais citadas."""
    from collections import Counter
    from datetime import date, timedelta

    from pandora_rag.ingest.consulta_web import REGISTRO_PATH

    if not REGISTRO_PATH.exists():
        typer.echo("nenhuma consulta registrada (ligue com PANDORA_CONSULTA_WEB=1)")
        return
    desde = (date.today() - timedelta(days=dias)).isoformat()
    linhas = [json.loads(x) for x in REGISTRO_PATH.read_text(encoding="utf-8").splitlines() if x.strip()]
    linhas = [x for x in linhas if x["em"] >= desde]
    if not linhas:
        typer.echo(f"nenhuma consulta desde {desde}")
        return
    respondidas = [x for x in linhas if x["respondeu"] and x["citadas"]]
    lat = sorted(x["latencia_s"] for x in linhas)
    typer.echo(f"{len(linhas)} consultas desde {desde}; {len(respondidas)} respondidas com fonte web "
               f"({len(respondidas) / len(linhas):.0%}); latência da busca p50 {lat[len(lat) // 2]:.1f}s, máx {lat[-1]:.1f}s")
    typer.echo("por faixa: " + ", ".join(f"{k}={v}" for k, v in Counter(x["faixa"] for x in linhas).items()))
    typer.echo("motivos: " + ", ".join(f"{k}={v}" for k, v in Counter(x["motivo"] for x in linhas).most_common()))
    typer.echo("buscas usadas: " + ", ".join(f"{k}={v}" for k, v in Counter(b for x in linhas for b in x["buscas"]).most_common()))
    for url, n in Counter(u for x in linhas for u in x["citadas"]).most_common(10):
        typer.echo(f"  {n:3}x citada  {url}")


@app.command()
def agendar(
    modelo: str = MODELO_EMBEDDING,
    recarregar: bool = typer.Option(True, help="pede POST /recarregar se alguma fonte mudar"),
) -> None:
    """Dispara apenas as fontes vencidas conforme a frequência em fontes.yaml."""
    import os

    from pandora_rag.config import DB_URL
    from pandora_rag.index.embedder import Embedder
    from pandora_rag.index.store import PgVectorStore
    from pandora_rag.ingest.agenda import (
        ReprocessadorFonte,
        executar_agenda,
        mapa_frequencias_catalogo,
    )
    from pandora_rag.ingest.pipeline import pedir_recarga

    emb = Embedder(modelo)
    atual = PgVectorStore(DB_URL, "chunks", emb.dim)
    anterior = PgVectorStore(DB_URL, "chunks_anterior", emb.dim)
    try:
        proc = ReprocessadorFonte(
            store_atual=atual,
            store_anterior=anterior,
            embedar=lambda regs: emb.passagens([r.texto_indexado(True) for r in regs]),
        )
        res = executar_agenda(proc, mapa_frequencias_catalogo())
    finally:
        atual.conn.close()
        anterior.conn.close()
    for fid, info in res.items():
        typer.echo(f"{fid:24} {info}")
    if recarregar and any(v.get("mudou") for v in res.values()):
        typer.echo(pedir_recarga(token=os.environ.get("PANDORA_RAG_TOKEN_ADMIN")))


@app.command("rollback-fonte")
def rollback_fonte_cmd(
    fonte_id: str,
    recarregar: bool = typer.Option(True, help="pede POST /recarregar após restaurar"),
) -> None:
    """Restaura os chunks de uma única fonte a partir de `chunks_anterior`."""
    import os

    from pandora_rag.config import DB_URL
    from pandora_rag.index.store import PgVectorStore
    from pandora_rag.ingest.agenda import (
        FonteEmExecucaoError,
        FonteNaoEncontradaError,
        ReprocessadorFonte,
        SemVersaoAnteriorError,
    )
    from pandora_rag.ingest.pipeline import pedir_recarga

    atual = PgVectorStore(DB_URL, "chunks")
    anterior = PgVectorStore(DB_URL, "chunks_anterior")
    try:
        proc = ReprocessadorFonte(
            store_atual=atual,
            store_anterior=anterior,
            embedar=lambda regs: None,
        )
        res = proc.rollback(fonte_id, origem="manual")
    except (FonteNaoEncontradaError, SemVersaoAnteriorError, FonteEmExecucaoError) as erro:
        typer.echo(f"erro no rollback: {erro}", err=True)
        raise typer.Exit(1) from None
    finally:
        atual.conn.close()
        anterior.conn.close()
    typer.echo(json.dumps(res, ensure_ascii=False))
    if recarregar:
        typer.echo(pedir_recarga(token=os.environ.get("PANDORA_RAG_TOKEN_ADMIN")))


@app.command()
def servir(porta: int = 8010, host: str = "127.0.0.1") -> None:
    """Sobe o serviço HTTP (POST /responder), carregando os modelos uma vez."""
    import uvicorn

    uvicorn.run("pandora_rag.servico.app:app_padrao", factory=True, host=host, port=porta)


if __name__ == "__main__":
    app()
