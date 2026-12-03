"""Open Finance (RF01): rotas e casos de uso, com um agregador de mentira."""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from falsos import ITEM, lancamento
from fastapi.testclient import TestClient

from pandora_api.adaptadores.http.app import criar_app
from pandora_api.aplicacao import open_finance as casos
from pandora_api.dominio.transacao import Categoria, FormaPagamento
from pandora_api.portas.open_finance import SituacaoNoBanco

AVISO_PLUGGY = {"event": "item/updated", "eventId": "e1", "itemId": str(ITEM), "clientUserId": "qualquer"}


@pytest.fixture
def com_consentimento(autenticado) -> TestClient:
    autenticado.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return autenticado


@pytest.fixture
def eu(com_consentimento, repos) -> str:
    """Id da conta de quem está autenticado: é o que o PANDORA informa ao agregador."""
    return str(next(iter(repos[0].dados)))


@pytest.fixture
def item(banco, eu) -> UUID:
    banco.lancamentos = [
        lancamento("salario", 285000, "CREDITO SALARIO", dia=5, mcc=None, categoria=Categoria.RENDA),
        lancamento("mercado", -12345, dia=6),
    ]
    return banco.criar_item(eu)


def _conectar(cliente, item_id=ITEM):
    return cliente.post("/open-finance/conexoes", json={"item_id": str(item_id)})


def _conexao(cliente) -> dict:
    (unica,) = cliente.get("/open-finance/conexoes").json()
    return unica


def _transacoes(cliente) -> list[dict]:
    return cliente.get("/transacoes", params={"por_pagina": 200}).json()["itens"]


# --- chave de conexão --------------------------------------------------------


def test_chave_de_conexao_exige_consentimento(autenticado, banco):
    r = autenticado.post("/open-finance/token")
    assert r.status_code == 403
    assert banco.tokens == []


def test_chave_de_conexao_leva_o_id_da_conta(com_consentimento, banco, eu):
    r = com_consentimento.post("/open-finance/token")
    assert r.json() == {"token": "token-de-conexao"}
    assert banco.tokens == [(eu, None)]


def test_chave_para_reabrir_uma_conexao(com_consentimento, banco, item, eu):
    conexao = _conectar(com_consentimento).json()
    com_consentimento.post("/open-finance/token", json={"conexao_id": conexao["id"]}).raise_for_status()
    assert banco.tokens[-1] == (eu, ITEM)
    r = com_consentimento.post("/open-finance/token", json={"conexao_id": str(uuid4())})
    assert r.status_code == 404


def test_sem_chaves_do_agregador_responde_503(conteiner, repos, com_consentimento):
    conteiner.open_finance._banco = None
    sem = TestClient(criar_app(conteiner))
    sem.headers = com_consentimento.headers
    for resposta in (sem.post("/open-finance/token"), _conectar(sem)):
        assert resposta.status_code == 503
        assert resposta.json()["type"] == "urn:pandora:erro:open-finance-indisponivel"
    assert sem.get("/open-finance/conexoes").json() == []


# --- conectar e importar ------------------------------------------------------


def test_conectar_importa_em_segundo_plano(com_consentimento, banco, agendador, item, relogio):
    r = _conectar(com_consentimento)
    assert r.status_code == 202
    assert (r.json()["status"], r.json()["instituicao"], r.json()["ambiente_de_testes"]) == (
        "sincronizando",
        "Pluggy Bank",
        True,
    )
    assert _transacoes(com_consentimento) == []

    agendador.rodar()

    conexao = _conexao(com_consentimento)
    assert (conexao["status"], conexao["transacoes_importadas"], conexao["avisos"]) == ("atualizada", 2, [])
    assert conexao["sincronizada_em"].startswith("2026-11-10")
    assert banco.desde == date(2025, 11, 10), "busca os últimos 12 meses"
    raio_x = com_consentimento.get("/raio-x", params={"mes": "2026-11"}).json()
    assert (raio_x["renda_centavos"], raio_x["minimo_existencial_centavos"]) == (285000, 12345)


def test_item_de_outra_pessoa_ou_inexistente_responde_404(com_consentimento, banco, agendador):
    banco.criar_item("id-de-outra-pessoa")
    for item_id in (ITEM, uuid4()):
        r = _conectar(com_consentimento, item_id)
        assert r.status_code == 404
        assert r.json()["type"] == "urn:pandora:erro:conexao-nao-encontrada"
    banco.criar_item(None)
    assert _conectar(com_consentimento).status_code == 404
    assert agendador.tarefas == []


