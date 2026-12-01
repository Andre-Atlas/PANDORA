"""Critérios da #76: coleta no horário, webhook só com credencial e só da fonte pedida, uma execução por fonte,
volta para a versão anterior e registro de execuções e falhas (sem rede, sem Postgres)."""
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from pandora_rag.agenda import agendador as ag
from pandora_rag.agenda import registro as reg
from pandora_rag.agenda import versoes
from pandora_rag.agenda.orquestrador import FonteDesconhecida, Orquestrador
from pandora_rag.agenda.trava import JaEmExecucao, trava_da_fonte
from pandora_rag.index.incremental import Relatorio

AGORA = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)


def relatorio(mudou=True):
    r = Relatorio()
    if mudou:
        r.alteradas, r.trechos_mudaram = ["x"], ["x#1", "x#2"]
    return r


class Dublê:
    """Etapas falsas que registram quem foi chamado."""

    def __init__(self, tmp_path, coleta="texto mudou", mudou=True, falha_em=None):
        self.chamadas, self.coleta, self.mudou, self.falha_em = [], coleta, mudou, falha_em
        self.orq = Orquestrador(
            fontes=lambda: {"a", "b", "c"},
            coletar=self._coletar, reindexar=self._reindexar,
            guardar_versao=lambda i: self.chamadas.append(("guardar", i)),
            descartar_versao=lambda i: self.chamadas.append(("descartar", i)),
            restaurar_versao=self._restaurar,
            registro=tmp_path / "execucoes.jsonl", pasta_travas=tmp_path / "travas",
        )

    def _coletar(self, i):
        self.chamadas.append(("coletar", i))
        if self.falha_em == "coleta":
            return "falha: HTTP 503"
        return self.coleta

    def _reindexar(self, i):
        self.chamadas.append(("reindexar", i))
        if self.falha_em == "indice":
            raise RuntimeError("banco fora do ar")
        return relatorio(self.mudou)

    def _restaurar(self, i):
        self.chamadas.append(("restaurar", i))
        if self.falha_em == "sem_versao":
            raise versoes.SemVersaoAnterior(i)


# --- webhook / reprocessar só a fonte pedida ---


def test_reprocessar_mexe_so_na_fonte_pedida(tmp_path):
    d = Dublê(tmp_path)
    e = d.orq.reprocessar("b", reg.WEBHOOK)
    assert {i for _, i in d.chamadas} == {"b"}
    assert [c for c, _ in d.chamadas] == ["guardar", "coletar", "reindexar"]
    assert (e.resultado, e.origem, e.trechos_mudaram) == (reg.ATUALIZADA, reg.WEBHOOK, 2)


def test_fonte_desconhecida_nao_executa_nada(tmp_path):
    d = Dublê(tmp_path)
    with pytest.raises(FonteDesconhecida):
        d.orq.reprocessar("../etc/passwd")
    assert d.chamadas == []


def test_sem_mudanca_descarta_a_copia_guardada(tmp_path):
    d = Dublê(tmp_path, coleta="sem mudança", mudou=False)
    assert d.orq.reprocessar("a").resultado == reg.SEM_MUDANCA
    assert ("descartar", "a") in d.chamadas


def test_falha_da_coleta_vira_registro_e_nao_reindexa(tmp_path):
    d = Dublê(tmp_path, falha_em="coleta")
    e = d.orq.reprocessar("a", reg.AGENDA)
    assert e.resultado == reg.FALHOU and "503" in e.erro
    assert ("reindexar", "a") not in d.chamadas
    assert [x.resultado for x in reg.ler(tmp_path / "execucoes.jsonl")] == [reg.FALHOU]


def test_falha_no_indice_nao_estoura_e_fica_registrada(tmp_path):
    d = Dublê(tmp_path, falha_em="indice")
    e = d.orq.reprocessar("a")
    assert e.resultado == reg.FALHOU and "RuntimeError" in e.erro
    assert not reg.ler(tmp_path / "execucoes.jsonl")[0].ok


