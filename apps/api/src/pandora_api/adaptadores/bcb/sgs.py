"""Séries do SGS, o sistema de séries temporais do Banco Central.

Consulta ao vivo com cache. Se o BCB não responder, vale o último dado obtido; sem nenhum, a série
simplesmente não vem e quem chama mostra o resultado sem a comparação.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from threading import Lock

import httpx

from pandora_api.dominio.divida import Serie
from pandora_api.dominio.transacao import FUSO_DA_PESSOA

logger = logging.getLogger("pandora.bcb")

URL = "https://api.bcb.gov.br"
CATALOGO: dict[str, tuple[str, str]] = {
    "22022": ("Juros do cartão de crédito rotativo, pessoas físicas", "a.a."),
    "25477": ("Juros do cartão de crédito rotativo total, pessoas físicas", "a.m."),
    "25463": ("Juros do cheque especial, pessoas físicas", "a.m."),
    "25464": ("Juros do crédito pessoal não consignado", "a.m."),
    "25467": ("Juros do crédito consignado para beneficiários do INSS", "a.m."),
    "432": ("Meta Selic", "a.a."),
    "12": ("CDI", "a.d."),
    "433": ("IPCA, variação mensal", "a.m."),
}
VALIDADE_S = 6 * 60 * 60
ESPERA_APOS_FALHA_S = 5 * 60
ESPERA_SEM_DADO_S = 30
"""Sem nenhum valor guardado, a tela fica sem a comparação: vale tentar de novo mais cedo."""
TENTATIVAS_DE_REDE = 2
JANELA = timedelta(days=550)
TENTATIVAS_APOS_304 = 3


class SgsHttp:
    def __init__(
        self,
        cliente: httpx.Client | None = None,
        segundos: Callable[[], float] = time.monotonic,
        hoje: Callable[[], date] = lambda: datetime.now(FUSO_DA_PESSOA).date(),
    ) -> None:
        self._cliente = cliente or httpx.Client(base_url=URL, timeout=httpx.Timeout(8.0, connect=5.0))
        self._segundos = segundos
        self._hoje = hoje
        self._cache: dict[str, list[Serie]] = {}
        self._renovar_em: dict[str, float] = {}
        self._trava = Lock()

    def ultimas(self, codigos: Sequence[str]) -> dict[str, Serie]:
        if not codigos:
            return {}
        with ThreadPoolExecutor(max_workers=min(4, len(codigos))) as filas:
            historicos = dict(zip(codigos, filas.map(self._pontos, codigos), strict=True))
        return {codigo: pontos[-1] for codigo, pontos in historicos.items() if pontos}

    def historico(self, codigo: str, quantos: int) -> list[Serie]:
        return self._pontos(codigo)[-quantos:]

    def _pontos(self, codigo: str) -> list[Serie]:
        nome, periodo = CATALOGO[codigo]
        with self._trava:
            if self._segundos() < self._renovar_em.get(codigo, 0):
                return self._cache.get(codigo, [])
        try:
            pontos = self._buscar(codigo, nome, periodo)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, InvalidOperation) as erro:
            logger.warning("SGS %s indisponível: %s", codigo, type(erro).__name__)
            with self._trava:
                espera = ESPERA_APOS_FALHA_S if codigo in self._cache else ESPERA_SEM_DADO_S
                self._renovar_em[codigo] = self._segundos() + espera
                return self._cache.get(codigo, [])
        with self._trava:
            self._cache[codigo] = pontos
            self._renovar_em[codigo] = self._segundos() + VALIDADE_S
        return pontos

    def _buscar(self, codigo: str, nome: str, periodo: str) -> list[Serie]:
        hoje = self._hoje()
        for recuo in range(TENTATIVAS_APOS_304):
            resposta = self._pedir(
                f"/dados/serie/bcdata.sgs.{codigo}/dados",
                {
                    "formato": "json",
                    "dataInicial": f"{hoje - JANELA + timedelta(days=recuo):%d/%m/%Y}",
                    "dataFinal": f"{hoje:%d/%m/%Y}",
                },
            )
            # O servidor do BCB às vezes responde 304, sem corpo, a quem não perguntou por versão em cache, e
            # insiste nisso para o mesmo endereço. Um período um dia menor é outro endereço.
            if resposta.status_code != httpx.codes.NOT_MODIFIED:
                break
        resposta.raise_for_status()
        pontos = [
            Serie(codigo, datetime.strptime(p["data"], "%d/%m/%Y").date(), Decimal(p["valor"]), nome, periodo)
            for p in resposta.json()
        ]
        # A meta Selic vem com datas futuras (vale até a próxima reunião): só conta o que já chegou.
        publicados = sorted((p for p in pontos if p.data <= hoje), key=lambda p: p.data)
        if not publicados:
            raise ValueError("série sem pontos no período")
        return publicados

    def _pedir(self, caminho: str, parametros: dict[str, str]) -> httpx.Response:
        """O servidor do BCB às vezes derruba ou demora a abrir a conexão: uma falha de rede ganha outra chance."""
        for tentativa in range(1, TENTATIVAS_DE_REDE + 1):
            try:
                return self._cliente.get(caminho, params=parametros)
            except httpx.TransportError:
                if tentativa == TENTATIVAS_DE_REDE:
                    raise
        raise AssertionError("inalcançável")
