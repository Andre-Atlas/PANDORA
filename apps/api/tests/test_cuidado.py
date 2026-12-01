"""Cuidar de uma pessoa idosa (RF16, persona 08): acesso só de leitura, descontos, alertas de Pix e custos."""

from __future__ import annotations

import pytest

FINALIDADES = ("diagnostico_financeiro", "cuidado_delegado")


def _csv(linhas: list[str]) -> bytes:
    return ("data;descricao;valor;forma_pagamento;categoria\n" + "".join(f"{x}\n" for x in linhas)).encode()


def _extrato_da_dona_lurdes() -> bytes:
    linhas = []
    for mes in range(3, 11):
        linhas += [
            f"2026-{mes:02d}-05T09:00:00;INSS BENEFICIO PENSAO;1850.00;TED;RENDA",
            f"2026-{mes:02d}-05T09:05:00;RESERVA DE MARGEM RMC BANCO AZUL;-92.50;DEBITO;DIVIDA_JUROS",
            f"2026-{mes:02d}-06T09:05:00;CONTRIBUICAO ASSOCIATIVA;-45.00;DEBITO;DIVIDA_JUROS",
            f"2026-{mes:02d}-10T10:00:00;MERCADO DO BAIRRO;-420.00;DEBITO;ALIMENTACAO",
            f"2026-{mes:02d}-12T10:00:00;FARMACIA POPULAR;-310.00;DEBITO;SAUDE",
        ]
    linhas += [
        "2026-09-20T15:00:00;PIX FILHA CLARA;-300.00;PIX;TRANSFERENCIA",
        "2026-10-02T15:00:00;PIX NETA JULIA;-50.00;PIX;TRANSFERENCIA",
        "2026-11-03T22:30:00;PIX ENVIADO RAFAEL COSTA;-90.00;PIX;TRANSFERENCIA",
        "2026-11-04T15:00:00;PIX NETA JULIA;-60.00;PIX;TRANSFERENCIA",
        "2026-11-05T14:00:00;PIX PARA JOAO DESCONHECIDO;-800.00;PIX;TRANSFERENCIA",
        "2026-11-06T14:00:00;PIX FILHA CLARA;-300.00;PIX;TRANSFERENCIA",
    ]
    return _csv(linhas)


def _extrato_da_patricia() -> bytes:
    linhas = []
    for mes in (9, 10, 11):
        linhas += [
            f"2026-{mes:02d}-02T09:00:00;SALARIO CLINICA;4200.00;TED;RENDA",
            f"2026-{mes:02d}-05T09:00:00;CUIDADORA MARIA;-960.00;PIX;SAUDE",
            f"2026-{mes:02d}-07T09:00:00;FARMACIA POPULAR;-310.00;DEBITO;SAUDE",
            f"2026-{mes:02d}-08T09:00:00;FRALDAS GERIATRICAS;-280.00;DEBITO;SAUDE",
            f"2026-{mes:02d}-09T09:00:00;MERCADO DA CASA;-700.00;DEBITO;ALIMENTACAO",
        ]
    return _csv(linhas)


def _conta(cliente, email: str, finalidades=FINALIDADES, extrato: bytes | None = None) -> str:
    dados = {"email": email, "senha": "senha-forte-1"}
    cliente.post("/auth/cadastro", json=dados)
    token = cliente.post("/auth/sessoes", json=dados).json()["token"]
    _usar(cliente, token)
    for finalidade in finalidades:
        cliente.post("/consentimentos", json={"finalidade": finalidade, "versao_termo": "2026-11"})
    if extrato:
        assert cliente.post("/extratos", files={"arquivo": ("e.csv", extrato, "text/csv")}).status_code < 300
    return token


def _usar(cliente, token: str) -> None:
    cliente.headers["Authorization"] = f"Bearer {token}"


def _revogar(cliente, finalidade: str) -> None:
    for c in cliente.get("/consentimentos").json():
        if c["finalidade"] == finalidade and c["ativo"]:
            assert cliente.post(f"/consentimentos/{c['id']}/revogacao").status_code == 200


def _convidar(cliente, itens=("renda", "gastos", "descontos", "pix")) -> dict:
    corpo = {"seu_nome": "Dona Lurdes", "nome_da_cuidadora": "Patrícia", "itens": list(itens)}
    resposta = cliente.post("/cuidado/acessos", json=corpo)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


