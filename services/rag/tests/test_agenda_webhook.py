"""Testes da agenda determinística, webhook autenticado, trava, rollback e lei alterada (#76, #91)."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
from fastapi.testclient import TestClient
from pandora_rag.generate.gateway import Completude
from pandora_rag.index.incremental import MemoriaIncremental, atualizar
from pandora_rag.index.registro import Registro, montar_registros
from pandora_rag.ingest.agenda import (
    RegistroExecucoes,
    ReprocessadorFonte,
    TravaPorFonte,
    executar_agenda,
)
from pandora_rag.ingest.collect import coletar_uma, ler_lock, salvar_lock
from pandora_rag.ingest.fontes import Fonte
from pandora_rag.ingest.web import ClienteEducado
from pandora_rag.retrieve.hybrid import IndiceBM25, Retriever
from pandora_rag.servico.app import criar_app


def _fonte(fid: str, freq: str | None = "mensal", url: str | None = None) -> Fonte:
    return Fonte(
        id=fid,
        titulo=f"Norma {fid}",
        orgao="Presidência da República",
        tipo="lei",
        formato="html",
        url=url or f"https://www.planalto.gov.br/{fid}.htm",
        camada_dominio="juridico_superendividamento",
        data_referencia_normativa="2024-01-01",
        frequencia=freq,
    )


def _embed_deterministico(regs: list[Registro]) -> np.ndarray:
    """Embedding determinístico por hash de tokens (sem rede/Ollama)."""
    vetores = []
    for r in regs:
        v = np.zeros(32, dtype=np.float32)
        for palavra in r.texto.lower().split():
            idx = int(hashlib.sha256(palavra.encode()).hexdigest(), 16) % 32
            v[idx] += 1.0
        norma = np.linalg.norm(v)
        vetores.append(v / norma if norma > 0 else v)
    return np.stack(vetores) if vetores else np.zeros((0, 32), dtype=np.float32)


class _EmbedderFalso:
    dim = 32

    def consultas(self, textos: list[str]) -> np.ndarray:
        regs = [
            Registro(
                id=f"q#{i}",
                fonte_id="q",
                titulo="q",
                orgao="o",
                tipo="lei",
                norma="q",
                texto=t,
                hash="h",
                link="https://www.planalto.gov.br/q",
                data_referencia_normativa="2024-01-01",
                camada_dominio="juridico_superendividamento",
            )
            for i, t in enumerate(textos)
        ]
        return _embed_deterministico(regs)


def _registro_simples(fid: str, texto: str) -> list[Registro]:
    return [
        Registro(
            id=f"{fid}#1",
            fonte_id=fid,
            titulo=f"Norma {fid}",
            orgao="Presidência da República",
            tipo="lei",
            norma=f"Norma {fid}",
            artigo="Art. 1o",
            texto=texto,
            hash=hashlib.sha256(texto.encode()).hexdigest(),
            link=f"https://www.planalto.gov.br/{fid}.htm",
            data_referencia_normativa="2024-01-01",
            camada_dominio="juridico_superendividamento",
        )
    ]


def test_agenda_deterministica_com_relogio_falso(tmp_path: Path):
    f_diaria = _fonte("f-diaria", "diaria")
    f_mensal = _fonte("f-mensal", "mensal")
    f_anual = _fonte("f-anual", "anual")
    f_estatica = _fonte("f-estatica", "estatica")
    fontes = [f_diaria, f_mensal, f_anual, f_estatica]

    agora = [datetime(2026, 12, 1, 8, 0, tzinfo=UTC)]
    coletadas: list[str] = []
    store_atual = MemoriaIncremental()
    store_ant = MemoriaIncremental()
    reg = RegistroExecucoes(tmp_path / "execucoes.json")

    def coletar(f: Fonte) -> str:
        coletadas.append(f.id)
        return "nova"

    proc = ReprocessadorFonte(
        store_atual=store_atual,
        store_anterior=store_ant,
        embedar=_embed_deterministico,
        fontes_fn=lambda: fontes,
        coletar_fn=coletar,
        montar_registros_fn=lambda f: _registro_simples(f.id, f"texto de {f.id}"),
        registro=reg,
        relogio=lambda: agora[0],
    )

    # t0: todas vencidas exceto estatica
    res1 = executar_agenda(proc)
    assert set(res1) == {"f-diaria", "f-mensal", "f-anual"}
    assert coletadas == ["f-diaria", "f-mensal", "f-anual"]

    # t0 + 12h: nenhuma venceu
    coletadas.clear()
    agora[0] += timedelta(hours=12)
    assert executar_agenda(proc) == {}
    assert coletadas == []

    # t0 + 25h: só diaria venceu
    agora[0] += timedelta(hours=13)
    res2 = executar_agenda(proc)
    assert list(res2) == ["f-diaria"]

    # t0 + 31 dias: diaria e mensal vencem; anual e estatica não
    coletadas.clear()
    agora[0] += timedelta(days=30)
    res3 = executar_agenda(proc)
    assert set(res3) == {"f-diaria", "f-mensal"}


def test_agenda_registra_falha_e_tenta_novamente_no_proximo_ciclo(tmp_path: Path):
    f_ok = _fonte("f-ok", "diaria")
    f_ruim = _fonte("f-ruim", "diaria")
    agora = [datetime(2026, 12, 1, 8, 0, tzinfo=UTC)]
    reg = RegistroExecucoes(tmp_path / "execucoes.json")
    falhar = [True]

    def coletar(f: Fonte) -> str:
        if f.id == "f-ruim" and falhar[0]:
            raise RuntimeError("timeout simulado")
        return "nova"

    proc = ReprocessadorFonte(
        store_atual=MemoriaIncremental(),
        store_anterior=MemoriaIncremental(),
        embedar=_embed_deterministico,
        fontes_fn=lambda: [f_ok, f_ruim],
        coletar_fn=coletar,
        montar_registros_fn=lambda f: _registro_simples(f.id, f"texto {f.id}"),
        registro=reg,
        relogio=lambda: agora[0],
    )

    res1 = executar_agenda(proc)
    assert "erro" in res1["f-ruim"]
    assert res1["f-ok"]["situacao"] == "nova"

    dados = json.loads((tmp_path / "execucoes.json").read_text(encoding="utf-8"))
    assert dados["ultima_por_fonte"]["f-ruim"]["ultimo_status"] == "falha"
    assert "timeout simulado" in dados["ultima_por_fonte"]["f-ruim"]["ultimo_erro"]
    assert dados["ultima_por_fonte"]["f-ruim"]["ultima_sucesso_em"] is None

    # Como f-ruim falhou, ela continua vencida imediatamente no ciclo seguinte
    falhar[0] = False
    agora[0] += timedelta(minutes=5)
    res2 = executar_agenda(proc)
    assert list(res2) == ["f-ruim"]
    assert res2["f-ruim"]["situacao"] == "nova"


def test_webhook_exige_credencial_valida_e_retorna_403_sem_token(tmp_path: Path):
    proc = ReprocessadorFonte(
        store_atual=MemoriaIncremental(),
        store_anterior=MemoriaIncremental(),
        embedar=_embed_deterministico,
        fontes_fn=lambda: [_fonte("cdc")],
        coletar_fn=lambda f: "nova",
        montar_registros_fn=lambda f: _registro_simples(f.id, "cdc texto"),
        registro=RegistroExecucoes(tmp_path / "exec.json"),
    )

    class Retr:
        registros = []

    class Gw:
        pass

    # Sem token configurado no servidor -> fail-closed 403
    app_sem_token = criar_app(
        lambda: Retr(),
        lambda: Gw(),
        "qwen",
        None,
        reprocessar_fonte=lambda fid: proc.reprocessar(fid, origem="webhook"),
        rollback_fonte=lambda fid: proc.rollback(fid, origem="webhook"),
    )
    with TestClient(app_sem_token) as c:
        assert c.post("/coletar/cdc").status_code == 403
        assert c.post("/webhook/coletar", json={"fonte_id": "cdc"}).status_code == 403
        assert c.post("/rollback/cdc").status_code == 403

    # Com token configurado -> sem header ou header errado dá 403; válido dá 200; inexistente dá 404
    app = criar_app(
        lambda: Retr(),
        lambda: Gw(),
        "qwen",
        None,
        token_webhook="segredo-teste-rag",
        reprocessar_fonte=lambda fid: proc.reprocessar(fid, origem="webhook"),
        rollback_fonte=lambda fid: proc.rollback(fid, origem="webhook"),
    )
    with TestClient(app) as c:
        assert c.post("/coletar/cdc").status_code == 403
        assert c.post("/coletar/cdc", headers={"x-pandora-admin": "errado"}).status_code == 403
        assert c.post("/coletar/nao-existe", headers={"x-pandora-admin": "segredo-teste-rag"}).status_code == 404
        r = c.post("/coletar/cdc", headers={"Authorization": "Bearer segredo-teste-rag"})
        assert r.status_code == 200
        assert r.json()["fonte_id"] == "cdc"


def test_trava_recusa_execucao_simultanea_da_mesma_fonte_com_409(tmp_path: Path):
    entrou = threading.Event()
    liberar = threading.Event()

    def coletar(f: Fonte) -> str:
        if f.id == "cdc":
            entrou.set()
            assert liberar.wait(timeout=5)
        return "texto mudou"

    proc = ReprocessadorFonte(
        store_atual=MemoriaIncremental(),
        store_anterior=MemoriaIncremental(),
        embedar=_embed_deterministico,
        fontes_fn=lambda: [_fonte("cdc"), _fonte("outra")],
        coletar_fn=coletar,
        montar_registros_fn=lambda f: _registro_simples(f.id, f"texto {f.id}"),
        registro=RegistroExecucoes(tmp_path / "exec.json"),
    )

    class Retr:
        registros = []

    class Gw:
        pass

    app = criar_app(
        lambda: Retr(),
        lambda: Gw(),
        "qwen",
        None,
        token_webhook="tok",
        reprocessar_fonte=lambda fid: proc.reprocessar(fid, origem="webhook"),
    )

    resultados: dict[str, int] = {}
    with TestClient(app) as c:
        t1 = threading.Thread(
            target=lambda: resultados.__setitem__(
                "primeira", c.post("/coletar/cdc", headers={"x-pandora-admin": "tok"}).status_code
            )
        )
        t1.start()
        assert entrou.wait(timeout=5)
        # Segunda chamada para a mesma fonte deve receber 409 Conflict
        r2 = c.post("/coletar/cdc", headers={"x-pandora-admin": "tok"})
        assert r2.status_code == 409
        # Outra fonte diferente não fica travada
        r_outra = c.post("/coletar/outra", headers={"x-pandora-admin": "tok"})
        assert r_outra.status_code == 200
        liberar.set()
        t1.join(timeout=5)
    assert resultados["primeira"] == 200


def test_rollback_restaura_chunks_anteriores_sem_afetar_outras_fontes(tmp_path: Path):
    store_atual = MemoriaIncremental()
    store_ant = MemoriaIncremental()
    regs_iniciais = _registro_simples("lei-a", "versao 1 lei A") + _registro_simples("lei-b", "versao 1 lei B")
    atualizar(store_atual, regs_iniciais, _embed_deterministico)

    textos = {"lei-a": "versao 2 lei A", "lei-b": "versao 2 lei B"}
    proc = ReprocessadorFonte(
        store_atual=store_atual,
        store_anterior=store_ant,
        embedar=_embed_deterministico,
        fontes_fn=lambda: [_fonte("lei-a"), _fonte("lei-b")],
        coletar_fn=lambda f: "texto mudou",
        montar_registros_fn=lambda f: _registro_simples(f.id, textos[f.id]),
        registro=RegistroExecucoes(tmp_path / "exec.json"),
    )

    # Atualiza lei-a (versão 1 fica salva em chunks_anterior) e depois lei-b
    proc.reprocessar("lei-a", origem="webhook")
    proc.reprocessar("lei-b", origem="webhook")
    por_fonte = {r.fonte_id: r.texto for r in store_atual.carregar_registros()}
    assert por_fonte == {"lei-a": "versao 2 lei A", "lei-b": "versao 2 lei B"}

    # Rollback só de lei-a: volta para versão 1 e mantém lei-b na versão 2
    res = proc.rollback("lei-a", origem="webhook")
    assert res["chunks_restaurados"] == 1
    por_fonte_pos = {r.fonte_id: r.texto for r in store_atual.carregar_registros()}
    assert por_fonte_pos == {"lei-a": "versao 1 lei A", "lei-b": "versao 2 lei B"}


def test_lei_alterada_reprocessa_so_uma_fonte_e_atualiza_busca_e_resposta(tmp_path: Path):
    """Teste 'lei alterada': altera o texto de uma fonte, reprocessa só ela e confirma nova resposta."""
    f_lei = _fonte("lei-teste", "diaria", url="https://www.planalto.gov.br/lei-teste.htm")
    f_outra = _fonte("outra-lei", "mensal", url="https://www.planalto.gov.br/outra-lei.htm")
    fontes = [f_lei, f_outra]

    paginas = {
        "/lei-teste.htm": "<html><body><p>Art. 1o O prazo antigo de garantia legal e de 30 dias.</p></body></html>",
        "/outra-lei.htm": "<html><body><p>Art. 5o A multa moratoria maxima e de 2 por cento.</p></body></html>",
    }
    requisicoes: list[str] = []

    def transporte(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        requisicoes.append(req.url.path)
        return httpx.Response(200, text=paginas[req.url.path], headers={"content-type": "text/html; charset=utf-8"})

    raw_dir = tmp_path / "raw"
    text_dir = tmp_path / "text"
    lock_path = tmp_path / "corpus.lock"
    exec_path = tmp_path / "execucoes.json"

    def coletar_http(f: Fonte) -> str:
        lock = ler_lock(lock_path)
        http = httpx.Client(transport=httpx.MockTransport(transporte))
        cliente = ClienteEducado(cliente=http, dormir=lambda _: None)
        try:
            sit = coletar_uma(f, cliente, lock, raiz=raw_dir, texto_dir=text_dir)
        finally:
            http.close()
        salvar_lock(lock, lock_path)
        return sit

    # Carga inicial das duas fontes
    for f in fontes:
        coletar_http(f)
    regs_init = montar_registros("estrutural", fontes, texto_dir=text_dir, lock_path=lock_path)
    store_atual = MemoriaIncremental()
    store_ant = MemoriaIncremental()
    atualizar(store_atual, regs_init, _embed_deterministico)

    embedder = _EmbedderFalso()
    embed_chamadas: list[list[str]] = []

    def embedar_rastreando(regs: list[Registro]) -> np.ndarray:
        embed_chamadas.append([r.fonte_id for r in regs])
        return _embed_deterministico(regs)

    proc = ReprocessadorFonte(
        store_atual=store_atual,
        store_anterior=store_ant,
        embedar=embedar_rastreando,
        fontes_fn=lambda: fontes,
        coletar_fn=coletar_http,
        montar_registros_fn=lambda f: montar_registros("estrutural", [f], texto_dir=text_dir, lock_path=lock_path),
        registro=RegistroExecucoes(exec_path),
        raw_dir=raw_dir,
        texto_dir=text_dir,
        lock_path=lock_path,
    )

    def montar_retr():
        mem = store_atual.como_memory_store()
        return Retriever(mem, IndiceBM25(mem.registros), embedder)

    class GwEco:
        def gerar(self, chave, sistema, usuario, max_tokens=1024, json_modo=False):
            return Completude(f"Baseado na norma: {usuario} [1].", "qwen-falso", 1, 1, 0.0, 0.01, {})

    app = criar_app(
        montar_retr,
        lambda: GwEco(),
        "qwen-falso",
        None,
        recarregar=lambda antigo: montar_retr(),
        token_webhook="tok-lei",
        reprocessar_fonte=lambda fid: proc.reprocessar(fid, origem="webhook"),
        rollback_fonte=lambda fid: proc.rollback(fid, origem="webhook"),
    )

    def _esperar_pronto(cliente: TestClient, timeout_s: float = 10.0) -> None:
        limite = time.monotonic() + timeout_s
        saude: dict[str, object] = {}
        while time.monotonic() < limite:
            saude = cliente.get("/saude").json()
            if saude.get("pronto"):
                return
            if saude.get("estado") == "erro":
                raise AssertionError(f"serviço falhou ao iniciar: {saude}")
            time.sleep(0.02)
        raise AssertionError(f"serviço não ficou pronto em {timeout_s}s: {saude}")

    with TestClient(app) as c:
        _esperar_pronto(c)

        # Antes da alteração: traz 30 dias, não 90 dias
        r_antes = c.post("/responder", json={"pergunta": "Qual o prazo de garantia legal?"})
        assert r_antes.status_code == 200
        assert "30 dias" in r_antes.json()["citacoes"][0]["trecho"]
        assert "90 dias" not in r_antes.json()["texto"]

        # Altera APENAS lei-teste no servidor e dispara webhook só para ela
        requisicoes.clear()
        embed_chamadas.clear()
        paginas["/lei-teste.htm"] = (
            "<html><body><p>Art. 1o O prazo novo de garantia legal e de 90 dias.</p></body></html>"
        )
        r_hook = c.post("/webhook/coletar", json={"fonte_id": "lei-teste"}, headers={"x-pandora-admin": "tok-lei"})
        assert r_hook.status_code == 200
        assert r_hook.json()["situacao"] == "texto mudou"
        assert r_hook.json()["recarregado"] is True
        assert requisicoes == ["/lei-teste.htm"]
        assert embed_chamadas == [["lei-teste"]]

        # Depois da alteração: traz 90 dias e não devolve a versão antiga (30 dias)
        r_depois = c.post("/responder", json={"pergunta": "Qual o prazo de garantia legal?"})
        assert r_depois.status_code == 200
        trecho_novo = r_depois.json()["citacoes"][0]["trecho"]
        assert "90 dias" in trecho_novo
        assert "30 dias" not in trecho_novo
        assert "30 dias" not in r_depois.json()["texto"]

        # Outra fonte continua intacta
        r_outra = c.post("/responder", json={"pergunta": "Qual a multa moratoria maxima?"})
        assert r_outra.status_code == 200
        assert "2 por cento" in r_outra.json()["citacoes"][0]["trecho"]

        # Rollback via HTTP restaura 30 dias em lei-teste sem afetar outra-lei
        r_rb = c.post("/rollback/lei-teste", headers={"x-pandora-admin": "tok-lei"})
        assert r_rb.status_code == 200
        assert r_rb.json()["chunks_restaurados"] == 1
        assert r_rb.json()["recarregado"] is True
        r_apos_rb = c.post("/responder", json={"pergunta": "Qual o prazo de garantia legal?"})
        assert "30 dias" in r_apos_rb.json()["citacoes"][0]["trecho"]
        assert "90 dias" not in r_apos_rb.json()["citacoes"][0]["trecho"]


def test_rollback_sem_versao_anterior_devolve_404(tmp_path: Path):
    proc = ReprocessadorFonte(
        store_atual=MemoriaIncremental(),
        store_anterior=MemoriaIncremental(),
        embedar=_embed_deterministico,
        fontes_fn=lambda: [_fonte("cdc")],
        coletar_fn=lambda f: "nova",
        montar_registros_fn=lambda f: _registro_simples(f.id, "cdc"),
        registro=RegistroExecucoes(tmp_path / "exec.json"),
    )

    class Retr:
        registros = []

    class Gw:
        pass

    app = criar_app(
        lambda: Retr(),
        lambda: Gw(),
        "qwen",
        None,
        token_webhook="tok",
        rollback_fonte=lambda fid: proc.rollback(fid, origem="webhook"),
    )
    with TestClient(app) as c:
        assert c.post("/rollback/cdc", headers={"x-pandora-admin": "tok"}).status_code == 404


def test_reprocessar_sem_mudanca_preserva_chunks_anterior(tmp_path: Path):
    store_atual = MemoriaIncremental()
    store_ant = MemoriaIncremental()
    atualizar(store_atual, _registro_simples("lei-a", "versao 1 lei A"), _embed_deterministico)

    texto_atual = ["versao 2 lei A"]
    proc = ReprocessadorFonte(
        store_atual=store_atual,
        store_anterior=store_ant,
        embedar=_embed_deterministico,
        fontes_fn=lambda: [_fonte("lei-a")],
        coletar_fn=lambda f: "sem mudança",
        montar_registros_fn=lambda f: _registro_simples(f.id, texto_atual[0]),
        registro=RegistroExecucoes(tmp_path / "exec.json"),
    )

    # 1a atualização: v1 -> v2 (v1 vai para chunks_anterior)
    r1 = proc.reprocessar("lei-a", origem="webhook")
    assert r1["mudou"] is True
    # 2a execução sem mudança: não deve sobrescrever chunks_anterior com v2
    r2 = proc.reprocessar("lei-a", origem="webhook")
    assert r2["mudou"] is False

    proc.rollback("lei-a", origem="webhook")
    assert store_atual.carregar_registros()[0].texto == "versao 1 lei A"


def test_webhook_valida_fonte_id_e_aceita_header_nao_ascii_sem_500(tmp_path: Path):
    chamados: list[str] = []

    class Retr:
        registros = []

    class Gw:
        pass

    app = criar_app(
        lambda: Retr(),
        lambda: Gw(),
        "qwen",
        None,
        token_webhook="tok-seguro",
        reprocessar_fonte=lambda fid: chamados.append(fid) or {},
        rollback_fonte=lambda fid: chamados.append(fid) or {},
    )
    with TestClient(app) as c:
        # Header não-ASCII (bytes latin-1) não pode causar TypeError/500 no servidor
        assert c.post("/coletar/cdc", headers={"x-pandora-admin": "t\xf6k\xe9n".encode("latin-1")}).status_code == 403
        # fonte_id inválido retorna 422 antes de invocar callbacks
        hdr = {"x-pandora-admin": "tok-seguro"}
        assert c.post("/coletar/CDC_invalido", headers=hdr).status_code == 422
        assert c.post("/webhook/coletar", json={"fonte_id": "a\nb"}, headers=hdr).status_code == 422
        assert c.post("/webhook/coletar", json={"fonte_id": "../etc"}, headers=hdr).status_code == 422
        assert c.post("/rollback/cdc%0a", headers=hdr).status_code == 422
    assert chamados == []


def test_trava_compartilhada_entre_requisicoes_quando_reprocessador_e_montado_por_chamada(tmp_path: Path):
    entrou = threading.Event()
    liberar = threading.Event()
    trava_compartilhada = TravaPorFonte()
    reg_compartilhado = RegistroExecucoes(tmp_path / "exec.json")
    store_atual = MemoriaIncremental()
    store_ant = MemoriaIncremental()

    def coletar(f: Fonte) -> str:
        entrou.set()
        assert liberar.wait(timeout=5)
        return "nova"

    def reprocessar_por_chamada(fid: str) -> dict:
        proc = ReprocessadorFonte(
            store_atual=store_atual,
            store_anterior=store_ant,
            embedar=_embed_deterministico,
            fontes_fn=lambda: [_fonte("cdc")],
            coletar_fn=coletar,
            montar_registros_fn=lambda f: _registro_simples(f.id, "texto"),
            registro=reg_compartilhado,
            trava=trava_compartilhada,
        )
        return proc.reprocessar(fid, origem="webhook")

    class Retr:
        registros = []

    class Gw:
        pass

    app = criar_app(
        lambda: Retr(),
        lambda: Gw(),
        "qwen",
        None,
        token_webhook="tok",
        reprocessar_fonte=reprocessar_por_chamada,
    )
    resultados: dict[str, int] = {}
    with TestClient(app) as c:
        t1 = threading.Thread(
            target=lambda: resultados.__setitem__(
                "primeira", c.post("/coletar/cdc", headers={"x-pandora-admin": "tok"}).status_code
            )
        )
        t1.start()
        assert entrou.wait(timeout=5)
        r2 = c.post("/coletar/cdc", headers={"x-pandora-admin": "tok"})
        assert r2.status_code == 409
        liberar.set()
        t1.join(timeout=5)
    assert resultados["primeira"] == 200
