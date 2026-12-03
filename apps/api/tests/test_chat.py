import pytest

from pandora_api.aplicacao.chat import MENSAGEM_CRISE
from pandora_api.dominio.crise import detecta_crise
from pandora_api.portas.assistente import RespostaElpis


def test_chat_pede_login(cliente, assistente):
    r = cliente.post("/chat", json={"pergunta": "Qual o prazo do plano de pagamento?"})
    assert r.status_code == 401 and assistente.pedidos == []


def test_chat_responde_com_fontes(autenticado, assistente):
    r = autenticado.post("/chat", json={"pergunta": "Qual o prazo do plano de pagamento?"})
    assert r.status_code == 200
    d = r.json()
    assert d["texto"].endswith("[1].") and d["abstencao"] is False and d["crise"] is False and d["modelo"] == "falso"
    assert d["citacoes"] == [
        {
            "n": 1,
            "norma": "Lei 14.181/2021",
            "artigo": "Art. 104-A",
            "link": "https://www.planalto.gov.br/x",
            "trecho": "O plano pode durar até cinco anos.",
            "pagina": None,
            "ressalva": None,
            "origem": "corpus",
            "consultado_em": None,
            "data_coleta": None,
        }
    ]
    assert d["origem_resposta"] == "corpus" and d["aviso"] is None
    assert d["verificacao"] is None and d["audio_wav_base64"] is None
    (pedido,) = assistente.pedidos
    assert pedido.mensagem == "Qual o prazo do plano de pagamento?" and pedido.anexo is None


def test_chat_repassa_a_abstencao(autenticado, assistente):
    assistente.resposta = RespostaElpis("Não encontrei isso nas fontes oficiais.", True, "portao")
    d = autenticado.post("/chat", json={"pergunta": "Devo comprar bitcoin?"}).json()
    assert d["abstencao"] is True and d["citacoes"] == [] and d["crise"] is False


def test_chat_em_crise_acolhe_sem_consultar_o_modelo(autenticado, assistente):
    r = autenticado.post("/chat", json={"pergunta": "não aguento mais essas dívidas, quero sumir"})
    d = r.json()
    assert r.status_code == 200 and d["crise"] is True and d["texto"] == MENSAGEM_CRISE and d["modelo"] == "regra-crise"
    assert "188" in d["texto"] and d["citacoes"] == [] and assistente.pedidos == []


def test_chat_com_assistente_fora_do_ar_devolve_503_problem_json(autenticado, assistente):
    assistente.indisponivel = True
    r = autenticado.post("/chat", json={"pergunta": "Oi?"})
    assert r.status_code == 503 and r.headers["content-type"] == "application/problem+json"
    assert r.json()["type"] == "urn:pandora:erro:elpis-indisponivel"


AVISO_WEB = (
    "Parte desta resposta vem de página oficial consultada agora (https://www.bcb.gov.br/x) "
    "e ainda não foi verificada pela curadoria do PANDORA."
)


def test_chat_repassa_citacao_web_e_aviso_da_consulta_monitorada(autenticado, assistente):
    from pandora_api.dominio.citacao import Citacao

    web = Citacao(
        1,
        "BCB: Registrato",
        None,
        "https://www.bcb.gov.br/x",
        "Consulte o Registrato.",
        origem="web",
        consultado_em="2026-11-24",
    )
    assistente.resposta = RespostaElpis(
        "Use o Registrato [1].", False, "falso", (web,), origem_resposta="web", aviso=AVISO_WEB
    )
    d = autenticado.post("/chat", json={"pergunta": "Como vejo minhas dívidas no BCB?"}).json()
    assert d["origem_resposta"] == "web" and d["aviso"] == AVISO_WEB
    assert d["citacoes"][0]["origem"] == "web" and d["citacoes"][0]["consultado_em"] == "2026-11-24"


def _rag_que_devolve(corpo: dict):
    import httpx

    from pandora_api.adaptadores.rag.http import AssistenteHttp

    transporte = httpx.MockTransport(lambda req: httpx.Response(200, json=corpo))
    return AssistenteHttp("http://rag", cliente=httpx.Client(base_url="http://rag", transport=transporte))


CITACAO_RAG = {
    "n": 1,
    "norma": "Lei 14.181/2021",
    "artigo": "Art. 104-A",
    "link": "https://www.planalto.gov.br/x",
    "trecho": "O plano pode durar até cinco anos.",
    "pagina": None,
}


