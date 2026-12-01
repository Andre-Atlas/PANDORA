"""CNPJ pela BrasilAPI e data de registro de domínio por RDAP.

Para fora vão só o CNPJ ou o domínio, e só quando a pessoa pede a conferência da loja. Domínios `.br`
são consultados no Registro.br; os demais, pelo rdap.org, que encaminha ao registro responsável.
"""

from __future__ import annotations

import re
from datetime import date, datetime

import httpx

from pandora_api.dominio.erros import ConsultaIndisponivel
from pandora_api.dominio.loja import Empresa

URL_DO_CNPJ = "https://brasilapi.com.br/api/cnpj/v1/"
URL_DO_REGISTRO_BR = "https://rdap.registro.br/domain/"
URL_RDAP = "https://rdap.org/domain/"
TEMPO_MAXIMO = httpx.Timeout(8.0, connect=5.0)
_RE_CNPJ = re.compile(r"\d{14}")
_RE_DOMINIO = re.compile(r"(?:[a-z0-9-]{1,63}\.)+[a-z0-9-]{2,63}")


class ConsultaPublicaHttp:
    def __init__(self, cliente: httpx.Client | None = None) -> None:
        # O agente é genérico: nada sobre a pessoa nem sobre o projeto segue no pedido.
        self._cliente = cliente or httpx.Client(timeout=TEMPO_MAXIMO, headers={"User-Agent": "consulta-publica/1.0"})

    def empresa(self, cnpj: str) -> Empresa | None:
        if not _RE_CNPJ.fullmatch(cnpj):
            raise ConsultaIndisponivel("CNPJ fora do formato")
        d = self._ler(URL_DO_CNPJ + cnpj)
        if d is None:
            return None
        razao, situacao = d.get("razao_social"), d.get("descricao_situacao_cadastral")
        if not isinstance(razao, str) or not isinstance(situacao, str) or not razao or not situacao:
            raise ConsultaIndisponivel("resposta inesperada da base de CNPJ")
        fantasia = d.get("nome_fantasia")
        return Empresa(
            razao[:200],
            fantasia[:200] if isinstance(fantasia, str) and fantasia.strip() else None,
            situacao[:40],
            _data(d.get("data_inicio_atividade")),
        )

    def registro_do_dominio(self, dominio: str) -> date | None:
        if not _RE_DOMINIO.fullmatch(dominio):
            raise ConsultaIndisponivel("domínio fora do formato")
        base = URL_DO_REGISTRO_BR if dominio.endswith(".br") else URL_RDAP
        d = self._ler(base + dominio)
        if d is None:
            return None
        eventos = d.get("events")
        for evento in eventos if isinstance(eventos, list) else []:
            if isinstance(evento, dict) and evento.get("eventAction") == "registration":
                return _data(evento.get("eventDate"))
        return None

    def _ler(self, url: str) -> dict | None:
        """O JSON da consulta; None para 404 (não consta)."""
        try:
            r = self._cliente.get(url, follow_redirects=True)
        except httpx.HTTPError as erro:
            raise ConsultaIndisponivel(f"sem resposta ({type(erro).__name__})") from erro
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise ConsultaIndisponivel(f"a consulta respondeu {r.status_code}")
        try:
            d = r.json()
        except ValueError as erro:
            raise ConsultaIndisponivel("resposta que não é JSON") from erro
        if not isinstance(d, dict):
            raise ConsultaIndisponivel("resposta inesperada")
        return d


def _data(texto: object) -> date | None:
    if not isinstance(texto, str):
        return None
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")).date()
    except ValueError:
        return None
