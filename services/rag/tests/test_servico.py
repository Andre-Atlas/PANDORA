import time

import pytest
from fastapi.testclient import TestClient

from pandora_rag.config import resolver_db_url
from pandora_rag.generate.answer import SEM_RESPOSTA, Citacao, Resposta
from pandora_rag.generate.cache import CacheDeRespostas
from pandora_rag.generate.gateway import Completude
from pandora_rag.index.registro import Registro
from pandora_rag.retrieve.hybrid import Hit
from pandora_rag.servico.app import criar_app, pergunta_para_llm


def hit(score_rerank=0.9):
    r = Registro(id="x#1", fonte_id="x", titulo="T", orgao="O", tipo="lei", norma="Lei 14.181/2021", artigo="Art. 54-A",
                 texto="Texto do artigo sobre crédito responsável.", hash="h", link="https://planalto.gov.br/x",
                 data_referencia_normativa="2021-07-01", camada_dominio="juridico_superendividamento", ressalva=None)
    h = Hit(r, 1.0)
    h.score_rerank = score_rerank
    return h


class RetrieverFalso:
    def __init__(self, score_rerank=0.9):
        self.score_rerank, self.perguntas = score_rerank, []
        self.registros = [object()] * 3

    def buscar(self, pergunta, k):
        self.perguntas.append((pergunta, k))
        return [hit(self.score_rerank)]


class GatewayFalso:
    def __init__(self, texto="O prazo é de cinco anos [1]."):
        self.texto, self.usuarios = texto, []

    def gerar(self, chave, sistema, usuario, max_tokens=1024, json_modo=False):
        self.usuarios.append(usuario)
        return Completude(self.texto, "qwen-falso", 1, 1, 0.0, 0.1, {})


def cliente(retr=None, gw=None, limiar=0.02):
    retr, gw = retr or RetrieverFalso(), gw or GatewayFalso()
    app = criar_app(lambda: retr, lambda: gw, "qwen25-14b", limiar)
    return TestClient(app), retr, gw


def esperar_pronto(c):
    for _ in range(100):
        if c.get("/saude").json()["pronto"]:
            return
        time.sleep(0.02)
    raise AssertionError("serviço não ficou pronto")


def test_saude_informa_chunks_quando_pronto():
    with TestClient(criar_app(lambda: RetrieverFalso(), lambda: GatewayFalso(), "x", None)) as c:
        esperar_pronto(c)
        assert c.get("/saude").json() == {"estado": "pronto", "pronto": True, "chunks": 3,
                                          "cache": {"entradas": 0, "consultas": 0, "acertos": 0}}


def test_responde_com_citacoes_e_motivo_ok():
    c, retr, _ = cliente()
    with c:
        esperar_pronto(c)
        r = c.post("/responder", json={"pergunta": "Qual o prazo?"})
    assert r.status_code == 200
    d = r.json()
    assert d["abstencao"] is False and d["motivo"] == "ok" and d["modelo"] == "qwen-falso"
    assert d["citacoes"][0]["artigo"] == "Art. 54-A" and d["citacoes"][0]["link"].startswith("https://")
    assert retr.perguntas == [("Qual o prazo?", 3)]


def test_portao_abstem_sem_chamar_o_llm():
    gw = GatewayFalso()
    c, _, _ = cliente(RetrieverFalso(score_rerank=0.001), gw)
    with c:
        esperar_pronto(c)
        d = c.post("/responder", json={"pergunta": "Devo comprar bitcoin?"}).json()
    assert d["abstencao"] is True and d["motivo"] == "portao" and d["citacoes"] == [] and gw.usuarios == []


def test_llm_que_nao_sustenta_vira_abstencao_com_motivo_llm():
    c, _, _ = cliente(gw=GatewayFalso(SEM_RESPOSTA))
    with c:
        esperar_pronto(c)
        d = c.post("/responder", json={"pergunta": "algo"}).json()
    assert d["abstencao"] is True and d["motivo"] == "llm"


def test_contexto_vai_ao_llm_mas_nao_a_busca():
    c, retr, gw = cliente()
    with c:
        esperar_pronto(c)
        c.post("/responder", json={"pergunta": "Por que a b?", "contexto": "Questão: qual o prazo?"})
    assert retr.perguntas[0][0] == "Por que a b?"
    assert "Questão: qual o prazo?" in gw.usuarios[0] and "não é fonte" in gw.usuarios[0]


