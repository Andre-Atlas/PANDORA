"""O que faltava nos casos de Carla a Júlia: encargos, noite, MEI, parcelas, espera de 48 h e furo de caixa."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from pandora_api.dominio.apostas import resumir
from pandora_api.dominio.divida import Divida, Modalidade, OrigemDivida
from pandora_api.dominio.impulso import analisar
from pandora_api.dominio.parcelas import parcelas_do_mes
from pandora_api.dominio.previsao import prever
from pandora_api.dominio.raio_x import montar_raio_x
from pandora_api.dominio.reserva import dias_protegidos
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Parcela,
    Transacao,
)

HOJE = date(2026, 11, 10)


def mov(
    quando: date | datetime,
    valor: int,
    descricao: str,
    categoria: Categoria = Categoria.COMPRAS_IMPULSO,
    essencial: bool = False,
    parcela: Parcela | None = None,
    conta: str = "conta-1",
    forma: FormaPagamento = FormaPagamento.PIX,
) -> Transacao:
    if not isinstance(quando, datetime):
        quando = datetime(quando.year, quando.month, quando.day)
    return Transacao(
        uuid4(), conta, quando.replace(tzinfo=FUSO_DA_PESSOA), valor, forma, descricao, None, categoria,
        OrigemCategoria.MODELO, 0.9, "falso", essencial, parcela,
    )


def test_apostas_por_dia_da_semana_e_depois_da_proibicao(detector_apostas):
    transacoes = [
        mov(datetime(2026, 9, 16, 22), -10_000, "PIX BETANO", Categoria.APOSTAS_BETS),  # quarta, antes
        mov(datetime(2026, 9, 30, 22), -30_000, "PIX BETANO", Categoria.APOSTAS_BETS),  # quarta, depois
        mov(datetime(2026, 10, 2, 22), -10_000, "PIX BETANO", Categoria.APOSTAS_BETS),  # sexta, depois
        mov(datetime(2026, 10, 3, 9), 5_000, "PIX BETANO PREMIO", Categoria.APOSTAS_BETS),
    ]

    r = resumir(transacoes, detector_apostas, date(2026, 9, 1), HOJE)

    assert [(d.dia, d.quantidade, d.valor_centavos, d.percentual) for d in r.dias_da_semana] == [
        (2, 2, 40_000, Decimal("80.0")),
        (4, 1, 10_000, Decimal("20.0")),
    ]
    assert (r.depois_da_proibicao, r.depois_da_proibicao_centavos) == (2, 40_000)


def test_compras_a_noite_somam_por_mes_e_pelo_dia_em_que_a_noite_comecou():
    transacoes = [
        mov(datetime(2026, 9, 3, 22, 30), -20_000, "LOJA VIRTUAL"),  # quinta
        mov(datetime(2026, 10, 2, 0, 20), -10_000, "LOJA VIRTUAL"),  # madrugada de sexta: noite de quinta
        mov(datetime(2026, 10, 9, 23, 0), -6_000, "LANCHE", Categoria.ALIMENTACAO),  # sexta
        mov(datetime(2026, 10, 9, 21, 59), -99_000, "ANTES DA NOITE"),
        mov(datetime(2026, 10, 9, 1, 0), -99_000, "DEPOIS DA NOITE"),
        mov(datetime(2026, 10, 9, 23, 0), -99_000, "MERCADO", Categoria.ALIMENTACAO, essencial=True),
        mov(datetime(2026, 10, 9, 23, 0), -99_000, "PAPELARIA", Categoria.INSUMO_MEI),
        mov(date(2026, 10, 15), -99_000, "SEM HORA"),
    ]

    r = analisar(transacoes, HOJE)

    assert r.noite.meses == ("2026-09", "2026-10")
    assert (r.noite.total_centavos, r.noite.media_mensal_centavos, r.noite.quantidade) == (36_000, 18_000, 3)
    assert [(d.dia, d.valor_centavos) for d in r.noite.dias_da_semana] == [(3, 30_000), (4, 6_000)]
    assert r.noite.sem_horario == 1
    assert (r.semana.desde, r.semana.ate) == (date(2026, 10, 9), date(2026, 10, 15))


def test_semana_compara_com_a_media_das_anteriores():
    transacoes = [mov(date(2026, 10, 1) + timedelta(weeks=n), -(n + 1) * 1_000, "LOJA") for n in range(4)]

    semana = analisar(transacoes, HOJE).semana

    assert semana.total_centavos == 4_000
    assert semana.media_semanal_centavos == 2_500, "só as semanas inteiras de histórico antes da atual"


def test_sem_compra_com_hora_nao_ha_retrato_da_noite():
    r = analisar([mov(date(2026, 10, 5), -1_000, "LOJA")], HOJE)

    assert r.noite is None and r.semana.media_semanal_centavos is None


def test_mei_separado_do_pessoal():
    transacoes = [
        mov(date(2026, 10, 2), 500_000, "RECEBIMENTO PROJETO DESIGN MEI CLIENTE D", Categoria.RENDA),
        mov(date(2026, 10, 3), 20_000, "PIX RECEBIDO CONTATO", Categoria.RENDA),
        mov(date(2026, 10, 20), -7_590, "DAS MEI GUIA MENSAL", Categoria.INSUMO_MEI),
        mov(date(2026, 10, 8), -12_000, "GRAFICA", Categoria.INSUMO_MEI),
        mov(date(2026, 10, 5), -115_000, "ALUGUEL", Categoria.MORADIA, essencial=True),
        mov(date(2026, 10, 6), -50_000, "APLICACAO", Categoria.INVESTIMENTO),
    ]

    negocio = montar_raio_x("2026-10", transacoes).negocio

    assert (negocio.entradas_centavos, negocio.saidas_centavos, negocio.guia_centavos) == (500_000, 19_590, 7_590)
    assert negocio.resultado_centavos == 480_410
    assert (negocio.entradas_pessoais_centavos, negocio.gastos_pessoais_centavos) == (20_000, 115_000)


def test_sem_guia_nem_cliente_nao_ha_quadro_de_mei():
    transacoes = [
        mov(date(2026, 10, 5), 300_000, "SALARIO", Categoria.RENDA),
        mov(date(2026, 10, 8), -12_000, "PAPELARIA", Categoria.INSUMO_MEI),
        mov(date(2026, 10, 9), -5_000, "DAS MERCADO", Categoria.ALIMENTACAO),
    ]

    assert montar_raio_x("2026-10", transacoes).negocio is None


def _divida(credor: str, parcela: int, restantes: int | None = 10) -> Divida:
    agora = datetime(2026, 10, 1, tzinfo=FUSO_DA_PESSOA)
    return Divida(
        uuid4(), uuid4(), credor, Modalidade.CREDITO_PESSOAL, 1_000_000, None, parcela, restantes, None, 0,
        OrigemDivida.MANUAL, agora, agora,
    )


def test_parcelas_que_seguem_no_mes_pedido_sem_contar_a_divida_duas_vezes():
    transacoes = [
        mov(date(2026, 9, 10), -5_000, "LOJA PARC 04/10", parcela=Parcela(4, 10)),
        mov(date(2026, 10, 10), -5_000, "LOJA PARC 05/10", parcela=Parcela(5, 10)),
        mov(date(2026, 10, 12), -3_000, "SAPATO PARC 06/06", parcela=Parcela(6, 6)),  # acaba em outubro
        mov(date(2026, 8, 12), -2_000, "SUMIU PARC 01/12", parcela=Parcela(1, 12)),  # parou de aparecer
        mov(date(2026, 10, 15), -48_000, "PARCELA EMPRESTIMO 07/24", parcela=Parcela(7, 24)),
    ]
    dividas = [_divida("Banco A", 48_000), _divida("Moto", 45_000), _divida("Quitada", 9_000, restantes=0)]

    itens = parcelas_do_mes(transacoes, dividas, "2026-11")

    assert [(i.valor_centavos, i.parcela, i.origem) for i in itens] == [
        (48_000, 8, "extrato"),
        (45_000, None, "divida"),
        (5_000, 6, "extrato"),
    ]


def test_furo_de_caixa_diz_o_dia_o_valor_e_o_que_pesa():
    transacoes = []
    for mes in (7, 8, 9, 10):
        transacoes += [
            mov(date(2026, mes, 3), 200_000, "RECEBIMENTO CLIENTE", Categoria.RENDA),
            mov(date(2026, mes, 5), -115_000, "ALUGUEL", Categoria.MORADIA, essencial=True),
            # duas faturas no mesmo dia, de contas diferentes: um compromisso só, da soma
            mov(date(2026, mes, 10), -80_000, "PAGTO FATURA CARTAO", Categoria.DIVIDA_JUROS, conta="a"),
            mov(date(2026, mes, 10), -50_000, "PAGTO FATURA CARTAO", Categoria.DIVIDA_JUROS, conta="b"),
        ]

    p = prever(transacoes, date(2026, 11, 1), 30, 20_000)

    assert p.furo.data == date(2026, 11, 10) == p.dia_do_furo
    assert p.furo.falta_centavos == 25_000
    assert [(c.descricao, c.valor_centavos) for c in p.furo.causas] == [
        ("PAGTO FATURA CARTAO", 130_000),
        ("ALUGUEL", 115_000),
    ]
    assert "10/11" in p.alerta and "R$ 250,00" in p.alerta and "PAGTO FATURA CARTAO" in p.alerta


def test_dias_protegidos():
    assert dias_protegidos(280_000, 168_000) == 18
    assert dias_protegidos(0, 100) == 0


# --- pela API ----------------------------------------------------------------


CSV = (
    b"posted_at,amount,payment_method,description_masked,mcc,category,account_id\n"
    b"2026-09-05T09:00:00,3000.00,PIX,RECEBIMENTO PROJETO MEI CLIENTE A,0000,RENDA,a\n"
    b"2026-09-20T09:00:00,-75.90,BOLETO,DAS MEI GUIA MENSAL,0000,INSUMO_MEI,a\n"
    b"2026-10-05T09:00:00,2000.00,PIX,RECEBIMENTO PROJETO MEI CLIENTE B,0000,RENDA,a\n"
    b"2026-10-08T23:10:00,-150.00,CREDIT_CARD,LOJA VIRTUAL SUPER PROMO PARC 02/05,5311,COMPRAS_IMPULSO,a\n"
)


def _consentir(cliente):
    cliente.post("/consentimentos", json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
    return cliente


def _entrar_de_novo(cliente):
    conta = {"email": "carla@exemplo.com", "senha": "senha-forte-1"}
    cliente.headers["Authorization"] = f"Bearer {cliente.post('/auth/sessoes', json=conta).json()['token']}"


def test_noite_e_parcelas_pela_api(autenticado):
    cliente = _consentir(autenticado)
    cliente.post("/extratos", files={"arquivo": ("e.csv", CSV, "text/csv")})

    parcelas = cliente.get("/orcamento/parcelas?mes=2026-11").json()
    assert (parcelas["total_centavos"], parcelas["piso_centavos"]) == (15_000, 200_000)
    assert parcelas["percentual_do_piso"] == "7.5"
    assert cliente.get("/orcamento/parcelas").json()["mes"] == "2026-12", "padrão: o mês que vem"
    assert cliente.get("/orcamento/parcelas?mes=2026-13").status_code == 422

    impulso = cliente.get("/impulso").json()
    assert impulso["noite"]["total_centavos"] == 15_000
    assert cliente.get("/raio-x?mes=2026-10").json()["negocio"] is not None


def test_regra_das_48_horas(autenticado, relogio):
    cliente = _consentir(autenticado)
    cliente.post("/extratos", files={"arquivo": ("e.csv", CSV, "text/csv")})

    nova = cliente.post("/compras-em-espera", json={"descricao": "Fone 123.456.789-09", "valor_centavos": 30_000})
    assert nova.status_code == 201
    compra = nova.json()
    assert compra["situacao"] == "esperando" and "123.456" not in compra["descricao"]
    assert compra["cabe_no_mes"] is True
    cedo = cliente.patch(f"/compras-em-espera/{compra['id']}", json={"decisao": "comprou"})
    assert cedo.status_code == 409

    relogio.avancar(hours=48)
    _entrar_de_novo(cliente)  # a sessão dura 24 h
    lista = cliente.get("/compras-em-espera").json()
    assert lista["itens"][0]["situacao"] == "liberada"
    assert lista["sobra"]["livre_centavos"] == lista["sobra"]["folga_centavos"]
    feita = cliente.patch(f"/compras-em-espera/{compra['id']}", json={"decisao": "desistiu"})
    assert feita.json()["situacao"] == "desistida"
    assert cliente.patch(f"/compras-em-espera/{compra['id']}", json={"decisao": "comprou"}).status_code == 409
    assert cliente.delete(f"/compras-em-espera/{compra['id']}").status_code == 204
    assert cliente.delete(f"/compras-em-espera/{compra['id']}").status_code == 404


OFERTA = {"descricao": "Empréstimo no app", "valor_centavos": 300_000, "tipo": "credito"}


def test_credito_novo_espera_24_horas_e_mostra_a_divida(autenticado, relogio):
    cliente = _consentir(autenticado)
    cliente.post("/extratos", files={"arquivo": ("e.csv", CSV, "text/csv")})
    divida = {"credor": "Banco", "modalidade": "rotativo_cartao", "saldo_centavos": 400_000}
    assert cliente.post("/dividas", json={**divida, "parcela_mensal_centavos": 25_000}).status_code == 201

    nova = cliente.post("/compras-em-espera", json={**OFERTA, "parcela_centavos": 38_000, "meses": 12})
    assert nova.status_code == 201
    oferta = nova.json()
    assert (oferta["tipo"], oferta["situacao"], oferta["parcela_centavos"], oferta["meses"]) == (
        "credito",
        "esperando",
        38_000,
        12,
    )
    assert oferta["libera_em"] > oferta["criada_em"]
    impacto = oferta["impacto"]
    assert (impacto["divida_hoje_centavos"], impacto["divida_depois_centavos"]) == (400_000, 700_000)
    assert (impacto["parcelas_hoje_centavos"], impacto["parcelas_depois_centavos"]) == (25_000, 63_000)
    assert (impacto["total_a_pagar_centavos"], impacto["custo_centavos"]) == (456_000, 156_000)
    assert Decimal("6.9") < Decimal(impacto["juros_mensal_percentual"]) < Decimal("7.4")
    sobra = cliente.get("/compras-em-espera").json()["sobra"]
    assert impacto["livre_no_mes_centavos"] == sobra["livre_centavos"] - 38_000
    assert oferta["cabe_no_mes"] is (sobra["livre_centavos"] >= 38_000)

    cedo = cliente.patch(f"/compras-em-espera/{oferta['id']}", json={"decisao": "comprou"})
    assert cedo.status_code == 409 and cedo.json()["title"] == "O tempo de espera ainda não passou."
    relogio.avancar(hours=24)
    _entrar_de_novo(cliente)
    (lida,) = cliente.get("/compras-em-espera").json()["itens"]
    assert lida["situacao"] == "liberada" and lida["impacto"] == impacto
    feita = cliente.patch(f"/compras-em-espera/{oferta['id']}", json={"decisao": "comprou"}).json()
    assert feita["situacao"] == "comprada" and feita["impacto"] is None


def test_credito_para_quitar_dividas_nao_soma_a_divida_duas_vezes(autenticado):
    cliente = _consentir(autenticado)
    base = {"credor": "Banco", "modalidade": "credito_pessoal"}
    cara = cliente.post("/dividas", json={**base, "saldo_centavos": 200_000, "parcela_mensal_centavos": 40_000})
    fica = cliente.post("/dividas", json={**base, "saldo_centavos": 500_000, "parcela_mensal_centavos": 20_000})
    ids = [cara.json()["id"]]
    corpo = {**OFERTA, "parcela_centavos": 25_000, "meses": 18, "quita": ids}

    oferta = cliente.post("/compras-em-espera", json=corpo).json()

    impacto = oferta["impacto"]
    assert (impacto["divida_hoje_centavos"], impacto["quitado_centavos"]) == (700_000, 200_000)
    assert impacto["divida_depois_centavos"] == 800_000, "sai a quitada, entra o crédito novo"
    assert (impacto["parcelas_hoje_centavos"], impacto["parcelas_depois_centavos"]) == (60_000, 45_000)
    assert oferta["quita"] == ids

    pouco = {**corpo, "quita": [fica.json()["id"]]}
    assert cliente.post("/compras-em-espera", json=pouco).status_code == 422, "não cobre a dívida"
    sumida = {**corpo, "quita": ["00000000-0000-0000-0000-000000000000"]}
    assert cliente.post("/compras-em-espera", json=sumida).status_code == 422
    compra = {"descricao": "Fone", "valor_centavos": 30_000, "quita": ids}
    assert cliente.post("/compras-em-espera", json=compra).status_code == 422


def test_oferta_sem_custo_nao_inventa_juros(autenticado):
    cliente = _consentir(autenticado)
    oferta = cliente.post(
        "/compras-em-espera", json={**OFERTA, "parcela_centavos": 100_000, "meses": 3}
    ).json()
    assert Decimal(oferta["impacto"]["juros_mensal_percentual"]) == 0
    assert oferta["impacto"]["custo_centavos"] == 0
    assert oferta["impacto"]["livre_no_mes_centavos"] is None and oferta["cabe_no_mes"] is None, "sem extrato"


@pytest.mark.parametrize(
    "corpo",
    [
        OFERTA,
        {**OFERTA, "parcela_centavos": 38_000},
        {**OFERTA, "parcela_centavos": 10_000, "meses": 12},
        {"descricao": "Fone", "valor_centavos": 30_000, "parcela_centavos": 10_000},
    ],
)
def test_oferta_de_credito_incompleta_e_recusada(autenticado, corpo):
    cliente = _consentir(autenticado)
    assert cliente.post("/compras-em-espera", json=corpo).status_code == 422
    assert cliente.get("/compras-em-espera").json()["itens"] == []


def test_compra_de_outra_pessoa_nao_aparece(autenticado, cliente):
    _consentir(autenticado)
    compra = autenticado.post("/compras-em-espera", json={"descricao": "Tênis", "valor_centavos": 20_000}).json()
    autenticado.headers.pop("Authorization")
    dados = {"email": "outra@exemplo.com", "senha": "senha-forte-2"}
    cliente.post("/auth/cadastro", json=dados)
    token = cliente.post("/auth/sessoes", json=dados).json()["token"]
    cliente.headers["Authorization"] = f"Bearer {token}"
    _consentir(cliente)

    assert cliente.get("/compras-em-espera").json()["itens"] == []
    assert cliente.delete(f"/compras-em-espera/{compra['id']}").status_code == 404


def test_correcao_vale_para_os_proximos_lancamentos_iguais(autenticado):
    cliente = _consentir(autenticado)
    primeiro = b"data;descricao;valor;forma_pagamento\n2026-09-08T10:00:00;GRAFICA DO BAIRRO;-90.00;PIX\n"
    segundo = (
        b"data;descricao;valor;forma_pagamento\n"
        b"2026-10-08T10:00:00;GRAFICA DO BAIRRO;-95.00;PIX\n"
        b"2026-10-09T10:00:00;GRAFICA DA ESQUINA;-95.00;PIX\n"
    )
    cliente.post("/extratos", files={"arquivo": ("1.csv", primeiro, "text/csv")})
    antiga = cliente.get("/transacoes").json()["itens"][0]
    cliente.patch(f"/transacoes/{antiga['id']}/categoria", json={"categoria": "INSUMO_MEI"})

    cliente.post("/extratos", files={"arquivo": ("2.csv", segundo, "text/csv")})

    novas = {t["descricao_mascarada"]: t for t in cliente.get("/transacoes?mes=2026-10").json()["itens"]}
    assert (novas["GRAFICA DO BAIRRO"]["categoria"], novas["GRAFICA DO BAIRRO"]["origem_categoria"]) == (
        "INSUMO_MEI",
        "pessoa",
    )
    assert novas["GRAFICA DA ESQUINA"]["origem_categoria"] == "modelo"
