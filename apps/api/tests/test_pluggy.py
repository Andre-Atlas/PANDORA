"""Adaptador da Pluggy contra respostas no formato da documentação (sem rede)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import httpx
import pytest

from pandora_api.adaptadores.open_finance.pluggy import VALIDADE_DA_CHAVE_S, PluggyHttp
from pandora_api.dominio.divida import Modalidade
from pandora_api.dominio.erros import OpenFinanceIndisponivel
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Parcela
from pandora_api.portas.open_finance import SituacaoNoBanco

ITEM = UUID("6f1c2d3e-0000-4000-8000-000000000001")
CORRENTE = "11111111-1111-4111-8111-111111111111"
CARTAO = "22222222-2222-4222-8222-222222222222"
SEGREDO = "segredo-de-teste-que-nao-pode-aparecer"


class Pluggy:
    """Servidor de mentira: responde pelo caminho e guarda o que recebeu."""

    def __init__(self) -> None:
        self.pedidos: list[httpx.Request] = []
        self.chaves_emitidas = 0
        self.chave_valida: str | None = None
        self.rotas: dict[tuple[str, str], object] = {}

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        if pedido.url.path == "/auth":
            if json.loads(pedido.content) != {"clientId": "cliente", "clientSecret": SEGREDO}:
                return httpx.Response(401, json={"codeDescription": "CLIENT_KEYS_UNAUTHORIZED"})
            self.chaves_emitidas += 1
            self.chave_valida = f"chave-{self.chaves_emitidas}"
            return httpx.Response(200, json={"apiKey": self.chave_valida})
        if pedido.headers.get("X-API-KEY") != self.chave_valida:
            return httpx.Response(401, json={})
        alvo = pedido.url.raw_path.decode()
        for (metodo, caminho), resposta in self.rotas.items():
            if metodo == pedido.method and caminho == alvo:
                if isinstance(resposta, httpx.Response):
                    return resposta
                return httpx.Response(200, content=json.dumps(resposta))
        return httpx.Response(404, json={"message": "não achado"})


class Tempo:
    def __init__(self) -> None:
        self.segundos = 1000.0

    def __call__(self) -> float:
        return self.segundos


@pytest.fixture
def servidor() -> Pluggy:
    return Pluggy()


@pytest.fixture
def tempo() -> Tempo:
    return Tempo()


def _cliente(servidor, tempo=None, segredo=SEGREDO, webhook=None) -> PluggyHttp:
    http = httpx.Client(base_url="https://api.pluggy.ai", transport=httpx.MockTransport(servidor))
    return PluggyHttp(
        "cliente",
        segredo,
        webhook,
        cliente=http,
        segundos=tempo or Tempo(),
        agora=lambda: datetime(2026, 11, 30, 15, 0, tzinfo=UTC),
    )


def _item(**extra) -> dict:
    return {
        "id": str(ITEM),
        "status": "UPDATED",
        "executionStatus": "SUCCESS",
        "clientUserId": "dono",
        "connector": {"id": 2, "name": "Pluggy Bank", "isSandbox": True},
        **extra,
    }


# --- autenticação --------------------------------------------------------------


def test_a_chave_de_api_e_reaproveitada_ate_perto_de_vencer(servidor, tempo):
    servidor.rotas[("GET", f"/items/{ITEM}")] = _item()
    pluggy = _cliente(servidor, tempo)
    pluggy.item(ITEM)
    pluggy.item(ITEM)
    assert servidor.chaves_emitidas == 1
    tempo.segundos += VALIDADE_DA_CHAVE_S
    pluggy.item(ITEM)
    assert servidor.chaves_emitidas == 2


def test_chave_recusada_antes_da_hora_e_renovada_uma_vez(servidor):
    servidor.rotas[("GET", f"/items/{ITEM}")] = _item()
    pluggy = _cliente(servidor)
    pluggy.item(ITEM)
    servidor.chave_valida = "revogada"
    assert pluggy.item(ITEM) is not None
    assert servidor.chaves_emitidas == 2


def test_chaves_erradas_viram_erro_sem_mostrar_o_segredo(servidor):
    pluggy = _cliente(servidor, segredo="outro-segredo")
    with pytest.raises(OpenFinanceIndisponivel) as erro:
        pluggy.item(ITEM)
    assert "outro-segredo" not in str(erro.value) and "401" in str(erro.value)
    assert "outro-segredo" not in repr(pluggy) and "cliente" not in repr(pluggy)


@pytest.mark.parametrize(
    "resposta",
    [httpx.Response(500), httpx.Response(200, content=b"<html>"), httpx.Response(200, json=[])],
    ids=["erro 500", "não é JSON", "JSON de outro formato"],
)
def test_respostas_ruins_viram_indisponivel(servidor, resposta):
    servidor.rotas[("GET", f"/items/{ITEM}")] = resposta
    with pytest.raises(OpenFinanceIndisponivel):
        _cliente(servidor).item(ITEM)


def test_sem_rede_vira_indisponivel():
    def cair(_):
        raise httpx.ConnectError("sem rede")

    with pytest.raises(OpenFinanceIndisponivel, match="ConnectError"):
        _cliente(cair).item(ITEM)


# --- chave de conexão e item ----------------------------------------------------


def test_chave_de_conexao_vai_com_o_dono_dentro_de_options(servidor):
    servidor.rotas[("POST", "/connect_token")] = {"accessToken": "chave-de-conexao"}
    assert _cliente(servidor).token_de_conexao("dono") == "chave-de-conexao"
    corpo = json.loads(servidor.pedidos[-1].content)
    assert corpo == {"options": {"clientUserId": "dono", "avoidDuplicates": True}}


def test_chave_para_atualizar_um_item_com_webhook(servidor):
    servidor.rotas[("POST", "/connect_token")] = {"accessToken": "t"}
    _cliente(servidor, webhook="https://exemplo.com/webhooks/pluggy").token_de_conexao("dono", ITEM)
    corpo = json.loads(servidor.pedidos[-1].content)
    assert corpo["itemId"] == str(ITEM)
    assert corpo["options"]["webhookUrl"] == "https://exemplo.com/webhooks/pluggy"


@pytest.mark.parametrize(
    ("status", "situacao"),
    [
        ("UPDATING", SituacaoNoBanco.ATUALIZANDO),
        ("UPDATED", SituacaoNoBanco.PRONTA),
        ("OUTDATED", SituacaoNoBanco.DESATUALIZADA),
        ("WAITING_USER_INPUT", SituacaoNoBanco.AGUARDANDO_PESSOA),
        ("LOGIN_ERROR", SituacaoNoBanco.RECUSADA),
        ("NOVIDADE", SituacaoNoBanco.ATUALIZANDO),
    ],
)
def test_situacoes_do_item(servidor, status, situacao):
    servidor.rotas[("GET", f"/items/{ITEM}")] = _item(status=status)
    item = _cliente(servidor).item(ITEM)
    assert item.situacao == situacao
    assert (item.dono, item.instituicao, item.ambiente_de_testes, item.incompleto) == (
        "dono",
        "Pluggy Bank",
        True,
        False,
    )


def test_item_com_dados_parciais_e_item_inexistente(servidor):
    servidor.rotas[("GET", f"/items/{ITEM}")] = _item(executionStatus="PARTIAL_SUCCESS")
    assert _cliente(servidor).item(ITEM).incompleto
    servidor.rotas.clear()
    assert _cliente(servidor).item(ITEM) is None


def test_apagar_item_que_ja_nao_existe_nao_falha(servidor):
    _cliente(servidor).apagar_item(ITEM)
    assert (servidor.pedidos[-1].method, servidor.pedidos[-1].url.path) == ("DELETE", f"/items/{ITEM}")
    servidor.rotas[("DELETE", f"/items/{ITEM}")] = httpx.Response(500)
    with pytest.raises(OpenFinanceIndisponivel):
        _cliente(servidor).apagar_item(ITEM)


def test_atualizar_item_pede_a_busca_nova_com_a_autorizacao_que_ja_existe(servidor):
    servidor.rotas[("PATCH", f"/items/{ITEM}")] = _item(status="UPDATING")
    assert _cliente(servidor).atualizar_item(ITEM) is True
    pedido = servidor.pedidos[-1]
    assert (pedido.method, pedido.url.path) == ("PATCH", f"/items/{ITEM}")
    assert json.loads(pedido.content) == {}, "sem credenciais: a senha nunca passa pelo PANDORA"


@pytest.mark.parametrize("status", [400, 403, 422])
def test_atualizar_item_que_pede_a_pessoa_devolve_falso(servidor, status):
    servidor.rotas[("PATCH", f"/items/{ITEM}")] = httpx.Response(status, json={"message": "credenciais"})
    assert _cliente(servidor).atualizar_item(ITEM) is False


def test_atualizar_item_que_ja_esta_atualizando_conta_como_pedido(servidor):
    servidor.rotas[("PATCH", f"/items/{ITEM}")] = httpx.Response(409, json={"message": "já atualizando"})
    assert _cliente(servidor).atualizar_item(ITEM) is True


def test_meu_pluggy_nao_pede_busca_nova_e_so_rele_os_dados(servidor):
    """O MeuPluggy só atualiza pelo app dele, uma vez por dia; o PATCH e a tela da Pluggy são recusados."""
    servidor.rotas[("GET", f"/items/{ITEM}")] = _item(connector={"id": 200, "name": "MeuPluggy", "isSandbox": False})
    servidor.rotas[("PATCH", f"/items/{ITEM}")] = httpx.Response(400, json={"message": "atualize pelo aplicativo"})
    assert _cliente(servidor).atualizar_item(ITEM) is True
    assert all(p.method != "PATCH" for p in servidor.pedidos)


def test_atualizar_item_com_erro_do_agregador_vira_indisponivel(servidor):
    servidor.rotas[("PATCH", f"/items/{ITEM}")] = httpx.Response(500)
    with pytest.raises(OpenFinanceIndisponivel):
        _cliente(servidor).atualizar_item(ITEM)


# --- lançamentos ------------------------------------------------------------------


def _lancamento(identificador: str, valor, tipo: str = "DEBIT", quando: str = "2026-11-05T15:00:00.000Z", **extra):
    return {
        "id": identificador,
        "amount": valor,
        "type": tipo,
        "date": quando,
        "description": identificador,
        "currencyCode": "BRL",
        **extra,
    }


def _com_contas(servidor, corrente: list[dict], cartao: list[dict] | None = None) -> None:
    contas = [{"id": CORRENTE, "type": "BANK", "owner": "Maria Souza Lima"}]
    if cartao is not None:
        contas.append({"id": CARTAO, "type": "CREDIT"})
    servidor.rotas[("GET", f"/accounts?itemId={ITEM}")] = {"results": contas}
    for conta, itens in ((CORRENTE, corrente), (CARTAO, cartao)):
        if itens is not None:
            caminho = f"/v2/transactions?accountId={conta}&dateFrom=2025-11-30"
            servidor.rotas[("GET", caminho)] = {"results": itens, "next": None}


def _ler(servidor):
    return _cliente(servidor).transacoes(ITEM, date(2025, 11, 30))


def test_sinais_na_conta_e_no_cartao(servidor):
    _com_contas(
        servidor,
        [_lancamento("saida", -50.10), _lancamento("entrada", 100, "CREDIT"), _lancamento("sem-sinal", 7, "DEBIT")],
        [_lancamento("compra", 159.2, "CREDIT"), _lancamento("pagamento-fatura", -300, "CREDIT")],
    )
    valores = {t.id_externo: (t.valor_centavos, t.forma_pagamento) for t in _ler(servidor).transacoes}
    assert valores["pluggy:saida"] == (-5010, FormaPagamento.OUTRA)
    assert valores["pluggy:entrada"][0] == 10000
    assert valores["pluggy:sem-sinal"][0] == -700
    assert valores["pluggy:compra"] == (-15920, FormaPagamento.CARTAO_CREDITO)
    assert valores["pluggy:pagamento-fatura"][0] == 30000


def test_centavos_sem_erro_de_ponto_flutuante(servidor):
    _com_contas(servidor, [_lancamento("a", -0.29), _lancamento("b", -1.005), _lancamento("c", -4570.35)])
    assert [t.valor_centavos for t in _ler(servidor).transacoes] == [-29, -101, -457035]


def test_datas_no_horario_de_brasilia(servidor):
    _com_contas(
        servidor,
        [
            _lancamento("so-data", -1, quando="2026-11-01T00:00:00.000Z"),
            _lancamento("meia-noite-brasilia", -1, quando="2026-11-01T03:00:00.000Z"),
            _lancamento("noite", -1, quando="2026-11-01T01:30:00.000Z"),
        ],
    )
    datas = {t.id_externo: t.data_hora for t in _ler(servidor).transacoes}
    assert datas["pluggy:so-data"] == datetime(2026, 11, 1, tzinfo=FUSO_DA_PESSOA)
    assert datas["pluggy:meia-noite-brasilia"] == datetime(2026, 11, 1, tzinfo=FUSO_DA_PESSOA)
    assert datas["pluggy:noite"] == datetime(2026, 10, 31, 22, 30, tzinfo=FUSO_DA_PESSOA)


def test_o_que_nao_aconteceu_ou_nao_da_para_ler_vira_aviso(servidor):
    _com_contas(
        servidor,
        [
            _lancamento("futura", -1, quando="2026-12-15T12:00:00.000Z"),
            _lancamento("hoje", -2, quando="2026-11-30T23:00:00.000Z"),
            _lancamento("sem-data", -1, quando="ontem"),
            _lancamento("sem-valor", None),
            _lancamento("dolar", -10, currencyCode="USD"),
            _lancamento("dolar-convertido", -10, currencyCode="USD", amountInAccountCurrency=-55.5),
        ],
    )
    leitura = _ler(servidor)
    assert [t.valor_centavos for t in leitura.transacoes] == [-200, -5550]
    assert leitura.avisos == (
        "1 lançamento(s) com data futura (parcelas ou agendamentos) ficaram de fora.",
        "2 lançamento(s) vieram sem data ou valor legível e ficaram de fora.",
        "1 lançamento(s) em outra moeda, sem conversão do banco, ficaram de fora.",
    )


def test_mascara_nomes_e_documentos_e_guarda_o_original_so_para_classificar(servidor):
    pix = _lancamento(
        "pix",
        -30,
        description="Transferencia",
        descriptionRaw="PIX ENVIADO Joao Pereira 123.456.789-09 REF Maria Souza Lima",
        paymentData={
            "paymentMethod": "PIX",
            "payer": {"name": "Maria Souza Lima", "documentNumber": {"type": "CPF", "value": "00000000000"}},
            "receiver": {"name": "Joao Pereira", "documentNumber": {"type": "CPF", "value": "12345678909"}},
        },
    )
    loja = _lancamento(
        "loja",
        -40,
        description="PIX PADARIA PAO QUENTE",
        paymentData={
            "paymentMethod": "PIX",
            "receiver": {"name": "PADARIA PAO QUENTE", "documentNumber": {"type": "CNPJ", "value": "1"}},
        },
    )
    _com_contas(servidor, [pix, loja])
    primeira, segunda = _ler(servidor).transacoes
    for trecho in ("Joao", "Pereira", "Maria", "123.456"):
        assert trecho not in primeira.descricao_mascarada
        assert trecho not in repr(primeira)
    assert "Joao Pereira" in primeira.descricao_original
    assert primeira.forma_pagamento == FormaPagamento.PIX
    assert segunda.descricao_mascarada == "PIX PADARIA PAO QUENTE", "nome de empresa fica"
    assert primeira.conta_id == f"openfinance:{ITEM}:{CORRENTE}"


def test_mcc_e_parcela_do_cartao(servidor):
    compra = _lancamento(
        "compra",
        99.9,
        creditCardMetadata={"payeeMCC": 742, "installmentNumber": 2, "totalInstallments": 6},
    )
    sem = _lancamento("sem", 10, creditCardMetadata={"payeeMCC": None, "installmentNumber": 1, "totalInstallments": 1})
    _com_contas(servidor, [], [compra, sem])
    primeira, segunda = _ler(servidor).transacoes
    assert (primeira.mcc, primeira.parcela) == ("0742", Parcela(2, 6))
    assert (segunda.mcc, segunda.parcela) == (None, None)


def test_segue_as_paginas(servidor):
    _com_contas(servidor, [])
    base = f"/v2/transactions?accountId={CORRENTE}&dateFrom=2025-11-30"
    continuacao = f"?accountId={CORRENTE}&after=abc"
    servidor.rotas[("GET", base)] = {"results": [_lancamento("p1", -1)], "next": continuacao}
    servidor.rotas[("GET", f"/v2/transactions{continuacao}")] = {"results": [_lancamento("p2", -2)], "next": None}
    assert [t.id_externo for t in _ler(servidor).transacoes] == ["pluggy:p1", "pluggy:p2"]


@pytest.mark.parametrize("proxima", ["https://outro-lugar.exemplo/v2", "/items", 5])
def test_nao_segue_continuacao_estranha(servidor, proxima):
    _com_contas(servidor, [])
    base = f"/v2/transactions?accountId={CORRENTE}&dateFrom=2025-11-30"
    servidor.rotas[("GET", base)] = {"results": [], "next": proxima}
    with pytest.raises(OpenFinanceIndisponivel, match="paginação"):
        _ler(servidor)
    assert {p.url.host for p in servidor.pedidos} == {"api.pluggy.ai"}


def test_pagina_que_se_repete_para(servidor):
    _com_contas(servidor, [])
    base = f"/v2/transactions?accountId={CORRENTE}&dateFrom=2025-11-30"
    mesma = f"?accountId={CORRENTE}&dateFrom=2025-11-30"
    servidor.rotas[("GET", base)] = {"results": [], "next": mesma}
    with pytest.raises(OpenFinanceIndisponivel, match="demais"):
        _ler(servidor)


def test_lista_de_contas_fora_do_formato(servidor):
    servidor.rotas[("GET", f"/accounts?itemId={ITEM}")] = {"itens": []}
    with pytest.raises(OpenFinanceIndisponivel):
        _ler(servidor)


# --- dívidas --------------------------------------------------------------------

EMPRESTIMO = "33333333-3333-4333-8333-333333333333"


def _contrato(**extra) -> dict:
    return {
        "id": EMPRESTIMO,
        "productName": "Crédito Pessoal",
        "type": "CREDITO_PESSOAL_SEM_CONSIGNACAO",
        "currencyCode": "BRL",
        "contractAmount": 8000,
        "CET": 0.9012,
        "installments": {"dueInstallments": 18, "pastDueInstallments": 0},
        "payments": {"contractOutstandingBalance": 5800.55},
        **extra,
    }


def _com_dividas(servidor, emprestimos: list[dict], contas: list[dict] | None = None, total_paginas: int = 1) -> None:
    servidor.rotas[("GET", f"/items/{ITEM}")] = _item()
    servidor.rotas[("GET", f"/accounts?itemId={ITEM}")] = {"results": contas or []}
    servidor.rotas[("GET", f"/loans?itemId={ITEM}")] = {"results": emprestimos, "totalPages": total_paginas}


def test_emprestimo_com_saldo_taxa_e_parcelas(servidor):
    _com_dividas(servidor, [_contrato()])

    (d,) = _cliente(servidor).dividas(ITEM).dividas

    assert d.id_externo == f"openfinance:{ITEM}:emprestimo:{EMPRESTIMO}"
    assert d.credor == "Pluggy Bank · Crédito Pessoal"
    assert d.modalidade == Modalidade.CREDITO_PESSOAL
    assert (d.saldo_centavos, d.saldo_original_centavos) == (580_055, 800_000)
    assert (d.cet_anual, d.parcelas_restantes, d.dias_atraso, d.nota) == (Decimal("90.12"), 18, 0, None)


@pytest.mark.parametrize(
    ("campos", "modalidade"),
    [
        ({"kind": "UNARRANGED_ACCOUNT_OVERDRAFT"}, Modalidade.CHEQUE_ESPECIAL),
        (
            {"type": "CREDITO_PESSOAL_COM_CONSIGNACAO", "cnpjConsignee": "29.979.036/0001-40"},
            Modalidade.CONSIGNADO_INSS,
        ),
        ({"type": "CREDITO_PESSOAL_COM_CONSIGNACAO", "cnpjConsignee": "00000000000191"}, Modalidade.CONSIGNADO),
        ({"type": "FINANCIAMENTO_HABITACIONAL_SFH"}, Modalidade.FINANCIAMENTO_IMOVEL),
        ({"type": "AQUISICAO_VEICULOS", "kind": "FINANCING"}, Modalidade.FINANCIAMENTO),
        ({"type": "NOVIDADE"}, Modalidade.OUTRA),
    ],
)
def test_modalidade_do_contrato(servidor, campos, modalidade):
    _com_dividas(servidor, [_contrato(**campos)])

    assert _cliente(servidor).dividas(ITEM).dividas[0].modalidade == modalidade


def test_sem_cet_vale_a_taxa_de_juros_com_aviso(servidor):
    juros = [{"preFixedRate": 0.02, "taxPeriodicity": "MONTHLY"}]
    _com_dividas(
        servidor,
        [_contrato(CET=None, interestRates=juros, installments={"dueInstallments": 3, "pastDueInstallments": 2})],
    )

    (d,) = _cliente(servidor).dividas(ITEM).dividas

    assert d.cet_anual == Decimal("26.82")
    assert d.dias_atraso == 60
    assert "tende a ser maior" in d.nota and "2 parcela(s) em atraso" in d.nota


def test_contrato_sem_saldo_vira_aviso_e_quitado_fica_de_fora(servidor):
    quitado = _contrato(payments={"contractOutstandingBalance": 0})
    _com_dividas(servidor, [_contrato(payments=None), quitado])

    leitura = _cliente(servidor).dividas(ITEM)

    assert leitura.dividas == ()
    assert "1 contrato(s)" in leitura.avisos[0]


def test_so_a_fatura_vencida_vira_divida(servidor):
    def cartao(identificador: str, vencimento: str, saldo) -> dict:
        return {
            "id": identificador,
            "type": "CREDIT",
            "currencyCode": "BRL",
            "balance": saldo,
            "creditData": {"balanceDueDate": vencimento},
        }

    vencida = "44444444-4444-4444-8444-444444444444"
    _com_dividas(
        servidor,
        [],
        [
            cartao(vencida, "2026-11-20T00:00:00.000Z", 1234.56),
            cartao(CARTAO, "2026-12-05T00:00:00.000Z", 900),
            cartao(CORRENTE, "2026-11-20T00:00:00.000Z", 0),
        ],
    )

    servidor.rotas[("GET", f"/v2/transactions?accountId={vencida}&dateFrom=2026-10-26")] = {"results": []}

    (d,) = _cliente(servidor).dividas(ITEM).dividas

    assert d.id_externo == f"openfinance:{ITEM}:cartao:{vencida}"
    assert (d.modalidade, d.saldo_centavos, d.dias_atraso) == (Modalidade.ROTATIVO_CARTAO, 123_456, 10)
    assert "ignorar" in d.nota


def _cartao_vencido(identificador: str = CARTAO) -> dict:
    return {
        "id": identificador,
        "type": "CREDIT",
        "currencyCode": "BRL",
        "balance": 971.44,
        "creditData": {"balanceDueDate": "2026-11-20T00:00:00.000Z"},
    }


def _lancamentos_do_cartao(servidor, lancamentos: list[dict]) -> None:
    servidor.rotas[("GET", f"/v2/transactions?accountId={CARTAO}&dateFrom=2026-10-26")] = {"results": lancamentos}


def test_fatura_paga_antes_do_vencimento_nao_vira_divida(servidor):
    """Caso real: fatura paga 6 dias antes do vencimento; o saldo de R$ 971,44 já era a fatura seguinte."""
    _com_dividas(servidor, [], [_cartao_vencido()])
    _lancamentos_do_cartao(
        servidor,
        [
            {"id": "c1", "date": "2026-11-14T12:00:00.000Z", "amount": -1406.20, "description": "Pagamento recebido"},
            {"id": "c2", "date": "2026-11-25T12:00:00.000Z", "amount": 324.89, "description": "Cobasi"},
        ],
    )

    assert _cliente(servidor).dividas(ITEM).dividas == ()


def test_sem_pagamento_desde_antes_do_vencimento_a_fatura_vira_divida(servidor):
    _com_dividas(servidor, [], [_cartao_vencido()])
    _lancamentos_do_cartao(
        servidor,
        [
            # Pagamento da fatura anterior, 30 dias antes, e um estorno não contam.
            {"id": "c0", "date": "2026-10-21T12:00:00.000Z", "amount": -1481.02, "description": "Pagamento recebido"},
            {"id": "c1", "date": "2026-11-19T12:00:00.000Z", "amount": -8.51, "description": "Crédito de Google One"},
        ],
    )

    (d,) = _cliente(servidor).dividas(ITEM).dividas
    assert (d.saldo_centavos, d.dias_atraso) == (97_144, 10)


def test_segue_as_paginas_de_emprestimos(servidor):
    outro = "55555555-5555-4555-8555-555555555555"
    _com_dividas(servidor, [_contrato()], total_paginas=2)
    servidor.rotas[("GET", f"/loans?itemId={ITEM}&page=2")] = {"results": [_contrato(id=outro)], "totalPages": 2}

    assert len(_cliente(servidor).dividas(ITEM).dividas) == 2


@pytest.mark.parametrize("contrato", [_contrato(id="nao-e-uuid"), _contrato(CET="muito")])
def test_contrato_fora_do_formato_vira_indisponivel(servidor, contrato):
    _com_dividas(servidor, [contrato])

    with pytest.raises(OpenFinanceIndisponivel):
        _cliente(servidor).dividas(ITEM)


def test_ramo_do_comerciante_e_documento_de_quem_recebeu(servidor):
    pagamento = {
        "paymentMethod": "PIX",
        "payer": {"documentNumber": {"type": "CPF", "value": "11111111111"}},
        "receiver": {"documentNumber": {"type": "CNPJ", "value": "22222222000122"}},
    }
    _com_contas(servidor, [_lancamento("1", -30, merchant={"cnae": "4771701"}, paymentData=pagamento)])

    [lida] = _ler(servidor).transacoes

    assert lida.mcc == "5912"
    assert lida.documento_da_contraparte == "22222222000122"
    assert "22222222000122" not in repr(lida)