@pytest.mark.parametrize("corpo", [{"pergunta": ""}, {"pergunta": "x" * 2001}, {}, {"pergunta": "ok", "k": 0}])
def test_entrada_invalida_devolve_422(corpo):
    c, _, _ = cliente()
    with c:
        esperar_pronto(c)
        assert c.post("/responder", json=corpo).status_code == 422


def test_pergunta_so_com_espacos_devolve_422():
    c, _, _ = cliente()
    with c:
        esperar_pronto(c)
        assert c.post("/responder", json={"pergunta": "   "}).status_code == 422


def test_503_enquanto_carrega_e_quando_a_montagem_falha():
    def lento():
        time.sleep(0.3)
        return RetrieverFalso()

    with TestClient(criar_app(lento, lambda: GatewayFalso(), "x", None)) as c:
        assert c.get("/saude").json()["estado"] == "carregando"
        assert c.post("/responder", json={"pergunta": "oi"}).status_code == 503

    def quebra():
        raise ConnectionError("banco fora do ar")

    with TestClient(criar_app(quebra, lambda: GatewayFalso(), "x", None)) as c:
        for _ in range(100):
            if "ConnectionError" in c.get("/saude").json()["estado"]:
                break
            time.sleep(0.02)
        assert c.get("/saude").json()["pronto"] is False
        assert c.post("/responder", json={"pergunta": "oi"}).status_code == 503


def test_falha_do_llm_vira_502():
    class GatewayQuebrado:
        def gerar(self, *a, **k):
            raise RuntimeError("ollama fora")

    c, _, _ = cliente(gw=GatewayQuebrado())
    with c:
        esperar_pronto(c)
        assert c.post("/responder", json={"pergunta": "oi"}).status_code == 502


def test_pergunta_para_llm_sem_contexto_e_identica():
    assert pergunta_para_llm("q", None) == "q"


def test_db_url_prefere_a_variavel_do_rag_e_avisa_sobre_a_antiga():
    assert resolver_db_url({"PANDORA_RAG_DB_URL": "a", "PANDORA_DB_URL": "b"}) == "a"
    with pytest.warns(DeprecationWarning):
        assert resolver_db_url({"PANDORA_DB_URL": "b"}) == "b"
    assert resolver_db_url({}).endswith(":5433/pandora_rag")


class GatewayQueAquece(GatewayFalso):
    def __init__(self, **k):
        super().__init__(**k)
        self.aquecidos = []

    def aquecer(self, chave, sistema, usuario, so_se_carregado=False):
        self.aquecidos.append(usuario)
        self.sem_trocar_de_modelo = so_se_carregado
        return True


def test_pergunta_repetida_vem_do_cache_sem_buscar_nem_chamar_o_modelo():
    c, retr, gw = cliente()
    with c:
        esperar_pronto(c)
        primeira = c.post("/responder", json={"pergunta": "Qual o prazo de prescrição?"}).json()
        segunda = c.post("/responder", json={"pergunta": "qual  PRAZO da prescricao"}).json()
        estado = c.get("/saude").json()["cache"]
    assert segunda["texto"] == primeira["texto"] and segunda["citacoes"] == primeira["citacoes"]
    assert len(retr.perguntas) == 1 and len(gw.usuarios) == 1
    assert estado == {"entradas": 1, "consultas": 2, "acertos": 1}


@pytest.mark.parametrize(
    "primeira,segunda",
    [
        ("Posso sacar com justa causa?", "Posso sacar sem justa causa?"),
        ("Trabalhei 6 anos. Qual o aviso prévio?", "Trabalhei 7 anos. Qual o aviso prévio?"),
        ("Dívida de R$ 1.500,00 prescreve?", "Dívida de R$ 1.500.000 prescreve?"),
        ("O banco pode negativar o nome?", "O banco não pode negativar o nome?"),
        ("Meu pai pode cobrar de mim?", "Posso cobrar de meu pai?"),
    ],
)
def test_perguntas_parecidas_nao_dividem_a_resposta(primeira, segunda):
    c, retr, _ = cliente()
    with c:
        esperar_pronto(c)
        c.post("/responder", json={"pergunta": primeira})
        c.post("/responder", json={"pergunta": segunda})
    assert len(retr.perguntas) == 2


