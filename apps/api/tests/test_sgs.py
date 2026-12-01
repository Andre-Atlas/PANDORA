"""Cliente do SGS do Banco Central contra respostas no formato da API (sem rede)."""

from datetime import date
from decimal import Decimal

import httpx
import pytest

from pandora_api.adaptadores.bcb.sgs import ESPERA_APOS_FALHA_S, ESPERA_SEM_DADO_S, VALIDADE_S, SgsHttp

PONTOS = [{"data": "01/09/2026", "valor": "7.10"}, {"data": "01/10/2026", "valor": "7.42"}]


class Bcb:
    def __init__(self) -> None:
        self.pedidos: list[httpx.Request] = []
        self.resposta = httpx.Response(200, json=PONTOS)

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        return self.resposta


class Tempo:
    segundos = 0.0

    def __call__(self) -> float:
        return self.segundos


@pytest.fixture
def bcb() -> Bcb:
    return Bcb()


@pytest.fixture
def tempo() -> Tempo:
    return Tempo()


@pytest.fixture
def sgs(bcb, tempo) -> SgsHttp:
    http = httpx.Client(base_url="https://api.bcb.gov.br", transport=httpx.MockTransport(bcb))
    return SgsHttp(http, tempo, hoje=lambda: date(2026, 11, 10))


def test_pede_a_janela_certa_e_devolve_o_ultimo_ponto(sgs, bcb):
    ultimo = sgs.ultimas(["25463"])["25463"]

    assert (ultimo.valor, ultimo.data, ultimo.periodo) == (Decimal("7.42"), date(2026, 10, 1), "a.m.")
    pedido = bcb.pedidos[0]
    assert pedido.url.path == "/dados/serie/bcdata.sgs.25463/dados"
    assert pedido.url.params["dataFinal"] == "10/11/2026"
    assert pedido.url.params["formato"] == "json"
    assert [p.valor for p in sgs.historico("25463", 1)] == [Decimal("7.42")]


def test_datas_futuras_nao_contam(sgs, bcb):
    bcb.resposta = httpx.Response(200, json=[*PONTOS, {"data": "09/12/2026", "valor": "99"}])

    assert sgs.ultimas(["432"])["432"].valor == Decimal("7.42")


def test_cache_vence_depois_de_seis_horas(sgs, bcb, tempo):
    sgs.ultimas(["25463"])
    sgs.ultimas(["25463"])
    assert len(bcb.pedidos) == 1
    tempo.segundos = VALIDADE_S
    sgs.ultimas(["25463"])
    assert len(bcb.pedidos) == 2


@pytest.mark.parametrize(
    "ruim",
    [httpx.Response(500), httpx.Response(200, content=b"<html>"), httpx.Response(200, json=[]),
     httpx.Response(200, json=[{"data": "01/10/2026", "valor": "n/d"}])],
    ids=["erro", "html", "vazia", "valor ilegível"],
)
def test_com_o_bcb_fora_do_ar_vale_o_ultimo_dado(sgs, bcb, tempo, ruim):
    sgs.ultimas(["25463"])
    bcb.resposta = ruim
    tempo.segundos = VALIDADE_S

    assert sgs.ultimas(["25463"])["25463"].valor == Decimal("7.42")
    sgs.ultimas(["25463"])
    assert len(bcb.pedidos) == 2, "depois da falha espera antes de tentar de novo"
    tempo.segundos += ESPERA_APOS_FALHA_S
    sgs.ultimas(["25463"])
    assert len(bcb.pedidos) == 3


def test_resposta_304_sem_pedido_de_cache_tenta_um_periodo_um_dia_menor(bcb):
    respostas = [httpx.Response(304), httpx.Response(200, json=PONTOS)]

    def uma_de_cada_vez(pedido):
        bcb.resposta = respostas.pop(0)
        return Bcb.__call__(bcb, pedido)

    sgs = SgsHttp(
        httpx.Client(base_url="https://api.bcb.gov.br", transport=httpx.MockTransport(uma_de_cada_vez)),
        hoje=lambda: date(2026, 11, 10),
    )

    assert sgs.ultimas(["432"])["432"].valor == Decimal("7.42")
    inicios = [p.url.params["dataInicial"] for p in bcb.pedidos]
    assert inicios == ["09/05/2025", "10/05/2025"]


def test_com_304_em_todas_as_tentativas_a_serie_nao_vem(sgs, bcb):
    bcb.resposta = httpx.Response(304)

    assert sgs.ultimas(["432"]) == {}
    assert len(bcb.pedidos) == 3


def test_sem_nenhum_dado_a_serie_nao_vem(sgs, bcb):
    bcb.resposta = httpx.Response(404)

    assert sgs.ultimas(["25463", "432"]) == {}
    assert sgs.historico("25463", 12) == []
    assert sgs.ultimas([]) == {}


def test_falha_de_rede_ganha_uma_segunda_tentativa(tempo):
    pedidos = []

    def cai_na_primeira(pedido):
        pedidos.append(pedido)
        if len(pedidos) == 1:
            raise httpx.ConnectTimeout("demorou", request=pedido)
        return httpx.Response(200, json=PONTOS)

    http = httpx.Client(base_url="https://api.bcb.gov.br", transport=httpx.MockTransport(cai_na_primeira))
    sgs = SgsHttp(http, tempo, hoje=lambda: date(2026, 11, 10))

    assert sgs.ultimas(["25463"])["25463"].valor == Decimal("7.42")
    assert len(pedidos) == 2


def test_sem_dado_guardado_tenta_de_novo_depois_de_pouco_tempo(tempo):
    pedidos = []

    def sempre_cai(pedido):
        pedidos.append(pedido)
        raise httpx.RemoteProtocolError("caiu", request=pedido)

    http = httpx.Client(base_url="https://api.bcb.gov.br", transport=httpx.MockTransport(sempre_cai))
    sgs = SgsHttp(http, tempo, hoje=lambda: date(2026, 11, 10))

    assert sgs.ultimas(["25463"]) == {}
    assert sgs.ultimas(["25463"]) == {}
    assert len(pedidos) == 2, "duas tentativas e depois uma pausa"
    tempo.segundos = ESPERA_SEM_DADO_S
    sgs.ultimas(["25463"])
    assert len(pedidos) == 4