@pytest.fixture
def cuidado(cliente):
    """Dona Lurdes com extrato e convite aceito por Patrícia, que também tem extrato."""
    lurdes = _conta(cliente, "lurdes@exemplo.com", extrato=_extrato_da_dona_lurdes())
    convite = _convidar(cliente)
    acesso = convite["acessos"]["dados"][0]["id"]
    patricia = _conta(cliente, "patricia@exemplo.com", extrato=_extrato_da_patricia())
    assert cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]}).status_code == 201
    return cliente, lurdes, patricia, acesso


def test_convite_diz_o_que_aparece_antes_do_aceite(cliente):
    _conta(cliente, "lurdes@exemplo.com")
    convite = _convidar(cliente, itens=("renda", "pix"))
    assert [i["item"] for i in convite["acessos"]["aparece"]] == ["renda", "gastos", "descontos", "pix"]
    assert cliente.post("/cuidado/convites/consulta", json={"codigo": convite["codigo"]}).status_code == 422, (
        "o próprio"
    )

    _conta(cliente, "patricia@exemplo.com", finalidades=())
    previa = cliente.post("/cuidado/convites/consulta", json={"codigo": convite["codigo"]}).json()
    assert (previa["de"], previa["para"]) == ("Dona Lurdes", "Patrícia")
    assert [i["item"] for i in previa["aparece"]] == ["renda", "pix"], "só o que a titular escolheu"
    assert "Nenhum lançamento" in previa["nao_aparece"]

    sem = cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]})
    assert sem.status_code == 403, "sem autorizar, não entra"
    assert cliente.get("/cuidado/acessos").json()["recebidos"] == []


def test_convite_exige_o_consentimento_de_quem_convida(cliente):
    _conta(cliente, "lurdes@exemplo.com", finalidades=("diagnostico_financeiro",))

    corpo = {"seu_nome": "Lurdes", "nome_da_cuidadora": "Patrícia", "itens": ["renda"]}
    assert cliente.post("/cuidado/acessos", json=corpo).status_code == 403


def test_codigo_errado_vencido_ou_usado_da_a_mesma_resposta(cliente, relogio):
    _conta(cliente, "lurdes@exemplo.com")
    convite = _convidar(cliente)
    patricia = _conta(cliente, "patricia@exemplo.com")
    cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]})

    _conta(cliente, "outra@exemplo.com")
    usado = cliente.post("/cuidado/convites/consulta", json={"codigo": convite["codigo"]})
    errado = cliente.post("/cuidado/convites/consulta", json={"codigo": "ABCD-EFGH"})
    assert usado.status_code == errado.status_code == 404 and usado.json() == errado.json()

    _usar(cliente, _token(cliente, "lurdes@exemplo.com"))
    novo = _convidar(cliente)
    relogio.avancar(days=8)
    _usar(cliente, _token(cliente, "outra@exemplo.com"))
    vencido = cliente.post("/cuidado/convites/consulta", json={"codigo": novo["codigo"]})
    assert vencido.status_code == 404 and vencido.json() == errado.json()
    assert patricia


def _token(cliente, email: str) -> str:
    return cliente.post("/auth/sessoes", json={"email": email, "senha": "senha-forte-1"}).json()["token"]


def test_a_titular_ve_quem_cuida_e_a_cuidadora_ve_de_quem(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, lurdes)
    dela = cliente.get("/cuidado/acessos").json()
    assert dela["consentimento_ativo"] and dela["dados"][0]["aceito"] is True
    assert dela["dados"][0]["nome_da_cuidadora"] == "Patrícia"

    _usar(cliente, patricia)
    da_cuidadora = cliente.get("/cuidado/acessos").json()
    assert da_cuidadora["recebidos"][0]["nome_da_titular"] == "Dona Lurdes"
    assert da_cuidadora["dados"] == []


def test_um_convite_novo_troca_o_pendente(cliente):
    _conta(cliente, "lurdes@exemplo.com")
    primeiro = _convidar(cliente)
    segundo = _convidar(cliente)
    assert len(cliente.get("/cuidado/acessos").json()["dados"]) == 1

    _conta(cliente, "patricia@exemplo.com")
    assert cliente.post("/cuidado/convites/aceite", json={"codigo": primeiro["codigo"]}).status_code == 404
    assert cliente.post("/cuidado/convites/aceite", json={"codigo": segundo["codigo"]}).status_code == 201