@pytest.mark.parametrize(
    "corpo",
    [
        {"pergunta": "Qual o prazo?", "contexto": "lição sobre prazos"},
        {"pergunta": "Meu CPF é 529.982.247-25, qual o prazo?"},
    ],
)
def test_pergunta_com_contexto_ou_dado_pessoal_nao_entra_no_cache(corpo):
    c, retr, _ = cliente()
    with c:
        esperar_pronto(c)
        c.post("/responder", json=corpo)
        c.post("/responder", json=corpo)
        assert c.get("/saude").json()["cache"]["entradas"] == 0
    assert len(retr.perguntas) == 2


def test_recusa_nao_entra_no_cache():
    c, _, _ = cliente(gw=GatewayFalso(SEM_RESPOSTA))
    with c:
        esperar_pronto(c)
        c.post("/responder", json={"pergunta": "Qual o prazo?"})
        assert c.get("/saude").json()["cache"]["entradas"] == 0


def test_cache_vence_e_descarta_o_mais_antigo():
    agora = [0.0]
    guardadas = CacheDeRespostas(maximo=2, validade_s=10, relogio=lambda: agora[0])
    resposta = Resposta("ok [1]", False, [Citacao(1, "Lei", None, "https://x", "t")], citacao_valida=True)
    a, b, d = (guardadas.chave(p) for p in ("primeira", "segunda", "terceira"))
    for chave in (a, b, d):
        guardadas.guardar(chave, resposta)
    assert guardadas.obter(a) is None and guardadas.obter(d) is resposta
    agora[0] = 11
    assert guardadas.obter(d) is None


def test_preparo_adianta_a_busca_e_a_leitura_sem_responder():
    gw = GatewayQueAquece()
    c, retr, _ = cliente(gw=gw)
    with c:
        esperar_pronto(c)
        antes = len(gw.aquecidos)
        r = c.post("/preparar", json={"pergunta": "Qual o prazo de prescrição"})
    assert r.status_code == 202 and r.json() == {"aceito": True}
    assert [p for p, _ in retr.perguntas] == ["Qual o prazo de prescrição"]
    assert len(gw.aquecidos) == antes + 1 and gw.usuarios == []
    assert gw.sem_trocar_de_modelo is True


def test_so_a_partida_pode_carregar_o_modelo():
    gw = GatewayQueAquece()
    c, _, _ = cliente(gw=gw)
    with c:
        esperar_pronto(c)
    assert gw.sem_trocar_de_modelo is False


def test_preparo_mascara_dados_pessoais_e_ignora_pergunta_sem_fonte():
    gw = GatewayQueAquece()
    c, retr, _ = cliente(RetrieverFalso(score_rerank=0.001), gw)
    with c:
        esperar_pronto(c)
        antes = len(gw.aquecidos)
        c.post("/preparar", json={"pergunta": "Meu CPF é 529.982.247-25 e quero saber"})
        assert c.post("/preparar", json={"pergunta": "curta"}).status_code == 422
    assert "529.982" not in retr.perguntas[0][0]
    assert len(gw.aquecidos) == antes


def test_responder_propaga_data_coleta_na_citacao():
    h = hit()
    h.registro.data_coleta = "2026-11-17T14:42:39Z"

    class RetrComData(RetrieverFalso):
        def buscar(self, pergunta, k):
            self.perguntas.append((pergunta, k))
            return [h]

    c, _, _ = cliente(RetrComData())
    with c:
        esperar_pronto(c)
        r = c.post("/responder", json={"pergunta": "Qual o prazo do plano?"})
    assert r.status_code == 200
    assert r.json()["citacoes"][0]["data_coleta"] == "2026-11-17T14:42:39Z"


