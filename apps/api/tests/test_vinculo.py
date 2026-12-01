"""Contato de confiança (RF16): convite, dois consentimentos, avisos e exclusão."""

import pytest
from test_conversa import LINHA, _conferido

from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.vinculo import ALFABETO_DO_CODIGO, hash_do_codigo, limpar_nome, novo_codigo

CONVITE = {"seu_nome": "Diego", "nome_do_contato": "Ana", "avisos": ["trava_noturna", "golpe"]}


def test_codigo_nao_tem_letras_que_se_confundem():
    codigos = {novo_codigo() for _ in range(200)}
    assert len(codigos) == 200
    assert all(len(c) == 8 and set(c) <= set(ALFABETO_DO_CODIGO) for c in codigos)
    assert hash_do_codigo("abcd-efgh ") == hash_do_codigo("ABCDEFGH")


@pytest.mark.parametrize(
    "nome", ["", "   ", "a" * 41, "Ana 11999990000", "ana@exemplo.com", "golpe.com", "https://x", "<b>Ana</b>"]
)
def test_nome_nao_leva_link_telefone_nem_documento(nome):
    with pytest.raises(RespostaInvalida):
        limpar_nome(nome, "Nome")


def test_nome_aceita_acento_apostrofo_e_hifen():
    assert limpar_nome("  Maria   D'Ávila-Souza ", "Nome") == "Maria D'Ávila-Souza"


# --- API --------------------------------------------------------------------


