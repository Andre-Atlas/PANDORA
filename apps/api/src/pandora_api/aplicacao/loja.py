"""Conferir uma loja antes de pagar (RF07). Nada do que a pessoa mandou é guardado."""

from __future__ import annotations

import logging
from dataclasses import replace

from pandora_api.dominio.conversa import Anexo, TipoDeAnexo
from pandora_api.dominio.erros import ConsultaIndisponivel, RespostaInvalida
from pandora_api.dominio.loja import (
    Anuncio,
    ConferenciaDeLoja,
    cnpj_confere,
    cnpj_do_anuncio,
    dominio_da_loja,
    ordenar,
    sinal_de_cnpj,
    sinal_de_desconto,
    sinal_de_dominio,
    sinal_de_pagamento,
)
from pandora_api.dominio.transacao import FUSO_DA_PESSOA
from pandora_api.portas.assistente import AssistenteElpis
from pandora_api.portas.motores import ConsultaDeLoja
from pandora_api.portas.servicos import Relogio

_log = logging.getLogger("pandora.loja")


class VerificadorDeLoja:
    def __init__(self, consulta: ConsultaDeLoja, assistente: AssistenteElpis, relogio: Relogio) -> None:
        self._consulta = consulta
        self._assistente = assistente
        self._relogio = relogio

    def verificar(self, anuncio: Anuncio, imagem: Anexo | None = None) -> ConferenciaDeLoja:
        if imagem is not None and imagem.tipo != TipoDeAnexo.IMAGEM:
            raise RespostaInvalida("Para conferir a loja, envie um print ou uma foto do anúncio.")
        if imagem is None and not ((anuncio.link or "").strip() or anuncio.texto.strip() or anuncio.cnpj):
            raise RespostaInvalida("Mande o link, o texto, o print do anúncio ou o CNPJ da loja.")
        if imagem is not None:
            lido = self._assistente.ler_anuncio(imagem)
            anuncio = replace(anuncio, texto=f"{anuncio.texto}\n{lido}".strip())

        # Para fora vão só o CNPJ válido e o domínio.
        cnpj = cnpj_do_anuncio(anuncio)
        consultavel = cnpj if cnpj and cnpj_confere(cnpj) else None
        empresa, consultou_cnpj = None, False
        if consultavel:
            try:
                empresa, consultou_cnpj = self._consulta.empresa(consultavel), True
            except ConsultaIndisponivel as erro:
                _log.warning("consulta de CNPJ indisponível: %s", erro)
        dominio, plataforma = dominio_da_loja(anuncio)
        registrado_em, consultou_dominio = None, False
        if dominio:
            try:
                registrado_em, consultou_dominio = self._consulta.registro_do_dominio(dominio), True
            except ConsultaIndisponivel as erro:
                _log.warning("consulta de domínio indisponível: %s", erro)

        hoje = self._relogio.agora().astimezone(FUSO_DA_PESSOA).date()
        sinais = ordenar(
            (
                sinal_de_pagamento(anuncio),
                sinal_de_cnpj(anuncio, cnpj, empresa, consultou_cnpj),
                sinal_de_dominio(dominio, plataforma, registrado_em, consultou_dominio, hoje),
                sinal_de_desconto(anuncio),
            )
        )
        return ConferenciaDeLoja(sinais, consultavel, dominio)
