"""Monta os casos de uso com os adaptadores escolhidos."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from pandora_api.adaptadores.http.limite import Limite, Limites
from pandora_api.adaptadores.persistencia.memoria import CartoesEmMemoria, CiclosDeTrilhaEmMemoria
from pandora_api.aplicacao.cartoes import Cartoes
from pandora_api.aplicacao.casal import PainelDoCasal
from pandora_api.aplicacao.chat import Chat
from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.aplicacao.contas import Contas
from pandora_api.aplicacao.contatos import Contatos
from pandora_api.aplicacao.contexto import ContextoDaConversa
from pandora_api.aplicacao.cuidado import AcessoDaCuidadora, CustosDoCuidadoDaPessoa
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.aplicacao.diario import Diario
from pandora_api.aplicacao.dividas import Dividas
from pandora_api.aplicacao.importacao import Importador
from pandora_api.aplicacao.loja import VerificadorDeLoja
from pandora_api.aplicacao.open_finance import OpenFinance
from pandora_api.aplicacao.pessoa import (
    ContestacaoDePix,
    Esperas,
    Metas,
    Perfis,
    Reserva,
    Suitability,
    Travas,
)
from pandora_api.aplicacao.privacidade import Privacidade
from pandora_api.aplicacao.raio_x import Extratos, Transacoes
from pandora_api.aplicacao.transicao import Transicao
from pandora_api.aplicacao.trilha import Trilha
from pandora_api.dominio.transacao import LIMIAR_CONFIANCA_REVISAO_PADRAO
from pandora_api.portas.assistente import AssistenteElpis
from pandora_api.portas.ingestao import (
    ClassificadorTransacoes,
    LeitorDeDocumento,
    LeitorExtrato,
    LeitorOcr,
)
from pandora_api.portas.motores import (
    ConsultaDeLoja,
    DetectorDeAnomalias,
    DetectorDeApostas,
    DetectorDeContrapartes,
    GeradorDeDossie,
    TaxasBCB,
)
from pandora_api.portas.open_finance import BancoAberto, Cifrador, FabricaBancoAberto
from pandora_api.portas.repositorios import (
    RepositorioAvisos,
    RepositorioCartoes,
    RepositorioCasais,
    RepositorioConexoes,
    RepositorioConsentimentos,
    RepositorioCredenciaisOpenFinance,
    RepositorioCustosDoCuidado,
    RepositorioDelegacoes,
    RepositorioDiario,
    RepositorioDividas,
    RepositorioEsperas,
    RepositorioExtratos,
    RepositorioMetas,
    RepositorioPerfis,
    RepositorioSessoes,
    RepositorioSuitability,
    RepositorioTransacoes,
    RepositorioTravas,
    RepositorioUsuarios,
    RepositorioVinculos,
)
from pandora_api.portas.servicos import Agendador, HasherSenha, Relogio
from pandora_api.portas.trilha import GeradorDeLicoes, RepositorioCiclosDeTrilha, RepositorioTrilha


@dataclass(frozen=True)
class Conteiner:
    contas: Contas
    consentimentos: Consentimentos
    privacidade: Privacidade
    chat: Chat
    trilha: Trilha
    extratos: Extratos
    transacoes: Transacoes
    limites: Limites
    open_finance: OpenFinance
    dividas: Dividas
    diagnostico: Diagnostico
    perfis: Perfis
    metas: Metas
    cartoes: Cartoes
    esperas: Esperas
    travas: Travas
    reserva: Reserva
    suitability: Suitability
    contestacao: ContestacaoDePix
    contatos: Contatos
    diario: Diario
    casal: PainelDoCasal
    cuidadora: AcessoDaCuidadora
    custos_do_cuidado: CustosDoCuidadoDaPessoa
    loja: VerificadorDeLoja
    transicao: Transicao
    relogio: Relogio
    aceita_webhook: bool
    """Só há webhook quando existe uma URL pública configurada para o agregador."""


@dataclass(frozen=True)
class Financeiro:
    """Repositórios e adaptadores do Raio-X (#72)."""

    extratos: RepositorioExtratos
    transacoes: RepositorioTransacoes
    leitor: LeitorExtrato
    classificador: ClassificadorTransacoes
    documentos: LeitorDeDocumento
    ocr: LeitorOcr | None = None
    agendador: Agendador | None = None


@dataclass(frozen=True)
class Agregador:
    """Repositório e adaptadores do Open Finance (RF01). Sem `banco`, as rotas respondem 503."""

    conexoes: RepositorioConexoes
    banco: BancoAberto | None = None
    agendador: Agendador | None = None
    aceita_webhook: bool = False
    esperar: Callable[[float], None] = time.sleep
    credenciais: RepositorioCredenciaisOpenFinance | None = None
    cifrador: Cifrador | None = None
    fabrica_banco: FabricaBancoAberto | None = None


@dataclass(frozen=True)
class Apoio:
    """Repositórios do apoio: contato de confiança e painel do casal (RF16) e diário de humor (RF15)."""

    vinculos: RepositorioVinculos
    avisos: RepositorioAvisos
    diario: RepositorioDiario
    casais: RepositorioCasais
    delegacoes: RepositorioDelegacoes
    custos_do_cuidado: RepositorioCustosDoCuidado


@dataclass(frozen=True)
class Motores:
    """Repositórios e adaptadores dos cálculos (#65, #71, #84)."""

    dividas: RepositorioDividas
    perfis: RepositorioPerfis
    travas: RepositorioTravas
    metas: RepositorioMetas
    esperas: RepositorioEsperas
    suitability: RepositorioSuitability
    taxas: TaxasBCB
    detector_apostas: DetectorDeApostas
    detector_anomalias: DetectorDeAnomalias
    gerador_dossie: GeradorDeDossie
    lojas: ConsultaDeLoja
    detector_contrapartes: DetectorDeContrapartes | None = None
    cartoes: RepositorioCartoes | None = None
    """Sem ele, o contêiner guarda os cartões em memória (testes e documentação)."""


def montar(
    usuarios: RepositorioUsuarios,
    sessoes: RepositorioSessoes,
    consentimentos: RepositorioConsentimentos,
    hasher: HasherSenha,
    relogio: Relogio,
    duracao_sessao: timedelta,
    assistente: AssistenteElpis,
    repositorio_trilha: RepositorioTrilha,
    financeiro: Financeiro,
    agregador: Agregador,
    motores: Motores,
    apoio: Apoio,
    limite_auth_por_minuto: int = 10,
    limite_chat_por_minuto: int = 20,
    limite_preparo_por_minuto: int = 60,
    ciclos_de_trilha: RepositorioCiclosDeTrilha | None = None,
    gerador_de_licoes: GeradorDeLicoes | None = None,
    limiar_confianca_revisao: float = LIMIAR_CONFIANCA_REVISAO_PADRAO,
    pseudonimo_da_contraparte: Callable[[UUID, str], str | None] | None = None,
) -> Conteiner:
    """Sem `gerador_de_licoes`, o "Aprender mais" responde 503. Sem `ciclos_de_trilha`, os ciclos ficam em
    memória (testes e documentação)."""
    casos_consentimento = Consentimentos(consentimentos, relogio)
    dividas = Dividas(motores.dividas, motores.taxas, casos_consentimento, relogio)
    repositorio_de_cartoes = motores.cartoes or CartoesEmMemoria()
    repositorio_de_ciclos = ciclos_de_trilha or CiclosDeTrilhaEmMemoria()
    diagnostico = Diagnostico(
        financeiro.transacoes,
        motores.perfis,
        usuarios,
        dividas,
        motores.detector_apostas,
        motores.detector_anomalias,
        motores.gerador_dossie,
        relogio,
        repositorio_de_cartoes,
    )
    open_finance = OpenFinance(
        agregador.conexoes,
        agregador.banco,
        Importador(
            financeiro.transacoes,
            financeiro.classificador,
            motores.detector_apostas,
            motores.detector_contrapartes,
            pseudonimo_da_contraparte,
        ),
        casos_consentimento,
        relogio,
        agregador.agendador,
        dividas,
        agregador.esperar,
        credenciais=agregador.credenciais,
        cifrador=agregador.cifrador,
        fabrica_banco=agregador.fabrica_banco,
    )
    metas = Metas(motores.metas, casos_consentimento, relogio)
    cartoes = Cartoes(repositorio_de_cartoes, financeiro.transacoes, casos_consentimento, relogio)
    reserva = Reserva(diagnostico, motores.perfis, motores.taxas)
    contatos = Contatos(apoio.vinculos, apoio.avisos, casos_consentimento, relogio)
    cuidadora = AcessoDaCuidadora(apoio.delegacoes, diagnostico, casos_consentimento, relogio)
    custos_do_cuidado = CustosDoCuidadoDaPessoa(
        apoio.custos_do_cuidado, financeiro.transacoes, diagnostico, casos_consentimento
    )
    return Conteiner(
        contas=Contas(usuarios, sessoes, hasher, relogio, duracao_sessao),
        consentimentos=casos_consentimento,
        # Todo repositório com dado pessoal entra aqui. O Open Finance vai primeiro (depende de serviço
        # externo: se falhar, nada fica apagado pela metade) e o de usuários, por último.
        privacidade=Privacidade(
            [
                open_finance,
                contatos,
                apoio.avisos,
                apoio.vinculos,
                apoio.diario,
                apoio.casais,
                apoio.delegacoes,
                apoio.custos_do_cuidado,
                motores.dividas,
                motores.perfis,
                motores.travas,
                motores.metas,
                repositorio_de_cartoes,
                motores.esperas,
                motores.suitability,
                repositorio_de_ciclos,
                financeiro.transacoes,
                financeiro.extratos,
                sessoes,
                consentimentos,
                usuarios,
            ]
        ),
        chat=Chat(
            assistente,
            ContextoDaConversa(
                diagnostico, dividas, motores.taxas, casos_consentimento, cuidadora, custos_do_cuidado
            ),
            reserva,
            contatos,
        ),
        trilha=Trilha(
            repositorio_trilha,
            assistente,
            repositorio_de_ciclos,
            gerador_de_licoes,
            motores.dividas,
            financeiro.transacoes,
            casos_consentimento,
            relogio,
        ),
        extratos=Extratos(
            financeiro.extratos,
            financeiro.transacoes,
            financeiro.leitor,
            financeiro.classificador,
            casos_consentimento,
            relogio,
            financeiro.ocr,
            financeiro.agendador,
            motores.detector_apostas,
        ),
        transacoes=Transacoes(
            financeiro.transacoes,
            financeiro.classificador,
            limiar_confianca_revisao=limiar_confianca_revisao,
            relogio=relogio,
        ),
        limites=Limites(
            Limite(limite_auth_por_minuto, relogio),
            Limite(limite_chat_por_minuto, relogio),
            Limite(limite_preparo_por_minuto, relogio),
            Limite(limite_auth_por_minuto, relogio),
        ),
        open_finance=open_finance,
        dividas=dividas,
        diagnostico=diagnostico,
        perfis=Perfis(motores.perfis, casos_consentimento, relogio),
        metas=metas,
        cartoes=cartoes,
        esperas=Esperas(motores.esperas, diagnostico, dividas, metas, casos_consentimento, relogio),
        travas=Travas(motores.travas, relogio, contatos),
        reserva=reserva,
        suitability=Suitability(motores.suitability, casos_consentimento, relogio),
        contestacao=ContestacaoDePix(financeiro.transacoes, casos_consentimento, relogio),
        contatos=contatos,
        diario=Diario(
            apoio.diario,
            financeiro.transacoes,
            motores.detector_apostas,
            assistente,
            casos_consentimento,
            relogio,
        ),
        casal=PainelDoCasal(apoio.casais, metas, diagnostico, casos_consentimento, relogio),
        cuidadora=cuidadora,
        custos_do_cuidado=custos_do_cuidado,
        loja=VerificadorDeLoja(motores.lojas, assistente, relogio),
        transicao=Transicao(financeiro.documentos, diagnostico, casos_consentimento),
        relogio=relogio,
        aceita_webhook=agregador.aceita_webhook,
    )
