import json

import httpx
import pytest

from pandora_api.adaptadores.dados.trilha_json import TrilhaEmArquivo, etapa_de_dados, etapa_para_dados
from pandora_api.adaptadores.rag.http import AssistenteHttp, GeradorDeLicoesHttp
from pandora_api.dominio.erros import AssistenteIndisponivel
from pandora_api.dominio.trilha import N_OPCOES, TEMAS, escolher_temas


def test_lista_as_etapas_no_formato_do_caminho(cliente):
    r = cliente.get("/trilha")
    assert r.status_code == 200
    assert r.json() == [
        {"n": 3, "t": "Rotativo", "x": 288, "lado": "e", "marco": None, "emblema": "espiral", "licao_id": "rotativo"}
    ]


def test_licao_traz_explicacao_fontes_e_perguntas(cliente):
    d = cliente.get("/trilha/licoes/rotativo").json()
    assert d["titulo"] == "Rotativo" and d["citacoes_explicacao"] == [1] and d["fontes"][0]["artigo"] == "Art. 104-A"
    p = d["perguntas"][0]
    assert p["certa"] == 0 and p["opcoes"][p["certa"]]["texto"] == "Cinco anos" and p["citacoes"] == [1]


def test_cada_alternativa_ja_vem_com_a_explicacao(cliente):
    """A explicação é carregada com a pergunta: responder não pede nada à API."""
    opcoes = cliente.get("/trilha/licoes/rotativo").json()["perguntas"][0]["opcoes"]
    assert len(opcoes) == 5
    assert all(o["explicacao"] for o in opcoes)
    assert opcoes[1] == {"texto": "Um ano", "explicacao": "Não: um ano é menos do que o limite [1]."}


def test_licao_inexistente_devolve_404(cliente):
    r = cliente.get("/trilha/licoes/nao-existe")
    assert r.status_code == 404 and r.json()["type"] == "urn:pandora:erro:licao-nao-encontrada"


def test_porque_monta_pergunta_completa_para_a_busca(cliente, assistente):
    r = cliente.post("/trilha/licoes/rotativo/porque", json={"pergunta_idx": 0, "opcao": 1})
    assert r.status_code == 200 and r.json()["citacoes"][0]["n"] == 1
    pergunta, contexto = assistente.chamadas[0]
    assert 'Qual o prazo máximo do plano de pagamento? Por que a resposta correta é "Cinco anos"?' in pergunta
    assert 'E por que não "Um ano"?' in pergunta
    assert "Resposta escolhida pela pessoa: Um ano" in contexto


def test_porque_de_quem_acertou_nao_pergunta_pela_errada(cliente, assistente):
    cliente.post("/trilha/licoes/rotativo/porque", json={"pergunta_idx": 0, "opcao": 0})
    assert "E por que não" not in assistente.chamadas[0][0]


@pytest.mark.parametrize("corpo", [{"pergunta_idx": 5, "opcao": 0}, {"pergunta_idx": 0, "opcao": 9}])
def test_porque_com_indice_fora_da_lição_devolve_422(cliente, assistente, corpo):
    r = cliente.post("/trilha/licoes/rotativo/porque", json=corpo)
    assert r.status_code == 422 and assistente.chamadas == []


def test_porque_valida_corpo_e_licao(cliente):
    assert cliente.post("/trilha/licoes/rotativo/porque", json={"pergunta_idx": -1, "opcao": 0}).status_code == 422
    assert cliente.post("/trilha/licoes/x/porque", json={"pergunta_idx": 0, "opcao": 0}).status_code == 404


def test_porque_com_assistente_fora_do_ar_devolve_503(cliente, assistente):
    assistente.indisponivel = True
    assert cliente.post("/trilha/licoes/rotativo/porque", json={"pergunta_idx": 0, "opcao": 0}).status_code == 503


# --- adaptador do RAG ------------------------------------------------------


def _cliente_http(manipulador):
    return httpx.Client(base_url="http://rag", transport=httpx.MockTransport(manipulador))