# --- uma execução por fonte ---


def test_duas_execucoes_da_mesma_fonte_nao_rodam_juntas(tmp_path):
    d = Dublê(tmp_path)
    dentro, soltar = threading.Event(), threading.Event()
    original = d.orq.coletar

    def lenta(i):
        dentro.set()
        soltar.wait(5)
        return original(i)

    d.orq.coletar = lenta
    primeira = threading.Thread(target=d.orq.reprocessar, args=("a",))
    primeira.start()
    assert dentro.wait(5)
    with pytest.raises(JaEmExecucao):
        d.orq.reprocessar("a")
    assert d.orq.reprocessar("b").resultado in (reg.ATUALIZADA, reg.SEM_MUDANCA)  # outra fonte não espera
    soltar.set()
    primeira.join(5)
    assert reg.EM_ANDAMENTO in [e.resultado for e in reg.ler(tmp_path / "execucoes.jsonl")]
    assert d.orq.reprocessar("a").ok  # trava liberada


def test_trava_velha_de_processo_que_morreu_e_retomada(tmp_path):
    with trava_da_fonte("a", tmp_path, relogio=lambda: 0):
        with pytest.raises(JaEmExecucao):
            with trava_da_fonte("a", tmp_path, relogio=lambda: 10):
                pass
        with trava_da_fonte("a", tmp_path, validade_s=5, relogio=lambda: 10**10):  # trava abandonada há muito tempo
            pass


def test_trava_rejeita_id_fora_do_padrao(tmp_path):
    with pytest.raises(ValueError):
        with trava_da_fonte("../x", tmp_path):
            pass


# --- voltar para a versão anterior ---


def test_voltar_restaura_e_reindexa_so_a_fonte(tmp_path):
    d = Dublê(tmp_path)
    e = d.orq.voltar("c", reg.WEBHOOK)
    assert [c for c, _ in d.chamadas] == ["restaurar", "reindexar"] and {i for _, i in d.chamadas} == {"c"}
    assert e.resultado == reg.REVERTIDA and e.ok


def test_voltar_sem_versao_guardada_falha_sem_reindexar(tmp_path):
    d = Dublê(tmp_path, falha_em="sem_versao")
    e = d.orq.voltar("c")
    assert e.resultado == reg.FALHOU and "versão anterior" in e.erro and ("reindexar", "c") not in d.chamadas


def test_versoes_guardam_e_restauram_texto_bruto_e_lock(tmp_path):
    import json

    texto_dir, raiz, lock_path = tmp_path / "text", tmp_path / "versoes", tmp_path / "lock.json"
    texto_dir.mkdir()
    bruto = tmp_path / "x.html"
    (texto_dir / "x.jsonl").write_text("antigo\n", encoding="utf-8")
    bruto.write_text("<p>antigo</p>", encoding="utf-8")
    lock_path.write_text(json.dumps({"fontes": {"x": {"sha256_texto": "v1"}}}), encoding="utf-8")
    kw = dict(texto_dir=texto_dir, lock_path=lock_path, raiz=raiz)
    assert versoes.guardar("x", bruto, carimbo="1", **kw) and versoes.disponiveis("x", raiz) == 1
    (texto_dir / "x.jsonl").write_text("novo\n", encoding="utf-8")
    bruto.write_text("<p>novo</p>", encoding="utf-8")
    lock_path.write_text(json.dumps({"fontes": {"x": {"sha256_texto": "v2"}}}), encoding="utf-8")
    versoes.restaurar("x", bruto, **kw)
    assert (texto_dir / "x.jsonl").read_text(encoding="utf-8") == "antigo\n"
    assert bruto.read_text(encoding="utf-8") == "<p>antigo</p>"
    assert json.loads(lock_path.read_text(encoding="utf-8"))["fontes"]["x"]["sha256_texto"] == "v1"
    with pytest.raises(versoes.SemVersaoAnterior):
        versoes.restaurar("x", bruto, **kw)