def test_cada_titular_tem_no_maximo_duas_cuidadoras(cliente):
    lurdes = _conta(cliente, "lurdes@exemplo.com")
    for n in (1, 2):
        _usar(cliente, lurdes)
        convite = _convidar(cliente)
        _conta(cliente, f"cuidadora{n}@exemplo.com")
        assert cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]}).status_code == 201

    _usar(cliente, lurdes)
    corpo = {"seu_nome": "Lurdes", "nome_da_cuidadora": "Terceira", "itens": ["renda"]}
    assert cliente.post("/cuidado/acessos", json=corpo).status_code == 422


def test_o_painel_mostra_so_o_que_a_titular_escolheu(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, patricia)
    painel = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()

    assert painel["situacao"] == "ativo" and painel["mes"] == "2026-10"
    assert painel["renda_centavos"] == 185_000
    assert painel["gastos_centavos"] == 86_750 and painel["essencial_centavos"] == 73_000
    assert not {"lancamentos", "saldo", "transacoes"} & set(painel)

    _usar(cliente, lurdes)
    cliente.put(f"/cuidado/acessos/{acesso}/itens", json={"itens": ["pix"]})
    _usar(cliente, patricia)
    reduzido = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()
    assert reduzido["itens"] == ["pix"]
    assert reduzido["renda_centavos"] is None and reduzido["gastos_centavos"] is None
    assert reduzido["descontos"] == [] and reduzido["alertas"]


def test_descontos_que_se_repetem_no_beneficio_aparecem_com_o_total(cuidado):
    cliente, _, patricia, acesso = cuidado
    _usar(cliente, patricia)

    descontos = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()["descontos"]

    por_nome = {d["descricao"]: d for d in descontos}
    rmc = por_nome["RESERVA DE MARGEM RMC BANCO AZUL"]
    assert (rmc["valor_centavos"], rmc["meses"], rmc["total_centavos"]) == (9_250, 8, 74_000)
    assert rmc["desde"] == "2026-03-05" and rmc["ate"] == "2026-10-05"
    assert por_nome["CONTRIBUICAO ASSOCIATIVA"]["total_centavos"] == 36_000
    assert descontos[0]["descricao"] == "RESERVA DE MARGEM RMC BANCO AZUL", "o maior total primeiro"
    assert "MERCADO DO BAIRRO" not in por_nome


def test_conta_sem_beneficio_nao_gera_desconto(cliente):
    linhas = [f"2026-{m:02d}-05T09:00:00;CONTRIBUICAO ASSOCIATIVA;-45.00;DEBITO;DIVIDA_JUROS" for m in (8, 9, 10)]
    _conta(cliente, "lurdes@exemplo.com", extrato=_csv([*linhas, "2026-10-02T09:00:00;SALARIO;3000.00;TED;RENDA"]))
    convite = _convidar(cliente)
    _conta(cliente, "patricia@exemplo.com")
    cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]})
    acesso = cliente.get("/cuidado/acessos").json()["recebidos"][0]["id"]

    assert cliente.get(f"/cuidado/acessos/{acesso}/painel").json()["descontos"] == []


def test_alertas_de_pix_so_a_noite_ou_valor_acima_do_que_a_conta_costuma_enviar(cuidado):
    cliente, _, patricia, acesso = cuidado
    _usar(cliente, patricia)

    alertas = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()["alertas"]

    assert [(a["data"], a["hora"], a["valor_centavos"], a["motivos"]) for a in alertas] == [
        ("2026-11-05", "14:00", 80_000, ["valor_alto"]),
        ("2026-11-03", "22:30", 9_000, ["noite"]),
    ]
    assert "RAFAEL" not in str(alertas) and "JOAO" not in str(alertas), "sem o nome"


def test_sem_extrato_o_painel_avisa_e_nao_inventa(cliente):
    _conta(cliente, "lurdes@exemplo.com")
    convite = _convidar(cliente)
    _conta(cliente, "patricia@exemplo.com")
    cliente.post("/cuidado/convites/aceite", json={"codigo": convite["codigo"]})
    acesso = cliente.get("/cuidado/acessos").json()["recebidos"][0]["id"]

    painel = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()

    assert painel["sem_dados"] is True and painel["renda_centavos"] is None and painel["alertas"] == []