def test_trilha_licao_gera_uma_licao_so_com_o_tema():
    import json as _json

    opcoes = [{"texto": t, "explicacao": f"Sobre {t} [1]."} for t in ("Cinco anos", "Um ano", "Dez anos", "Sem prazo", "Dois anos")]
    perguntas = {"perguntas": [
        {"enunciado": "Qual é o prazo máximo do plano de pagamento?", "opcoes": opcoes, "certa": 0, "feedback": "Até cinco anos [1]."},
        {"enunciado": "Quantos anos pode durar o plano de pagamento?", "opcoes": opcoes, "certa": 0, "feedback": "Até cinco anos [1]."},
    ]}

    class Roteirizado(GatewayFalso):
        def gerar(self, chave, sistema, usuario, max_tokens=1024, json_modo=False):
            self.usuarios.append(usuario)
            texto = _json.dumps(perguntas) if json_modo else "O plano dura até cinco anos [1]."
            return Completude(texto, "qwen-falso", 1, 1, 0.0, 0.1, {})

    c, retr, _ = cliente(gw=Roteirizado())
    tema = {"id": "consignado-c2", "titulo": "Consignado", "busca": "consignado margem", "guia": "O que é a margem?"}
    with c:
        esperar_pronto(c)
        r = c.post("/trilha/licao", json=tema)
    assert r.status_code == 200
    licao = r.json()["licao"]
    assert licao["id"] == "consignado-c2" and len(licao["perguntas"]) == 2
    assert all(len(p["opcoes"]) == 5 for p in licao["perguntas"])
    assert retr.perguntas[0] == ("consignado margem", 4)


def test_trilha_licao_sem_fonte_devolve_null():
    c, _, _ = cliente(retr=RetrieverFalso(score_rerank=0.001))
    with c:
        esperar_pronto(c)
        r = c.post("/trilha/licao", json={"id": "x", "titulo": "X", "busca": "x", "guia": "x?"})
    assert r.status_code == 200 and r.json() == {"licao": None}


def _vetores(mapa):
    """Embedder de mentira: cada pergunta vira o vetor que o teste mandou."""
    import numpy as np

    return lambda p: np.asarray(mapa[p], dtype=np.float32)


def _resposta_com_fonte():
    return Resposta("ok [1]", False, [Citacao(1, "Lei", None, "https://x", "t")], citacao_valida=True)


def test_cache_semantico_acerta_a_mesma_pergunta_com_outras_palavras():
    v = {"Qual o prazo para limpar meu nome?": [1, 0, 0], "Em quanto tempo meu nome sai do cadastro?": [0.97, 0.243, 0]}
    cache = CacheDeRespostas(vetorizar=_vetores(v))
    resposta = _resposta_com_fonte()
    cache.guardar(cache.chave("Qual o prazo para limpar meu nome?", "v1"), resposta)
    assert cache.obter(cache.chave("Em quanto tempo meu nome sai do cadastro?", "v1")) is resposta
    assert cache.acertos_semanticos == 1
    assert cache.obter(cache.chave("Em quanto tempo meu nome sai do cadastro?", "v2")) is None  # outro acervo


def test_cache_semantico_nao_confunde_com_e_sem_nem_numeros_diferentes():
    v = {"Demissão com justa causa tira o FGTS?": [1, 0], "Demissão sem justa causa tira o FGTS?": [0.99, 0.141],
         "Juros de 2% ao mês é abusivo?": [0, 1], "Juros de 8% ao mês é abusivo?": [0.01, 0.9999]}
    cache = CacheDeRespostas(vetorizar=_vetores(v))
    cache.guardar(cache.chave("Demissão com justa causa tira o FGTS?"), _resposta_com_fonte())
    cache.guardar(cache.chave("Juros de 2% ao mês é abusivo?"), _resposta_com_fonte())
    assert cache.obter(cache.chave("Demissão sem justa causa tira o FGTS?")) is None
    assert cache.obter(cache.chave("Juros de 8% ao mês é abusivo?")) is None


def test_cache_semantico_abaixo_do_limiar_nao_acerta():
    v = {"a pergunta": [1, 0], "outra pergunta": [0.9, 0.436]}
    cache = CacheDeRespostas(vetorizar=_vetores(v))
    cache.guardar(cache.chave("a pergunta"), _resposta_com_fonte())
    assert cache.obter(cache.chave("outra pergunta")) is None


def test_cache_semantico_conta_negacoes_e_verbos_que_invertem_o_pedido():
    from pandora_rag.generate.cache import decisivas, normalizar_pergunta

    def d(p):
        return decisivas(normalizar_pergunta(p))

    assert d("Como evitar que o consumo domine?") != d("Como permitir que o consumo domine?")
    assert d("pessoas que não são ER") != d("pessoas que não são inadimplentes e não são ER")
    assert d("Qual o prazo para limpar meu nome?") == d("Em quanto tempo limpo meu nome?")