def test_item_id_precisa_ser_um_uuid(com_consentimento):
    r = com_consentimento.post("/open-finance/conexoes", json={"item_id": "../accounts"})
    assert r.status_code == 422


def test_conectar_exige_consentimento(autenticado, banco, repos):
    banco.criar_item(str(next(iter(repos[0].dados))))
    assert _conectar(autenticado).status_code == 403


def test_conectar_de_novo_atualiza_sem_duplicar(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    mercado = next(t for t in _transacoes(com_consentimento) if t["valor_centavos"] == -12345)
    com_consentimento.patch(f"/transacoes/{mercado['id']}/categoria", json={"categoria": "SAUDE"}).raise_for_status()

    # O banco acertou o valor da compra e trouxe uma nova.
    banco.lancamentos = [
        banco.lancamentos[0],
        lancamento("mercado", -13000, dia=6),
        lancamento("farmacia", -2000, "FARMACIA", dia=7, mcc="5912"),
    ]
    _conectar(com_consentimento)
    agendador.rodar()

    transacoes = _transacoes(com_consentimento)
    assert len(transacoes) == 3
    atualizada = next(t for t in transacoes if t["id"] == mercado["id"])
    assert atualizada["valor_centavos"] == -13000
    assert (atualizada["categoria"], atualizada["origem_categoria"]) == ("SAUDE", "pessoa")
    conexao = _conexao(com_consentimento)
    assert conexao["transacoes_importadas"] == 1
    assert conexao["avisos"] == ["1 lançamento(s) foram atualizados pelo banco."]


def test_atualizar_pede_ao_agregador_e_importa_sem_abrir_a_tela(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    conexao = _conexao(com_consentimento)
    banco.lancamentos = [*banco.lancamentos, lancamento("farmacia", -2000, "FARMACIA", dia=7, mcc="5912")]

    r = com_consentimento.post(f"/open-finance/conexoes/{conexao['id']}/atualizacao")

    assert r.status_code == 202 and r.json()["status"] == "sincronizando"
    assert banco.atualizados == [item]
    assert banco.tokens == [], "não abriu a tela de conexão"
    agendador.rodar()
    assert _conexao(com_consentimento)["status"] == "atualizada"
    assert len(_transacoes(com_consentimento)) == 3


def test_atualizar_com_importacao_em_andamento_nao_pede_de_novo(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    conexao = _conexao(com_consentimento)
    r = com_consentimento.post(f"/open-finance/conexoes/{conexao['id']}/atualizacao")
    assert r.status_code == 202 and banco.atualizados == []


def test_atualizar_banco_que_pede_a_pessoa_responde_409(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    banco.precisa_da_pessoa = True
    r = com_consentimento.post(f"/open-finance/conexoes/{_conexao(com_consentimento)['id']}/atualizacao")
    assert r.status_code == 409 and r.json()["type"].endswith("conexao-precisa-da-pessoa")
    assert _conexao(com_consentimento)["status"] == "atualizada", "nada muda"


def test_atualizar_exige_consentimento(autenticado, banco):
    assert autenticado.post(f"/open-finance/conexoes/{uuid4()}/atualizacao").status_code == 403
    assert banco.atualizados == []


def test_ninguem_atualiza_a_conexao_de_outra_pessoa(com_consentimento, cliente, banco, agendador, item):
    conexao = _conectar(com_consentimento).json()
    agendador.rodar()
    cliente.post("/auth/cadastro", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"})
    sessao = cliente.post("/auth/sessoes", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"}).json()
    cabecalho = {"Authorization": f"Bearer {sessao['token']}"}
    aceite = {"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"}
    cliente.post("/consentimentos", json=aceite, headers=cabecalho)
    assert cliente.post(f"/open-finance/conexoes/{conexao['id']}/atualizacao", headers=cabecalho).status_code == 404
    assert cliente.post(f"/open-finance/conexoes/{uuid4()}/atualizacao", headers=cabecalho).status_code == 404
    assert banco.atualizados == []


def test_atualizar_com_o_agregador_fora_do_ar_responde_503(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    banco.fora_do_ar = True
    r = com_consentimento.post(f"/open-finance/conexoes/{_conexao(com_consentimento)['id']}/atualizacao")
    assert r.status_code == 503


def test_lancamento_alterado_pelo_banco_e_reclassificado(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    banco.lancamentos = [lancamento("mercado", -12345, "ALUGUEL", dia=6, mcc="6513")]
    _conectar(com_consentimento)
    agendador.rodar()
    alterada = next(t for t in _transacoes(com_consentimento) if t["valor_centavos"] == -12345)
    assert (alterada["categoria"], alterada["descricao_mascarada"]) == ("MORADIA", "ALUGUEL")


def test_pedidos_repetidos_nao_enfileiram_duas_importacoes(com_consentimento, agendador, item):
    primeira = _conectar(com_consentimento).json()
    segunda = _conectar(com_consentimento).json()
    assert primeira["id"] == segunda["id"]
    assert len(agendador.tarefas) == 1


def test_entrada_no_cartao_nunca_e_renda(com_consentimento, banco, agendador, item):
    banco.lancamentos = [
        lancamento(
            "pagamento", 50000, "PAGAMENTO RECEBIDO", forma=FormaPagamento.CARTAO_CREDITO, categoria=Categoria.RENDA
        )
    ]
    _conectar(com_consentimento)
    agendador.rodar()
    assert _transacoes(com_consentimento)[0]["categoria"] == "TRANSFERENCIA"


def test_avisa_quando_parece_a_mesma_conta_de_um_arquivo(com_consentimento, agendador, item):
    csv = b"data,valor,descricao\n2026-11-06,-123.45,SUPERMERCADO\n"
    com_consentimento.post("/extratos", files={"arquivo": ("x.csv", csv, "text/csv")}).raise_for_status()
    _conectar(com_consentimento)
    agendador.rodar()
    (aviso,) = _conexao(com_consentimento)["avisos"]
    assert aviso.startswith("1 lançamento(s) têm o mesmo dia e valor")


def test_pix_recebido_que_o_modelo_chamou_de_gasto_conta_como_renda(com_consentimento, banco, agendador, item):
    # O treino não conhece entrada como transferência: Pix de família saía como Saúde e sumia do Raio-X.
    banco.lancamentos = [
        lancamento("pix", 16700, "Transferência Recebida|***", dia=6, mcc=None, categoria=Categoria.SAUDE),
        lancamento("estorno", 5000, "ESTORNO COMPRA LOJA", dia=7, mcc=None, categoria=Categoria.ALIMENTACAO),
        lancamento("fatura", 20000, "Pagamento recebido fatura", dia=8, mcc=None, categoria=Categoria.TRANSPORTE),
    ]
    _conectar(com_consentimento)
    agendador.rodar()
    categorias = {t["descricao_mascarada"]: t["categoria"] for t in _transacoes(com_consentimento)}
    assert categorias == {
        "Transferência Recebida|***": "RENDA",
        "ESTORNO COMPRA LOJA": "TRANSFERENCIA",
        "Pagamento recebido fatura": "TRANSFERENCIA",
    }


def test_arquivo_enviado_depois_do_banco_avisa_que_pode_contar_duas_vezes(com_consentimento, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    csv = b"data,valor,descricao\n2026-11-06,-123.45,SUPERMERCADO\n"
    r = com_consentimento.post("/extratos", files={"arquivo": ("x.csv", csv, "text/csv")})
    (aviso,) = r.json()["avisos"]
    assert aviso.startswith("1 lançamento(s) têm o mesmo dia e valor de um que veio do banco")


def test_avisos_do_agregador_chegam_na_conexao(com_consentimento, banco, agendador, eu):
    banco.criar_item(eu, situacao=SituacaoNoBanco.DESATUALIZADA, incompleto=True)
    banco.avisos = ("2 lançamento(s) com data futura ficaram de fora.",)
    _conectar(com_consentimento)
    agendador.rodar()
    conexao = _conexao(com_consentimento)
    assert conexao["status"] == "atualizada"
    assert conexao["avisos"] == [*banco.avisos, casos.AVISO_DESATUALIZADA, casos.AVISO_INCOMPLETO]


# --- o agregador ainda está buscando, pede algo ou recusa ----------------------


def test_espera_o_banco_terminar(com_consentimento, banco, agendador, item):
    banco.situacoes = [SituacaoNoBanco.ATUALIZANDO] * 3 + [SituacaoNoBanco.PRONTA]
    _conectar(com_consentimento)  # a primeira consulta confere o dono
    agendador.rodar()
    assert banco.esperas == [casos.INTERVALO_ENTRE_CONSULTAS_S] * 2
    assert _conexao(com_consentimento)["status"] == "atualizada"


def test_desiste_de_esperar(com_consentimento, banco, agendador, eu):
    banco.criar_item(eu, situacao=SituacaoNoBanco.ATUALIZANDO)
    _conectar(com_consentimento)
    agendador.rodar()
    assert len(banco.esperas) == casos.CONSULTAS_ATE_DESISTIR - 1
    conexao = _conexao(com_consentimento)
    assert (conexao["status"], conexao["avisos"]) == ("falhou", [casos.AVISO_AINDA_ATUALIZANDO])


@pytest.mark.parametrize(
    ("situacao", "status", "aviso"),
    [
        (SituacaoNoBanco.AGUARDANDO_PESSOA, "aguardando_pessoa", casos.AVISO_AGUARDANDO_PESSOA),
        (SituacaoNoBanco.RECUSADA, "falhou", casos.AVISO_RECUSADA),
    ],
)
def test_banco_que_nao_libera_os_dados(com_consentimento, banco, agendador, eu, situacao, status, aviso):
    banco.criar_item(eu, situacao=situacao)
    _conectar(com_consentimento)
    agendador.rodar()
    conexao = _conexao(com_consentimento)
    assert (conexao["status"], conexao["avisos"], conexao["sincronizada_em"]) == (status, [aviso], None)
    assert _transacoes(com_consentimento) == []


def test_item_apagado_no_agregador(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    banco.itens.clear()
    agendador.rodar()
    assert _conexao(com_consentimento)["avisos"] == [casos.AVISO_REMOVIDA]


# --- falhas e corridas ---------------------------------------------------------


def _revogar(cliente):
    (consentimento,) = cliente.get("/consentimentos").json()
    cliente.post(f"/consentimentos/{consentimento['id']}/revogacao").raise_for_status()


@pytest.mark.parametrize("durante", [False, True], ids=["antes da busca", "durante a busca"])
def test_consentimento_revogado_nao_importa(com_consentimento, banco, agendador, item, durante):
    _conectar(com_consentimento)
    if durante:
        banco.antes_de_listar = lambda: _revogar(com_consentimento)
    else:
        _revogar(com_consentimento)
    agendador.rodar()
    assert _conexao(com_consentimento)["avisos"] == [casos.AVISO_CONSENTIMENTO_REVOGADO]
    assert _transacoes(com_consentimento) == []


def test_desconectar_durante_a_busca_nao_recria_nada(com_consentimento, agendador, banco, item, repos):
    conexao = _conectar(com_consentimento).json()
    banco.antes_de_listar = lambda: com_consentimento.delete(
        f"/open-finance/conexoes/{conexao['id']}"
    ).raise_for_status()
    agendador.rodar()
    assert com_consentimento.get("/open-finance/conexoes").json() == []
    assert _transacoes(com_consentimento) == []


def test_excluir_os_dados_durante_a_busca_nao_recria_nada(com_consentimento, agendador, banco, item, repos):
    _conectar(com_consentimento)
    banco.antes_de_listar = lambda: com_consentimento.delete("/eu/dados").raise_for_status()
    agendador.rodar()
    for repo in repos:
        assert not repo.dados, type(repo).__name__


def test_agregador_fora_do_ar_na_importacao(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    banco.fora_do_ar = True
    agendador.rodar()
    banco.fora_do_ar = False
    assert _conexao(com_consentimento)["avisos"] == [casos.AVISO_INDISPONIVEL]


def test_erro_inesperado_nao_vaza_conteudo_no_log(com_consentimento, banco, agendador, item, caplog):
    def estourar():
        raise RuntimeError("PIX ENVIADO JOAO PEREIRA")

    _conectar(com_consentimento)
    banco.antes_de_listar = estourar
    agendador.rodar()
    assert _conexao(com_consentimento)["status"] == "falhou"
    assert "RuntimeError" in caplog.text and "JOAO" not in caplog.text


def test_importacao_interrompida_e_marcada_na_subida(com_consentimento, item, repos):
    _conectar(com_consentimento)
    assert repos[5].interromper_pendentes(casos.AVISO_INTERROMPIDA) == 1
    assert _conexao(com_consentimento)["avisos"] == [casos.AVISO_INTERROMPIDA]


# --- desconectar e excluir ------------------------------------------------------


def test_desconectar_encerra_no_agregador_e_apaga_o_que_veio_do_banco(com_consentimento, banco, agendador, item):
    csv = b"data,valor,descricao\n2026-10-05,-10.00,PADARIA\n"
    com_consentimento.post("/extratos", files={"arquivo": ("x.csv", csv, "text/csv")}).raise_for_status()
    conexao = _conectar(com_consentimento).json()
    agendador.rodar()
    assert len(_transacoes(com_consentimento)) == 3

    assert com_consentimento.delete(f"/open-finance/conexoes/{conexao['id']}").status_code == 204

    assert banco.apagados == [ITEM]
    assert com_consentimento.get("/open-finance/conexoes").json() == []
    assert [t["descricao_mascarada"] for t in _transacoes(com_consentimento)] == ["PADARIA"]


def test_desconectar_com_o_agregador_fora_do_ar_mantem_a_conexao(com_consentimento, banco, agendador, item):
    conexao = _conectar(com_consentimento).json()
    agendador.rodar()
    banco.fora_do_ar = True
    assert com_consentimento.delete(f"/open-finance/conexoes/{conexao['id']}").status_code == 503
    banco.fora_do_ar = False
    assert _conexao(com_consentimento)["id"] == conexao["id"]
    assert len(_transacoes(com_consentimento)) == 2


def test_ninguem_ve_nem_desconecta_a_conexao_de_outra_pessoa(com_consentimento, cliente, banco, item):
    conexao = _conectar(com_consentimento).json()
    cliente.post("/auth/cadastro", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"})
    sessao = cliente.post("/auth/sessoes", json={"email": "outra@exemplo.com", "senha": "senha-forte-1"}).json()
    cabecalho = {"Authorization": f"Bearer {sessao['token']}"}
    assert cliente.get("/open-finance/conexoes", headers=cabecalho).json() == []
    assert cliente.delete(f"/open-finance/conexoes/{conexao['id']}", headers=cabecalho).status_code == 404
    assert banco.apagados == []


def test_apagar_tudo_encerra_as_conexoes_no_agregador(com_consentimento, banco, agendador, item, repos):
    _conectar(com_consentimento)
    agendador.rodar()
    assert com_consentimento.delete("/eu/dados").status_code == 204
    assert banco.apagados == [ITEM]
    for repo in repos:
        assert not repo.dados, type(repo).__name__


def test_apagar_tudo_com_o_agregador_fora_do_ar_nao_apaga_pela_metade(com_consentimento, banco, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    banco.fora_do_ar = True
    assert com_consentimento.delete("/eu/dados").status_code == 503
    assert len(_transacoes(com_consentimento)) == 2, "a conta e os dados continuam para tentar de novo"


# --- webhook -------------------------------------------------------------------


def test_aviso_do_agregador_atualiza_a_conexao(com_consentimento, cliente, banco, agendador, item, relogio):
    _conectar(com_consentimento)
    agendador.rodar()
    banco.lancamentos.append(lancamento("nova", -500, "PADARIA", dia=8))
    relogio.avancar(hours=1)

    r = cliente.post("/webhooks/pluggy", json=AVISO_PLUGGY, headers={"Authorization": ""})

    assert r.json() == {"recebido": True}
    assert len(_transacoes(com_consentimento)) == 2, "responde antes de importar"
    agendador.rodar()
    assert len(_transacoes(com_consentimento)) == 3


@pytest.mark.parametrize(
    "corpo",
    [
        {**AVISO_PLUGGY, "itemId": str(uuid4())},
        {"event": "connector/status_updated"},
        {"event": "outro/evento", "itemId": str(ITEM)},
    ],
    ids=["item desconhecido", "sem item", "evento que não interessa"],
)
def test_aviso_sem_relacao_com_uma_conexao_e_ignorado(com_consentimento, agendador, item, corpo):
    _conectar(com_consentimento)
    agendador.rodar()
    assert com_consentimento.post("/webhooks/pluggy", json=corpo).status_code == 200
    assert agendador.tarefas == []


def test_aviso_falso_nao_traz_dado_de_fora(com_consentimento, agendador, item):
    _conectar(com_consentimento)
    agendador.rodar()
    falso = {**AVISO_PLUGGY, "transactions": [{"amount": 999999}], "event": "transactions/created"}
    com_consentimento.post("/webhooks/pluggy", json=falso).raise_for_status()
    agendador.rodar()
    assert len(_transacoes(com_consentimento)) == 2


def test_sem_url_publica_nao_ha_webhook(conteiner):
    object.__setattr__(conteiner, "aceita_webhook", False)
    r = TestClient(criar_app(conteiner)).post("/webhooks/pluggy", json=AVISO_PLUGGY)
    assert r.status_code == 404


def test_credenciais_pessoais_cifradas_isolam_usuarios(conteiner):
    from falsos import BancoFalso

    from pandora_api.adaptadores.persistencia.memoria import CredenciaisOpenFinanceEmMemoria
    from pandora_api.adaptadores.seguranca.cifra import CifradorFernet
    from pandora_api.aplicacao.open_finance import OpenFinance

    cifrador = CifradorFernet("segredo-de-teste-com-32-bytes-ok")
    repo_cred = CredenciaisOpenFinanceEmMemoria()
    bancos_criados: dict[tuple[str, str], BancoFalso] = {}

    def fabrica(cid: str, csec: str) -> BancoFalso:
        if cid == "invalido":
            b = BancoFalso()
            b.fora_do_ar = True
            return b
        return bancos_criados.setdefault((cid, csec), BancoFalso())

    of = OpenFinance(
        conteiner.open_finance._conexoes,
        None,  # servidor sem chaves globais
        conteiner.open_finance._importador,
        conteiner.consentimentos,
        conteiner.relogio,
        conteiner.open_finance._agendador,
        conteiner.dividas,
        credenciais=repo_cred,
        cifrador=cifrador,
        fabrica_banco=fabrica,
    )
    object.__setattr__(conteiner, "open_finance", of)
    app = criar_app(conteiner)
    c1 = TestClient(app)
    c2 = TestClient(app)
    cad1 = c1.post("/auth/cadastro", json={"email": "u1@pandora.example", "senha": "SenhaForte!123"})
    u1_id = UUID(cad1.json()["id"])
    c2.post("/auth/cadastro", json={"email": "u2@pandora.example", "senha": "SenhaForte!123"}).raise_for_status()
    t1 = c1.post("/auth/sessoes", json={"email": "u1@pandora.example", "senha": "SenhaForte!123"}).json()["token"]
    t2 = c2.post("/auth/sessoes", json={"email": "u2@pandora.example", "senha": "SenhaForte!123"}).json()["token"]
    c1.headers["Authorization"] = f"Bearer {t1}"
    c2.headers["Authorization"] = f"Bearer {t2}"
    termo = {"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"}
    c1.post("/consentimentos", json=termo).raise_for_status()
    c2.post("/consentimentos", json=termo).raise_for_status()

    assert c1.get("/open-finance/credenciais").json()["origem"] == "nenhuma"
    assert c1.put("/open-finance/credenciais", json={"client_id": "   ", "client_secret": "x"}).status_code == 422
    assert c1.put("/open-finance/credenciais", json={"client_id": "invalido", "client_secret": "x"}).status_code == 503

    r_salva = c1.put(
        "/open-finance/credenciais",
        json={"client_id": "cid-pessoal-1234", "client_secret": "segredo-super-confidencial"},
    )
    assert r_salva.status_code == 200
    corpo = r_salva.json()
    assert corpo["origem"] == "pessoal"
    assert corpo["configurada"] is True
    assert corpo["client_id_dica"] == "cid-…1234"
    assert "segredo-super-confidencial" not in r_salva.text

    salva_no_banco = repo_cred.do_usuario(u1_id)
    assert salva_no_banco is not None
    assert "segredo-super-confidencial" not in salva_no_banco.client_secret_cifrado
    decifrado = cifrador.decifrar(salva_no_banco.client_secret_cifrado, f"{u1_id}:client_secret")
    assert decifrado == "segredo-super-confidencial"

    # Usuário 1 cria token e conecta um banco com a própria chave; Usuário 2 continua sem acesso.
    assert c1.post("/open-finance/token").status_code == 200
    banco_u1 = bancos_criados[("cid-pessoal-1234", "segredo-super-confidencial")]
    assert len(banco_u1.tokens) == 1
    assert c2.post("/open-finance/token").status_code == 503

    item_u1 = banco_u1.criar_item(str(u1_id))
    assert c1.post("/open-finance/conexoes", json={"item_id": str(item_u1)}).status_code == 202
    conteiner.open_finance._agendador.rodar()
    assert c1.get("/open-finance/conexoes").json()[0]["status"] == "atualizada"

    assert c1.delete("/open-finance/credenciais").status_code == 204
    assert c1.get("/open-finance/credenciais").json()["origem"] == "nenhuma"
    # Exclusão LGPD não trava mesmo depois de remover as credenciais pessoais.
    assert c1.delete("/eu/dados").status_code == 204
    with pytest.raises(ValueError):
        CifradorFernet("outra-chave-diferente-123").decifrar(
            salva_no_banco.client_secret_cifrado, f"{u1_id}:client_secret"
        )
