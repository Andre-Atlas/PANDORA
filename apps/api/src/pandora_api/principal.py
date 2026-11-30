"""Ponto de entrada: `uvicorn pandora_api.principal:app`."""

from __future__ import annotations

from contextlib import asynccontextmanager

from pandora_api.adaptadores.agendador import AgendadorEmThread
from pandora_api.adaptadores.dados.trilha_json import CAMINHO_PADRAO, TrilhaEmArquivo
from pandora_api.adaptadores.http.app import criar_app
from pandora_api.adaptadores.http.conteiner import Financeiro, montar
from pandora_api.adaptadores.ingestao.classificador import ClassificadorLightGBM
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.adaptadores.ingestao.ocr_http import OcrHttp
from pandora_api.adaptadores.persistencia.postgres import (
    BancoPostgres,
    ConsentimentosPostgres,
    ExtratosPostgres,
    SessoesPostgres,
    TransacoesPostgres,
    UsuariosPostgres,
)
from pandora_api.adaptadores.rag.http import AssistenteHttp
from pandora_api.adaptadores.seguranca.scrypt import HasherScrypt, RelogioDoSistema
from pandora_api.aplicacao.raio_x import AVISO_INTERROMPIDO
from pandora_api.config import Config


def criar_app_padrao():
    config = Config.do_ambiente()
    banco = BancoPostgres(config.url_banco)
    extratos = ExtratosPostgres(banco)
    agendador = AgendadorEmThread()

    @asynccontextmanager
    async def ciclo(_app):
        banco.migrar()
        extratos.interromper_pendentes(AVISO_INTERROMPIDO)
        yield
        agendador.encerrar()
        banco.fechar()

    conteiner = montar(
        UsuariosPostgres(banco),
        SessoesPostgres(banco),
        ConsentimentosPostgres(banco),
        HasherScrypt(),
        RelogioDoSistema(),
        config.duracao_sessao,
        AssistenteHttp(config.url_rag),
        TrilhaEmArquivo(config.caminho_trilha or CAMINHO_PADRAO),
        Financeiro(
            extratos,
            TransacoesPostgres(banco),
            LeitorPandora(),
            ClassificadorLightGBM.carregar(config.caminho_modelo),
            OcrHttp(config.url_rag),
            agendador,
        ),
        config.limite_auth_por_minuto,
        config.limite_chat_por_minuto,
    )
    return criar_app(conteiner, config.origens_cors, lifespan=ciclo)


app = criar_app_padrao()
