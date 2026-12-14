"""Ponto de entrada: `uvicorn pandora_api.principal:app`."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import timedelta

from pandora_api.adaptadores.agendador import AgendadorEmThread, Periodico
from pandora_api.adaptadores.bcb.sgs import SgsHttp
from pandora_api.adaptadores.dados.trilha_json import CAMINHO_PADRAO, TrilhaEmArquivo
from pandora_api.adaptadores.deteccao.anomalias import AnomaliasIsolationForest
from pandora_api.adaptadores.deteccao.apostas import DetectorDeContrapartes, DetectorSpa
from pandora_api.adaptadores.http.app import criar_app
from pandora_api.adaptadores.http.conteiner import Agregador, Apoio, Financeiro, Motores, montar
from pandora_api.adaptadores.ingestao.classificador import ClassificadorLightGBM
from pandora_api.adaptadores.ingestao.documento import LeitorDePdf
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.adaptadores.ingestao.ocr_http import OcrHttp
from pandora_api.adaptadores.lojas.publicas import ConsultaPublicaHttp
from pandora_api.adaptadores.open_finance.pluggy import PluggyHttp
from pandora_api.adaptadores.persistencia.postgres import (
    AvisosPostgres,
    BancoPostgres,
    CartoesPostgres,
    CasaisPostgres,
    CiclosDeTrilhaPostgres,
    ConexoesPostgres,
    ConsentimentosPostgres,
    CredenciaisOpenFinancePostgres,
    CustosDoCuidadoPostgres,
    DelegacoesPostgres,
    DiarioPostgres,
    DividasPostgres,
    EsperasPostgres,
    ExtratosPostgres,
    MetasPostgres,
    PerfisPostgres,
    SessoesPostgres,
    SuitabilityPostgres,
    TransacoesPostgres,
    TravasPostgres,
    UsuariosPostgres,
    VinculosPostgres,
)
from pandora_api.adaptadores.rag.acervo import AcervoPostgres, AssistenteComReserva
from pandora_api.adaptadores.rag.http import AssistenteHttp, GeradorDeLicoesHttp
from pandora_api.adaptadores.relatorios.dossie_pdf import DossiePdf
from pandora_api.adaptadores.seguranca.cifra import CifradorFernet
from pandora_api.adaptadores.seguranca.pseudonimo import PseudonimoHmac
from pandora_api.adaptadores.seguranca.scrypt import HasherScrypt, RelogioDoSistema
from pandora_api.aplicacao.open_finance import AVISO_INTERROMPIDA
from pandora_api.aplicacao.raio_x import AVISO_INTERROMPIDO
from pandora_api.config import Config

VERIFICAR_SINCRONIZACAO_A_CADA = timedelta(minutes=5)
PRIMEIRA_VERIFICACAO_EM_S = 60


def criar_app_padrao():
    config = Config.do_ambiente()
    banco = BancoPostgres(config.url_banco)
    extratos = ExtratosPostgres(banco)
    conexoes = ConexoesPostgres(banco)
    # Filas separadas: ler um PDF escaneado leva minutos e não pode segurar a importação do banco.
    agendador = AgendadorEmThread()
    agendador_open_finance = AgendadorEmThread()
    pluggy = (
        PluggyHttp(config.pluggy_client_id, config.pluggy_client_secret, config.pluggy_url_webhook)
        if config.pluggy_client_id and config.pluggy_client_secret
        else None
    )
    cifrador = CifradorFernet(config.chave_credenciais) if config.chave_credenciais else None
    credenciais_open_finance = CredenciaisOpenFinancePostgres(banco)

    @asynccontextmanager
    async def ciclo(_app):
        banco.migrar()
        extratos.interromper_pendentes(AVISO_INTERROMPIDO)
        conexoes.interromper_pendentes(AVISO_INTERROMPIDA)
        periodico = None
        if config.intervalo_sincronizacao is not None:
            periodico = Periodico(
                lambda: conteiner.open_finance.sincronizar_vencidas(config.intervalo_sincronizacao),
                VERIFICAR_SINCRONIZACAO_A_CADA.total_seconds(),
                PRIMEIRA_VERIFICACAO_EM_S,
            )
            periodico.iniciar()
        yield
        if periodico is not None:
            periodico.encerrar()
        agendador.encerrar()
        agendador_open_finance.encerrar()
        conteiner.open_finance.fechar()
        if pluggy is not None:
            pluggy.fechar()
        banco.fechar()

    conteiner = montar(
        UsuariosPostgres(banco),
        SessoesPostgres(banco),
        ConsentimentosPostgres(banco),
        HasherScrypt(),
        RelogioDoSistema(),
        config.duracao_sessao,
        AssistenteComReserva(
            AssistenteHttp(config.url_rag, token=config.token_rag, proxy=config.proxy_rag),
            AcervoPostgres(banco),
        ),
        TrilhaEmArquivo(config.caminho_trilha or CAMINHO_PADRAO),
        Financeiro(
            extratos,
            TransacoesPostgres(banco),
            LeitorPandora(),
            ClassificadorLightGBM.carregar(config.caminho_modelo),
            LeitorDePdf(),
            OcrHttp(config.url_rag),
            agendador,
        ),
        Agregador(
            conexoes,
            pluggy,
            agendador_open_finance,
            aceita_webhook=bool(config.pluggy_url_webhook),
            credenciais=credenciais_open_finance,
            cifrador=cifrador,
            fabrica_banco=lambda cid, csec: PluggyHttp(cid, csec, config.pluggy_url_webhook),
        ),
        Motores(
            DividasPostgres(banco),
            PerfisPostgres(banco),
            TravasPostgres(banco),
            MetasPostgres(banco),
            EsperasPostgres(banco),
            SuitabilityPostgres(banco),
            SgsHttp(),
            DetectorSpa(),
            AnomaliasIsolationForest(),
            DossiePdf(),
            ConsultaPublicaHttp(),
            DetectorDeContrapartes(),
            CartoesPostgres(banco),
        ),
        Apoio(
            VinculosPostgres(banco),
            AvisosPostgres(banco),
            DiarioPostgres(banco),
            CasaisPostgres(banco),
            DelegacoesPostgres(banco),
            CustosDoCuidadoPostgres(banco),
        ),
        config.limite_auth_por_minuto,
        config.limite_chat_por_minuto,
        config.limite_preparo_por_minuto,
        ciclos_de_trilha=CiclosDeTrilhaPostgres(banco),
        gerador_de_licoes=GeradorDeLicoesHttp(config.url_rag),
        limiar_confianca_revisao=config.limiar_confianca_revisao,
        pseudonimo_da_contraparte=PseudonimoHmac(config.chave_credenciais) if config.chave_credenciais else None,
    )
    return criar_app(conteiner, config.origens_cors, lifespan=ciclo, origens_cors_regex=config.origens_cors_regex)


app = criar_app_padrao()