@pytest.mark.parametrize("quem", ["titular", "cuidadora"])
def test_quem_retira_o_consentimento_pausa_o_painel(cuidado, quem):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, lurdes if quem == "titular" else patricia)
    _revogar(cliente, "cuidado_delegado")

    _usar(cliente, patricia)
    painel = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()

    assert painel["situacao"] == "pausado"
    assert painel["renda_centavos"] is None and painel["descontos"] == [] and painel["alertas"] == []


def test_sem_ler_o_extrato_da_titular_o_painel_pausa(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, lurdes)
    _revogar(cliente, "diagnostico_financeiro")

    _usar(cliente, patricia)

    assert cliente.get(f"/cuidado/acessos/{acesso}/painel").json()["situacao"] == "pausado"


def test_so_a_cuidadora_do_acesso_abre_o_painel(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    for token in (lurdes, _conta(cliente, "intrusa@exemplo.com")):
        _usar(cliente, token)
        assert cliente.get(f"/cuidado/acessos/{acesso}/painel").status_code == 404


def test_a_titular_ou_a_cuidadora_encerram_e_o_acesso_some_para_as_duas(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, patricia)
    assert cliente.delete(f"/cuidado/acessos/{acesso}").status_code == 204

    assert cliente.get(f"/cuidado/acessos/{acesso}/painel").status_code == 404
    _usar(cliente, lurdes)
    assert cliente.get("/cuidado/acessos").json()["dados"] == []
    assert cliente.delete(f"/cuidado/acessos/{acesso}").status_code == 404

    _usar(cliente, _conta(cliente, "intrusa@exemplo.com"))
    assert cliente.delete(f"/cuidado/acessos/{acesso}").status_code == 404


def test_a_palavra_combinada_guarda_so_a_dica(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, lurdes)

    resposta = cliente.put("/cuidado/palavra", json={"combinada": True, "dica": "o nome do cachorro da vovó"})

    assert resposta.status_code == 200
    assert resposta.json()["dados"][0]["palavra_combinada"] is True
    _usar(cliente, patricia)
    painel = cliente.get(f"/cuidado/acessos/{acesso}/painel").json()
    assert painel["palavra_combinada"] is True and painel["dica"] == "o nome do cachorro da vovó"

    _usar(cliente, lurdes)
    cliente.put("/cuidado/palavra", json={"combinada": False})
    assert cliente.get("/cuidado/acessos").json()["dados"][0]["dica"] is None


@pytest.mark.parametrize("dica", ["a" * 61, "senha: <script>", "linha;;nova"])
def test_a_dica_e_curta_e_sem_simbolos(cuidado, dica):
    cliente, lurdes, *_ = cuidado
    _usar(cliente, lurdes)

    assert cliente.put("/cuidado/palavra", json={"combinada": True, "dica": dica}).status_code == 422


def test_combinar_a_palavra_exige_uma_cuidadora(cliente):
    _conta(cliente, "lurdes@exemplo.com")

    assert cliente.put("/cuidado/palavra", json={"combinada": True, "dica": "x"}).status_code == 404


def test_o_convite_exige_ao_menos_uma_coisa_para_ver(cliente):
    _conta(cliente, "lurdes@exemplo.com")
    corpo = {"seu_nome": "Lurdes", "nome_da_cuidadora": "Patrícia", "itens": []}

    assert cliente.post("/cuidado/acessos", json=corpo).status_code == 422


# --- custos do cuidado -------------------------------------------------------

DO_CUIDADO = ("CUIDADORA MARIA", "FARMACIA POPULAR", "FRALDAS GERIATRICAS")


def _marcar(cliente, descricoes: tuple[str, ...]) -> list[str]:
    ids = [x["id"] for x in cliente.get("/cuidado/lancamentos").json() if x["descricao"] in descricoes]
    for i in ids:
        assert cliente.put(f"/cuidado/lancamentos/{i}", json={"do_cuidado": True}).status_code == 200
    return ids


def test_os_lancamentos_vem_do_mais_novo_ao_mais_antigo_sem_as_entradas(cuidado):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)

    lancamentos = cliente.get("/cuidado/lancamentos").json()

    assert lancamentos and all(x["valor_centavos"] > 0 and x["do_cuidado"] is False for x in lancamentos)
    assert "SALARIO CLINICA" not in {x["descricao"] for x in lancamentos}
    assert [x["data"] for x in lancamentos] == sorted((x["data"] for x in lancamentos), reverse=True)
    assert min(x["data"] for x in lancamentos) >= "2026-08-10"