def test_versoes_guardam_so_as_ultimas_e_sem_texto_nao_guardam(tmp_path):
    kw = dict(texto_dir=tmp_path / "t", lock_path=tmp_path / "l.json", raiz=tmp_path / "v")
    assert versoes.guardar("x", tmp_path / "x.html", **kw) is None  # primeira coleta: nada a guardar
    (tmp_path / "t").mkdir()
    (tmp_path / "t" / "x.jsonl").write_text("t\n", encoding="utf-8")
    for n in range(versoes.GUARDAR + 3):
        versoes.guardar("x", tmp_path / "x.html", carimbo=f"{n:03d}", **kw)
    assert versoes.disponiveis("x", tmp_path / "v") == versoes.GUARDAR


# --- agenda ---


def item(freq, *fontes):
    return SimpleNamespace(frequencia=freq, alvos=[SimpleNamespace(fonte_id=f) for f in fontes])


def test_frequencia_vem_do_catalogo_e_o_resto_e_eventual():
    freq = ag.frequencias([item("anual", "a"), item("diaria", "b"), item("mensal", "b"), item("estatica", "c")],
                          {"a", "b", "c", "d"})
    assert freq == {"a": "anual", "b": "diaria", "c": "estatica", "d": "eventual"}


def exec_(fonte, resultado, quando, origem=reg.AGENDA):
    return reg.Execucao(fonte, origem, resultado, inicio=quando.isoformat(), fim=quando.isoformat())


def test_devidas_segue_a_frequencia_de_cada_fonte():
    freq = {"diaria": "diaria", "mensal": "mensal", "anual": "anual", "nunca": "eventual", "parada": "estatica"}
    hist = [
        exec_("diaria", reg.ATUALIZADA, AGORA - timedelta(hours=30)),   # venceu
        exec_("mensal", reg.SEM_MUDANCA, AGORA - timedelta(days=10)),    # ainda vale
        exec_("anual", reg.SEM_MUDANCA, AGORA - timedelta(days=400)),    # venceu
    ]
    assert ag.devidas(freq, hist, AGORA) == ["anual", "diaria", "nunca"]  # estática nunca; sem histórico roda


def test_falha_tenta_de_novo_no_dia_seguinte_nao_na_hora():
    freq = {"a": "mensal"}
    antiga = exec_("a", reg.SEM_MUDANCA, AGORA - timedelta(days=40))
    assert ag.devidas(freq, [antiga, exec_("a", reg.FALHOU, AGORA - timedelta(hours=2))], AGORA) == []
    assert ag.devidas(freq, [antiga, exec_("a", reg.FALHOU, AGORA - timedelta(hours=30))], AGORA) == ["a"]


def test_rodar_devidas_registra_e_uma_falha_nao_para_as_outras(tmp_path):
    d = Dublê(tmp_path)
    original = d.orq.coletar
    d.orq.coletar = lambda i: "falha: fora do ar" if i == "a" else original(i)
    feitas = ag.rodar_devidas(d.orq, {"a": "diaria", "b": "diaria", "c": "estatica"}, AGORA, tmp_path / "execucoes.jsonl")
    assert [(e.fonte_id, e.resultado) for e in feitas] == [("a", reg.FALHOU), ("b", reg.ATUALIZADA)]
    assert {e.origem for e in feitas} == {reg.AGENDA}
    # a segunda rodada logo em seguida não repete o que acabou de dar certo nem insiste na falha
    assert ag.rodar_devidas(d.orq, {"a": "diaria", "b": "diaria"}, datetime.now(timezone.utc), tmp_path / "execucoes.jsonl") == []


def test_agendador_dispara_sozinho_no_horario(tmp_path):
    from apscheduler.triggers.interval import IntervalTrigger

    d = Dublê(tmp_path)
    rodou, atualizou = threading.Event(), threading.Event()
    original = d.orq.reindexar
    d.orq.reindexar = lambda i: (rodou.set(), original(i))[1]
    agendador = ag.criar_agendador(d.orq, lambda: {"a": "diaria"}, ao_atualizar=atualizou.set,
                                   gatilho=IntervalTrigger(seconds=1))
    agendador.start()
    try:
        assert rodou.wait(10) and atualizou.wait(10)
    finally:
        agendador.shutdown(wait=False)
    assert [c for c, i in d.chamadas if i == "a"][:3] == ["guardar", "coletar", "reindexar"]