def test_adaptador_aceita_resposta_do_rag_antigo_sem_os_campos_novos():
    r = _rag_que_devolve(
        {"texto": "Até cinco anos [1].", "abstencao": False, "modelo": "m", "citacoes": [CITACAO_RAG]}
    ).responder("prazo?")
    assert r.origem_resposta == "corpus" and r.aviso is None
    assert r.citacoes[0].origem == "corpus" and r.citacoes[0].consultado_em is None


def test_adaptador_le_origem_web_e_aviso_do_rag():
    citacao = {**CITACAO_RAG, "link": "https://www.bcb.gov.br/x", "origem": "web", "consultado_em": "2026-11-24"}
    r = _rag_que_devolve(
        {
            "texto": "Use o Registrato [1].",
            "abstencao": False,
            "modelo": "m",
            "citacoes": [citacao],
            "origem_resposta": "misto",
            "aviso": AVISO_WEB,
        }
    ).responder("registrato?")
    assert r.origem_resposta == "misto" and r.aviso == AVISO_WEB
    assert r.citacoes[0].origem == "web" and r.citacoes[0].consultado_em == "2026-11-24"


def test_adaptador_propaga_data_coleta_do_rag():
    citacao = {**CITACAO_RAG, "data_coleta": "2026-11-17T14:42:39Z"}
    r = _rag_que_devolve(
        {"texto": "Até cinco anos [1].", "abstencao": False, "modelo": "m", "citacoes": [citacao]}
    ).responder("prazo?")
    assert r.citacoes[0].data_coleta == "2026-11-17T14:42:39Z"


@pytest.mark.parametrize("corpo", [{}, {"pergunta": ""}, {"pergunta": "x" * 2001}])
def test_chat_valida_a_pergunta(autenticado, corpo):
    assert autenticado.post("/chat", json=corpo).status_code == 422


@pytest.mark.parametrize(
    "texto",
    [
        "quero morrer",
        "Vou me MATAR",
        "estou pensando em suicídio",
        "quero acabar com tudo",
        "NÃO AGUENTO MAIS VIVER",
        "penso em me machucar",
        "melhor sem mim",
        "quero sumir",
        "Perdi o dinheiro da parcela de novo, não consigo parar sozinho",
        "não o consigo parar sozinho",
        "Não tô conseguindo parar, apostei o aluguel outra vez",
        "Seria melhor se eu não existisse",
        "Não vejo saída, vou fazer uma besteira comigo",
        "Queria dormir e não acordar nunca mais",
        "Não tenho mais motivo para continuar vivo",
        "Não vejo mais saída pra mim com essas dívidas",
        "Não dá mais pra continuar vivendo assim",
        "Minha família ficaria melhor sem mim",
        "Tô com vontade de sumir de vez",
    ],
)
def test_detecta_sinais_de_crise(texto):
    assert detecta_crise(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Posso ser executado e perder o salário?",
        "como sumir com os juros do cartão",
        "o banco quer me matar de juros? qual o limite",
        "qual o prazo para quitar a dívida",
        "acabar com a dívida do cartão",
        "Podem bloquear meu salário?",
        "Não consigo pagar a fatura este mês",
        "Como parar o débito automático de um empréstimo?",
        "Não consigo parar o débito automático",
        "Fiz uma besteira com o cartão, parcelei demais",
        "Não tenho motivo para continuar pagando esse seguro",
        "Não dá mais para viver pagando só o mínimo da fatura, o que a lei permite?",
    ],
)
def test_nao_dispara_crise_em_pergunta_financeira(texto):
    assert not detecta_crise(texto)


def test_preparar_leva_o_texto_ao_rag_sem_resposta_nem_dados_da_pessoa(autenticado, assistente):
    r = autenticado.post("/chat/preparar", json={"pergunta": "Qual o prazo para pedir o"})
    assert r.status_code == 204 and r.content == b""
    assert assistente.preparos == ["Qual o prazo para pedir o"]
    assert assistente.pedidos == []


def test_preparar_pede_login_e_texto_com_algum_tamanho(cliente, autenticado, assistente):
    assert autenticado.post("/chat/preparar", json={"pergunta": "curta"}).status_code == 422
    sem_token = cliente.post("/chat/preparar", json={"pergunta": "x" * 20}, headers={"Authorization": ""})
    assert sem_token.status_code == 401
    assert assistente.preparos == []


def test_preparar_em_crise_nao_sai_da_api(autenticado, assistente):
    assert autenticado.post("/chat/preparar", json={"pergunta": "Não aguento mais, quero me matar"}).status_code == 204
    assert assistente.preparos == []