def _entrar(cliente, email):
    cliente.post("/auth/cadastro", json={"email": email, "senha": "senha-forte-1"})
    token = cliente.post("/auth/sessoes", json={"email": email, "senha": "senha-forte-1"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def pessoas(cliente):
    return {nome: _entrar(cliente, f"{nome}@exemplo.com") for nome in ("diego", "ana", "bia", "caio", "davi")}


def _consentir(cliente, quem):
    corpo = {"finalidade": "contato_de_confianca", "versao_termo": "2026-11"}
    return cliente.post("/consentimentos", json=corpo, headers=quem).json()["id"]


def _convidar(cliente, quem, **mudancas):
    return cliente.post("/contatos", json={**CONVITE, **mudancas}, headers=quem)


def _vincular(cliente, titular, contato, **mudancas):
    criado = _convidar(cliente, titular, **mudancas).json()
    aceite = cliente.post("/contatos/convites/aceite", json={"codigo": criado["codigo"]}, headers=contato)
    assert aceite.status_code == 201, aceite.text
    return criado["contato"]["id"]


def _avisos(cliente, quem):
    return cliente.get("/avisos", headers=quem).json()


def test_convite_pede_consentimento(cliente, pessoas):
    r = _convidar(cliente, pessoas["diego"])
    assert r.status_code == 403 and "contato_de_confianca" in r.json()["detail"]


def test_convite_e_aceite_ligam_os_dois_lados(cliente, pessoas, repos):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    criado = _convidar(cliente, diego).json()
    codigo = criado["codigo"]
    assert criado["contato"]["situacao"] == "pendente"
    vinculos = repos[-2]
    assert codigo not in repr(vinculos.dados), "só o resumo do código é guardado"

    previa = cliente.post("/contatos/convites/consulta", json={"codigo": codigo.lower()}, headers=ana)
    assert previa.status_code == 200, previa.text
    assert previa.json()["de"] == "Diego" and len(previa.json()["exemplos"]) == 3
    assert "diego@exemplo.com" not in previa.text

    aceite = cliente.post("/contatos/convites/aceite", json={"codigo": codigo}, headers=ana)
    assert aceite.status_code == 201 and aceite.json()["nome"] == "Diego"
    meus = cliente.get("/contatos", headers=diego).json()
    assert [(c["nome"], c["situacao"]) for c in meus["contatos"]] == [("Ana", "ativo")]
    assert meus["consentimento_ativo"] is True and meus["maximo"] == 3
    dela = cliente.get("/contatos", headers=ana).json()
    assert dela["contatos"] == [] and [a["nome"] for a in dela["sou_contato_de"]] == ["Diego"]


def test_codigo_vale_uma_vez_e_por_sete_dias(cliente, pessoas, relogio, conteiner):
    diego, ana, bia = pessoas["diego"], pessoas["ana"], pessoas["bia"]
    _consentir(cliente, diego)
    usado = _convidar(cliente, diego).json()["codigo"]
    cliente.post("/contatos/convites/aceite", json={"codigo": usado}, headers=ana)
    de_novo = cliente.post("/contatos/convites/aceite", json={"codigo": usado}, headers=bia)
    errado = cliente.post("/contatos/convites/aceite", json={"codigo": "AAAAAAAA"}, headers=bia)
    vencido = _convidar(cliente, diego, nome_do_contato="Bia").json()["codigo"]
    relogio.avancar(days=7, seconds=1)
    bia = _entrar(cliente, "bia@exemplo.com")
    tarde = cliente.post("/contatos/convites/aceite", json={"codigo": vencido}, headers=bia)
    assert [r.status_code for r in (de_novo, errado, tarde)] == [404, 404, 404]
    assert de_novo.json() == errado.json() == tarde.json(), "a resposta não diz por que o código não vale"


def test_nao_aceita_o_proprio_convite_nem_duas_vezes_a_mesma_pessoa(cliente, pessoas):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    codigo = _convidar(cliente, diego).json()["codigo"]
    proprio = cliente.post("/contatos/convites/aceite", json={"codigo": codigo}, headers=diego)
    assert proprio.status_code == 422 and "é seu" in proprio.json()["detail"]
    cliente.post("/contatos/convites/aceite", json={"codigo": codigo}, headers=ana)
    outro = _convidar(cliente, diego).json()["codigo"]
    repetido = cliente.post("/contatos/convites/aceite", json={"codigo": outro}, headers=ana)
    assert repetido.status_code == 409


def test_no_maximo_tres_contatos_ou_convites(cliente, pessoas, relogio):
    diego = pessoas["diego"]
    _consentir(cliente, diego)
    assert [_convidar(cliente, diego).status_code for _ in range(4)] == [201, 201, 201, 409]
    relogio.avancar(days=8)
    diego = _entrar(cliente, "diego@exemplo.com")
    assert _convidar(cliente, diego).status_code == 201, "convite vencido não ocupa vaga"


def test_tentativas_de_codigo_sao_limitadas_por_conta(cliente, pessoas):
    ana = pessoas["ana"]
    respostas = [
        cliente.post("/contatos/convites/consulta", json={"codigo": "AAAAAAAA"}, headers=ana).status_code
        for _ in range(11)
    ]
    assert respostas == [404] * 10 + [429]
    outra = cliente.post("/contatos/convites/consulta", json={"codigo": "AAAAAAAA"}, headers=pessoas["bia"])
    assert outra.status_code == 404


def test_pausa_noturna_avisa_quem_foi_escolhido_sem_dados(cliente, pessoas):
    diego, ana, bia = pessoas["diego"], pessoas["ana"], pessoas["bia"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    _vincular(cliente, diego, bia, nome_do_contato="Bia", avisos=["golpe"])
    trava = cliente.post("/travas", json={"tipo": "pausa_noturna"}, headers=diego).json()

    pedido = cliente.post(f"/travas/{trava['id']}/desligamento", headers=diego)

    assert pedido.status_code == 200 and pedido.json()["contatos_avisados"] == 1
    (aviso,) = _avisos(cliente, ana)
    assert aviso["tipo"] == "trava_noturna" and aviso["de"] == "Diego" and aviso["lido_em"] is None
    assert aviso["texto"].startswith("Diego pediu para desligar a pausa noturna. Ela continua ligada")
    assert set(aviso) == {"id", "tipo", "de", "texto", "criado_em", "lido_em"}
    assert _avisos(cliente, bia) == [] and _avisos(cliente, diego) == []
    repetido = cliente.post(f"/travas/{trava['id']}/desligamento", headers=diego)
    assert repetido.json()["contatos_avisados"] == 0 and len(_avisos(cliente, ana)) == 1


def test_aviso_pos_renda_nao_avisa_ninguem(cliente, pessoas):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    trava = cliente.post("/travas", json={"tipo": "aviso_pos_renda", "dia_da_semana": 4}, headers=diego).json()
    cliente.post(f"/travas/{trava['id']}/desligamento", headers=diego)
    assert _avisos(cliente, ana) == []


def test_golpe_na_conferencia_e_na_conversa_avisa_uma_vez_por_hora(cliente, pessoas, assistente, relogio):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    assistente.resposta = _conferido(fraude=True)

    conferencia = cliente.post("/verificacoes", data={"linha_digitavel": LINHA}, headers=diego)
    conversa = cliente.post("/chat", json={"pergunta": "Esse boleto é golpe?"}, headers=diego)

    assert conferencia.json()["contatos_avisados"] == 1
    assert conversa.json()["verificacao"]["contatos_avisados"] == 1, "já avisado há menos de uma hora"
    (aviso,) = _avisos(cliente, ana)
    assert aviso["tipo"] == "golpe" and LINHA not in aviso["texto"]
    relogio.avancar(hours=1, seconds=1)
    cliente.post("/verificacoes", data={"linha_digitavel": LINHA}, headers=diego)
    assert len(_avisos(cliente, ana)) == 2


def test_documento_sem_golpe_nao_avisa(cliente, pessoas, assistente):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    assistente.resposta = _conferido()
    r = cliente.post("/verificacoes", data={"linha_digitavel": LINHA}, headers=diego)
    assert r.json()["contatos_avisados"] == 0 and _avisos(cliente, ana) == []


def test_falha_no_aviso_nao_derruba_a_conferencia(cliente, pessoas, assistente, repos):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    assistente.resposta = _conferido(fraude=True)

    def quebra(_):
        raise RuntimeError("banco fora")

    repos[-1].salvar = quebra
    r = cliente.post("/verificacoes", data={"linha_digitavel": LINHA}, headers=diego)
    assert r.status_code == 200 and r.json()["veredito"] == "pare" and r.json()["contatos_avisados"] == 0


def test_pedido_de_ajuda_chega_a_todos_e_nao_se_repete(cliente, pessoas):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana, avisos=[])

    primeiro = cliente.post("/contatos/pedidos-de-ajuda", headers=diego).json()
    segundo = cliente.post("/contatos/pedidos-de-ajuda", headers=diego).json()

    assert primeiro == {"avisados": 1, "ja_avisados": 0} and segundo == {"avisados": 0, "ja_avisados": 1}
    assert [a["texto"] for a in _avisos(cliente, ana)] == ["Diego pediu para você entrar em contato."]
    enviados = cliente.get("/contatos", headers=diego).json()["contatos"][0]["avisos_enviados"]
    assert [a["tipo"] for a in enviados] == ["pedido_de_ajuda"] and set(enviados[0]) == {"tipo", "texto", "criado_em"}


def test_sem_contato_o_pedido_diz_que_ninguem_foi_avisado(cliente, pessoas):
    diego = pessoas["diego"]
    _consentir(cliente, diego)
    assert cliente.post("/contatos/pedidos-de-ajuda", headers=diego).json() == {"avisados": 0, "ja_avisados": 0}


def test_revogar_o_consentimento_para_os_avisos_e_os_convites(cliente, pessoas, assistente):
    diego, ana, bia = pessoas["diego"], pessoas["ana"], pessoas["bia"]
    consentimento = _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    aberto = _convidar(cliente, diego, nome_do_contato="Bia").json()["codigo"]
    cliente.post(f"/consentimentos/{consentimento}/revogacao", headers=diego)
    assistente.resposta = _conferido(fraude=True)

    conferencia = cliente.post("/verificacoes", data={"linha_digitavel": LINHA}, headers=diego)

    assert conferencia.json()["contatos_avisados"] == 0 and _avisos(cliente, ana) == []
    assert cliente.post("/contatos/pedidos-de-ajuda", headers=diego).status_code == 403
    assert cliente.post("/contatos/convites/aceite", json={"codigo": aberto}, headers=bia).status_code == 404
    assert cliente.get("/contatos", headers=diego).json()["consentimento_ativo"] is False


def test_o_contato_sai_e_quem_convidou_fica_sabendo(cliente, pessoas):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    vinculo = _vincular(cliente, diego, ana)
    cliente.post("/contatos/pedidos-de-ajuda", headers=diego)

    assert cliente.delete(f"/contatos/{vinculo}", headers=ana).status_code == 204

    assert _avisos(cliente, ana) == [] and cliente.get("/contatos", headers=ana).json()["sou_contato_de"] == []
    (meu,) = cliente.get("/contatos", headers=diego).json()["contatos"]
    assert meu["situacao"] == "encerrado" and meu["avisos_enviados"] == []
    assert cliente.post("/contatos/pedidos-de-ajuda", headers=diego).json()["avisados"] == 0
    assert cliente.delete(f"/contatos/{vinculo}", headers=diego).status_code == 204
    assert cliente.get("/contatos", headers=diego).json()["contatos"] == []


def test_quem_convidou_encerra_e_apaga_os_avisos(cliente, pessoas):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    vinculo = _vincular(cliente, diego, ana)
    cliente.post("/contatos/pedidos-de-ajuda", headers=diego)
    cliente.delete(f"/contatos/{vinculo}", headers=diego)
    assert _avisos(cliente, ana) == [] and cliente.get("/contatos", headers=ana).json()["sou_contato_de"] == []


def test_terceiro_nao_mexe_no_vinculo_nem_nos_avisos(cliente, pessoas):
    diego, ana, caio = pessoas["diego"], pessoas["ana"], pessoas["caio"]
    _consentir(cliente, diego)
    vinculo = _vincular(cliente, diego, ana)
    cliente.post("/contatos/pedidos-de-ajuda", headers=diego)
    aviso = _avisos(cliente, ana)[0]["id"]

    assert cliente.delete(f"/contatos/{vinculo}", headers=caio).status_code == 404
    assert cliente.patch(f"/contatos/{vinculo}", json={"avisos": []}, headers=ana).status_code == 404
    assert cliente.post(f"/avisos/{aviso}/leitura", headers=caio).status_code == 404
    assert cliente.post(f"/avisos/{aviso}/leitura", headers=diego).status_code == 404
    lido = cliente.post(f"/avisos/{aviso}/leitura", headers=ana)
    assert lido.status_code == 200 and lido.json()["lido_em"] is not None


def test_escolha_de_avisos_pode_mudar(cliente, pessoas):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    vinculo = _vincular(cliente, diego, ana)
    r = cliente.patch(f"/contatos/{vinculo}", json={"avisos": ["golpe", "golpe"]}, headers=diego)
    assert r.json()["avisos"] == ["golpe"]
    assert cliente.patch(f"/contatos/{vinculo}", json={"avisos": ["pedido_de_ajuda"]}, headers=diego).status_code == 422


@pytest.mark.parametrize("quem_apaga", ["diego", "ana"])
def test_apagar_a_conta_desfaz_o_vinculo_e_os_avisos(cliente, pessoas, repos, quem_apaga):
    diego, ana = pessoas["diego"], pessoas["ana"]
    _consentir(cliente, diego)
    _vincular(cliente, diego, ana)
    cliente.post("/contatos/pedidos-de-ajuda", headers=diego)

    assert cliente.delete("/eu/dados", headers=pessoas[quem_apaga]).status_code == 204

    vinculos, avisos = repos[-2], repos[-1]
    assert avisos.dados == {}
    if quem_apaga == "diego":
        assert vinculos.dados == {}
        assert cliente.get("/contatos", headers=ana).json()["sou_contato_de"] == []
    else:
        (meu,) = cliente.get("/contatos", headers=diego).json()["contatos"]
        assert meu["situacao"] == "encerrado"
        assert all(v.contato_id is None for v in vinculos.dados.values())