def test_agendador_padrao_roda_todo_dia_as_3h_de_brasilia():
    agendador = ag.criar_agendador(SimpleNamespace(), lambda: {}, hora=3)
    (job,) = agendador.get_jobs()
    assert job.id == "coleta-agendada" and job.max_instances == 1
    campos = {c.name: str(c) for c in job.trigger.fields}
    assert campos["hour"] == "3" and campos["minute"] == "0" and str(job.trigger.timezone) == "America/Sao_Paulo"


# --- o webhook na API ---


@pytest.fixture
def cliente(tmp_path):
    pytest.importorskip("fitz")
    from fastapi.testclient import TestClient

    from pandora_rag.servico.app import criar_app

    d = Dublê(tmp_path)

    class Retriever:
        registros = [object()] * 3

    recargas = []

    def recarregar(antigo):
        recargas.append(1)
        return Retriever()

    app = criar_app(lambda: Retriever(), lambda: object(), "llm", None, recarregar=recarregar, token_admin="segredo",
                    fontes_ops=d.orq)
    with TestClient(app) as c:
        for _ in range(100):
            if c.get("/saude").json().get("pronto"):
                break
            threading.Event().wait(0.05)
        c.dublê, c.recargas = d, recargas
        yield c


AUTH = {"x-pandora-admin": "segredo"}


def test_webhook_sem_credencial_e_recusado(cliente):
    assert cliente.post("/fontes/a/reprocessar").status_code == 401
    assert cliente.post("/fontes/a/reprocessar", headers={"x-pandora-admin": "errado"}).status_code == 403
    assert cliente.post("/fontes/a/voltar").status_code == 401
    assert cliente.get("/fontes/execucoes").status_code == 401
    assert cliente.dublê.chamadas == []  # nada foi coletado


def test_webhook_reprocessa_so_a_fonte_pedida_e_recarrega_o_indice(cliente):
    r = cliente.post("/fontes/b/reprocessar", headers=AUTH)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["fonte_id"] == "b" and corpo["resultado"] == reg.ATUALIZADA and corpo["trechos_mudaram"] == 2
    assert {i for _, i in cliente.dublê.chamadas} == {"b"} and cliente.recargas == [1]


def test_webhook_erros(cliente):
    assert cliente.post("/fontes/zzz/reprocessar", headers=AUTH).status_code == 404
    cliente.dublê.falha_em = "coleta"
    r = cliente.post("/fontes/a/reprocessar", headers=AUTH)
    assert r.status_code == 502 and "503" in r.json()["detail"] and cliente.recargas == []
    cliente.dublê.falha_em = "sem_versao"
    assert cliente.post("/fontes/a/voltar", headers=AUTH).status_code == 502


def test_webhook_voltar_e_historico(cliente):
    assert cliente.post("/fontes/c/voltar", headers=AUTH).json()["resultado"] == reg.REVERTIDA
    execs = cliente.get("/fontes/execucoes", headers=AUTH, params={"fonte": "c"}).json()
    assert [(e["fonte_id"], e["origem"], e["resultado"]) for e in execs] == [("c", reg.WEBHOOK, reg.REVERTIDA)]


def test_webhook_fica_desligado_sem_token_configurado(tmp_path):
    pytest.importorskip("fitz")
    from fastapi.testclient import TestClient

    from pandora_rag.servico.app import criar_app

    app = criar_app(lambda: object(), lambda: object(), "llm", None, fontes_ops=Dublê(tmp_path).orq)
    with TestClient(app) as c:
        assert c.post("/fontes/a/reprocessar").status_code == 503
        assert c.post("/fontes/a/reprocessar", headers={"x-pandora-admin": ""}).status_code == 503