def test_patricia_marca_e_ve_quanto_custa_por_mes(cuidado):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)

    ids = _marcar(cliente, DO_CUIDADO)
    custos = cliente.get("/cuidado/custos").json()

    assert len(ids) == 9 and len(custos["linhas"]) == 9
    assert [m["total_centavos"] for m in custos["por_mes"]] == [155_000] * 3
    assert custos["total_centavos"] == 465_000 and custos["media_mensal_centavos"] == 155_000
    assert custos["calculo"]["fonte"] == "motor_deterministico"
    assert {x["do_cuidado"] for x in cliente.get("/cuidado/lancamentos").json() if x["id"] in ids} == {True}

    cliente.put(f"/cuidado/lancamentos/{ids[0]}", json={"do_cuidado": False})
    assert len(cliente.get("/cuidado/custos").json()["linhas"]) == 8


def test_nao_da_para_marcar_entrada_nem_lancamento_de_outra_pessoa(cuidado):
    cliente, lurdes, patricia, _ = cuidado
    _usar(cliente, patricia)
    do_mercado = next(x["id"] for x in cliente.get("/cuidado/lancamentos").json())

    _usar(cliente, lurdes)
    assert cliente.put(f"/cuidado/lancamentos/{do_mercado}", json={"do_cuidado": True}).status_code == 404

    _usar(cliente, patricia)
    assert cliente.get("/cuidado/custos").json()["linhas"] == []


def test_o_relatorio_divide_em_partes_iguais_e_o_texto_vai_para_a_familia(cuidado):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)
    _marcar(cliente, DO_CUIDADO)

    relatorio = cliente.post("/cuidado/relatorio", json={"pessoas": 3, "cuidado_de": "Dona Lurdes"}).json()

    assert relatorio["parte_centavos"] == 155_000 and relatorio["cada_outra_repassa_centavos"] == 155_000
    texto = relatorio["texto"]
    assert "Custos do cuidado de Dona Lurdes" in texto and "R$ 4.650,00" in texto
    assert "Dividido em 3 partes iguais: R$ 1.550,00 para cada pessoa." in texto
    assert "CUIDADORA MARIA" in texto and "SALARIO" not in texto


def test_o_relatorio_pede_marcas_e_um_numero_de_pessoas_valido(cuidado):
    cliente, _, patricia, _ = cuidado
    _usar(cliente, patricia)

    assert cliente.post("/cuidado/relatorio", json={"pessoas": 3}).status_code == 422, "nada marcado"
    _marcar(cliente, ("CUIDADORA MARIA",))
    assert cliente.post("/cuidado/relatorio", json={"pessoas": 1}).status_code == 422
    assert cliente.post("/cuidado/relatorio", json={"pessoas": 11}).status_code == 422


def test_custos_exigem_ler_o_extrato(cliente):
    _conta(cliente, "patricia@exemplo.com", finalidades=("cuidado_delegado",))

    assert cliente.get("/cuidado/custos").status_code == 403
    assert cliente.get("/cuidado/lancamentos").status_code == 403


def test_tudo_exige_login(cliente):
    for metodo, caminho in (("get", "/cuidado/acessos"), ("get", "/cuidado/custos"), ("post", "/cuidado/relatorio")):
        assert getattr(cliente, metodo)(caminho).status_code == 401


def test_excluir_os_dados_da_cuidadora_encerra_o_acesso_e_apaga_as_marcas(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, patricia)
    _marcar(cliente, ("CUIDADORA MARIA",))

    assert cliente.delete("/eu/dados").status_code == 204

    _usar(cliente, lurdes)
    assert cliente.get("/cuidado/acessos").json()["dados"] == [], "o acesso some junto com a cuidadora"


def test_excluir_os_dados_da_titular_apaga_o_acesso_dado(cuidado):
    cliente, lurdes, patricia, acesso = cuidado
    _usar(cliente, lurdes)

    assert cliente.delete("/eu/dados").status_code == 204

    _usar(cliente, patricia)
    assert cliente.get("/cuidado/acessos").json()["recebidos"] == []