def test_adaptador_traduz_a_resposta_do_rag():
    def rag(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/responder" and json.loads(req.content) == {"pergunta": "q", "k": 3, "contexto": "ctx"}
        return httpx.Response(
            200,
            json={
                "texto": "ok [1]",
                "abstencao": False,
                "motivo": "ok",
                "modelo": "qwen",
                "latencia_s": 1.0,
                "citacoes": [{"n": 1, "norma": "N", "artigo": None, "link": "https://x", "trecho": "t"}],
            },
        )

    r = AssistenteHttp("http://rag", _cliente_http(rag)).responder("q", "ctx")
    assert r.texto == "ok [1]" and r.citacoes[0].norma == "N" and r.citacoes[0].artigo is None and not r.crise


@pytest.mark.parametrize(
    "resposta",
    [
        httpx.Response(503, json={"detail": "carregando"}),
        httpx.Response(502, text="x"),
        httpx.Response(200, text="não é json"),
        httpx.Response(200, json={"texto": "falta o resto"}),
    ],
)
def test_adaptador_converte_falhas_em_assistente_indisponivel(resposta):
    with pytest.raises(AssistenteIndisponivel):
        AssistenteHttp("http://rag", _cliente_http(lambda req: resposta)).responder("q")


def test_adaptador_converte_timeout_e_conexao_recusada():
    def cai(req):
        raise httpx.ConnectError("recusada")

    with pytest.raises(AssistenteIndisponivel):
        AssistenteHttp("http://rag", _cliente_http(cai)).responder("q")


# --- conteúdo gerado -------------------------------------------------------


OPCOES = [{"texto": t, "explicacao": f"Sobre {t} [1]."} for t in "abcde"]


def _pergunta(opcoes):
    return {"enunciado": "P?", "opcoes": opcoes, "certa": 0, "feedback": "f [1]", "citacoes": [1]}


def _doc(**mudancas):
    licao = {
        "id": "a",
        "titulo": "A",
        "explicacao": "Texto [1].",
        "citacoes_explicacao": [1],
        "fontes": [{"n": 1, "norma": "N", "artigo": "Art. 1", "link": "https://x", "trecho": "t"}],
        "perguntas": [
            {
                "enunciado": "Pergunta?",
                "opcoes": OPCOES,
                "certa": 1,
                "feedback": "Porque sim [1].",
                "citacoes": [1],
            }
        ],
    }
    licao.update(mudancas)
    return {
        "versao": "1",
        "etapas": [
            {"id": "a", "n": 1, "t": "A", "x": 70, "lado": "d", "marco": None, "emblema": "templo", "licao": licao}
        ],
    }


def _arquivo(tmp_path, doc):
    p = tmp_path / "trilha.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def test_le_o_conteudo_gerado(tmp_path):
    e = TrilhaEmArquivo(_arquivo(tmp_path, _doc())).etapas()[0]
    opcoes = e.licao.perguntas[0].opcoes
    assert [o.texto for o in opcoes] == list("abcde") and opcoes[0].explicacao == "Sobre a [1]."
    assert e.licao.fontes[0].artigo == "Art. 1"


def test_etapa_vai_ao_banco_e_volta_igual(tmp_path):
    e = TrilhaEmArquivo(_arquivo(tmp_path, _doc())).etapas()[0]
    assert etapa_de_dados(json.loads(json.dumps(etapa_para_dados(e)))) == e


@pytest.mark.parametrize(
    "mudanca",
    [
        {"explicacao": ""},
        {"fontes": []},
        {"perguntas": []},
        {"citacoes_explicacao": [7]},
        {"perguntas": [{"enunciado": "P?", "opcoes": OPCOES, "certa": 5, "feedback": "f [1]", "citacoes": [1]}]},
        {"perguntas": [{"enunciado": "P?", "opcoes": OPCOES, "certa": 0, "feedback": "f [3]", "citacoes": [3]}]},
        {"perguntas": [_pergunta(OPCOES[:3])]},  # menos de cinco alternativas
        {"perguntas": [_pergunta([*OPCOES[:4], OPCOES[0]])]},  # alternativa repetida
        {"perguntas": [_pergunta(list("abcde"))]},  # sem explicação
    ],
)
def test_rejeita_conteudo_inconsistente_na_inicializacao(tmp_path, mudanca):
    with pytest.raises(ValueError):
        TrilhaEmArquivo(_arquivo(tmp_path, _doc(**mudanca)))


def test_conteudo_real_da_trilha_carrega_e_segue_o_desenho_do_caminho():
    from pandora_api.adaptadores.dados.trilha_json import CAMINHO_PADRAO

    etapas = TrilhaEmArquivo(CAMINHO_PADRAO).etapas()
    assert [e.t for e in etapas] == [
        "Mínimo existencial",
        "Juros e CET",
        "Rotativo",
        "Repactuação",
        "Golpes e MED",
        "Reserva de emergência",
    ]
    assert [e.n for e in etapas] == [1, 2, 3, 4, 5, 6]
    for e in etapas:
        assert e.licao.perguntas and e.licao.explicacao and e.licao.fontes, e.id
        assert all(f.link.startswith("https://") for f in e.licao.fontes), e.id
        for p in e.licao.perguntas:
            assert len(p.opcoes) == N_OPCOES and all(o.explicacao for o in p.opcoes), (e.id, p.enunciado)
    # A certa não fica sempre na mesma posição.
    assert len({p.certa for e in etapas for p in e.licao.perguntas}) > 2


# --- Aprender mais ---------------------------------------------------------


def test_aprender_mais_pede_conta(cliente):
    assert cliente.get("/trilha/ciclos").status_code == 401
    assert cliente.post("/trilha/ciclos").status_code == 401


def test_aprender_mais_gera_um_ciclo_e_os_ciclos_se_acumulam(autenticado, gerador):
    assert autenticado.get("/trilha/ciclos").json() == []
    r = autenticado.post("/trilha/ciclos")
    assert r.status_code == 201
    primeiro = r.json()
    assert primeiro["numero"] == 2 and len(primeiro["etapas"]) == 3
    assert [e["n"] for e in primeiro["etapas"]] == [1, 2, 3]
    segundo = autenticado.post("/trilha/ciclos").json()
    assert segundo["numero"] == 3
    ciclos = autenticado.get("/trilha/ciclos").json()
    assert [c["id"] for c in ciclos] == [primeiro["id"], segundo["id"]]  # o antigo continua lá
    # O ciclo novo traz temas que ainda não tinham aparecido.
    ids1 = {e["licao_id"].rsplit("-c", 1)[0] for e in primeiro["etapas"]}
    ids2 = {e["licao_id"].rsplit("-c", 1)[0] for e in segundo["etapas"]}
    assert not ids1 & ids2


def test_licao_do_ciclo_so_para_quem_e_dono(autenticado, cliente):
    ciclo = autenticado.post("/trilha/ciclos").json()
    licao_id = ciclo["etapas"][0]["licao_id"]
    d = autenticado.get(f"/trilha/ciclos/{ciclo['id']}/licoes/{licao_id}").json()
    assert d["id"] == licao_id and len(d["perguntas"][0]["opcoes"]) == 5
    assert autenticado.get(f"/trilha/ciclos/{ciclo['id']}/licoes/nao-existe").status_code == 404
    outro = "00000000-0000-0000-0000-000000000000"
    r = autenticado.get(f"/trilha/ciclos/{outro}/licoes/{licao_id}")
    assert r.status_code == 404 and r.json()["type"] == "urn:pandora:erro:ciclo-nao-encontrado"
    # Outra pessoa não vê o ciclo.
    del autenticado.headers["Authorization"]
    autenticado.post("/auth/cadastro", json={"email": "bia@exemplo.com", "senha": "senha-forte-1"})
    token = autenticado.post("/auth/sessoes", json={"email": "bia@exemplo.com", "senha": "senha-forte-1"}).json()
    autenticado.headers["Authorization"] = f"Bearer {token['token']}"
    assert autenticado.get("/trilha/ciclos").json() == []
    assert autenticado.get(f"/trilha/ciclos/{ciclo['id']}/licoes/{licao_id}").status_code == 404


def test_tema_sem_fonte_da_lugar_ao_proximo(autenticado, gerador):
    gerador.sem_fonte = {t.id for t in TEMAS[:2]}
    etapas = autenticado.post("/trilha/ciclos").json()["etapas"]
    assert len(etapas) == 3 and len(gerador.temas) == 5


def test_sem_nenhuma_licao_valida_devolve_503_e_nao_guarda_nada(autenticado, gerador):
    gerador.sem_fonte = {t.id for t in TEMAS}
    r = autenticado.post("/trilha/ciclos")
    assert r.status_code == 503 and r.json()["type"] == "urn:pandora:erro:licoes-nao-geradas"
    assert autenticado.get("/trilha/ciclos").json() == []


def test_rag_fora_do_ar_devolve_503(autenticado, gerador):
    gerador.indisponivel = True
    assert autenticado.post("/trilha/ciclos").status_code == 503


def test_temas_seguem_os_dados_da_pessoa_com_consentimento(autenticado, gerador):
    sem_consentimento = autenticado.post("/trilha/ciclos").json()
    assert [e["licao_id"] for e in sem_consentimento["etapas"]][0].startswith(TEMAS[0].id)

    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    r = autenticado.post(
        "/dividas",
        json={"credor": "Banco X", "modalidade": "informal", "saldo_centavos": 100000, "dias_atraso": 0},
    )
    assert r.status_code == 201, r.text
    ciclo = autenticado.post("/trilha/ciclos").json()
    assert ciclo["etapas"][0]["licao_id"] == "emprestimo-informal-c3"
    # Ao gerador vai só o tema, sem nada da pessoa.
    assert all("Banco X" not in (t.busca + t.guia + t.titulo) for t in gerador.temas)


def test_escolha_de_temas_prioriza_sinais_e_evita_repetir():
    assert escolher_temas({"apostas"}, [], 1)[0].id == "apostas"
    todos = [t.id for t in TEMAS]
    # Tudo já visto: volta o visto há mais tempo.
    assert escolher_temas(set(), todos, 1)[0].id == todos[0]
    assert escolher_temas(set(), [*todos[1:], todos[0]], 1)[0].id == todos[1]


def test_gerador_http_manda_so_o_tema_e_le_a_licao():
    licao = _doc()["etapas"][0]["licao"]

    def rag(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/trilha/licao"
        assert json.loads(req.content) == {
            "id": "cheque-especial-c2",
            "titulo": TEMAS[0].titulo,
            "busca": TEMAS[0].busca,
            "guia": TEMAS[0].guia,
        }
        return httpx.Response(200, json={"licao": licao})

    lc = GeradorDeLicoesHttp("http://rag", _cliente_http(rag)).gerar(TEMAS[0], "cheque-especial-c2")
    assert lc is not None and lc.perguntas[0].opcoes[0].texto == "a"


@pytest.mark.parametrize("corpo", [{"licao": None}, {"licao": {"id": "x"}}])
def test_gerador_http_sem_licao_valida_devolve_none(corpo):
    gerador = GeradorDeLicoesHttp("http://rag", _cliente_http(lambda req: httpx.Response(200, json=corpo)))
    assert gerador.gerar(TEMAS[0], "x") is None


@pytest.mark.parametrize("resposta", [httpx.Response(503, json={}), httpx.Response(200, text="x")])
def test_gerador_http_converte_falhas(resposta):
    with pytest.raises(AssistenteIndisponivel):
        GeradorDeLicoesHttp("http://rag", _cliente_http(lambda req: resposta)).gerar(TEMAS[0], "x")
