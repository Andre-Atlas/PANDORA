"""O que a pessoa decide: perfil, metas, reserva, perfil de investidor (RF13, RF14) e travas (RF11)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from pandora_ingestion.mascara import mascarar

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep
from pandora_api.adaptadores.http.esquemas import (
    CartaoEntrada,
    CartaoSaida,
    CartoesSaida,
    CompraEmEsperaEntrada,
    CompraEmEsperaSaida,
    ComprasEmEsperaSaida,
    ContaDeCartaoSaida,
    DecisaoDaCompra,
    DegrauDaReserva,
    ImpactoDoCreditoSaida,
    MetaAlteracao,
    MetaEntrada,
    MetaSaida,
    OpcaoSuitability,
    PerfilEntrada,
    PerfilSaida,
    PerguntaSuitability,
    ReservaSaida,
    SimulacaoEntrada,
    SimulacaoSaida,
    SobraDoMesSaida,
    SuitabilityEntrada,
    SuitabilitySaida,
    TravaEntrada,
    TravaSaida,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo, simulacao
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.espera import CompraEmEspera, ImpactoDoCredito, SobraDoMes, TipoDeEspera
from pandora_api.dominio.meta import Meta
from pandora_api.dominio.suitability import PERGUNTAS, ResultadoSuitability
from pandora_api.dominio.travas import Trava

perfil = APIRouter(tags=["perfil"], responses=respostas(401))
reserva = APIRouter(tags=["reserva"], responses=respostas(401))
travas = APIRouter(tags=["protecao"], responses=respostas(401))

_ESCRITA = respostas(403, 422)


# --- Perfil ------------------------------------------------------------------


@perfil.get("/perfil", summary="O que a pessoa contou sobre si")
def obter_perfil(usuario: UsuarioDep, c: ConteinerDep) -> PerfilSaida:
    atual = c.perfis.obter(usuario.id)
    return PerfilSaida.model_validate(atual) if atual else PerfilSaida()


@perfil.patch("/perfil", summary="Atualizar o perfil", responses=_ESCRITA)
def atualizar_perfil(dados: PerfilEntrada, usuario: UsuarioDep, c: ConteinerDep) -> PerfilSaida:
    return PerfilSaida.model_validate(c.perfis.atualizar(usuario.id, dados.model_dump(exclude_unset=True)))


# --- Metas -------------------------------------------------------------------


def _meta(m: Meta, c) -> MetaSaida:
    return MetaSaida(
        id=m.id,
        nome=m.nome,
        alvo_centavos=m.alvo_centavos,
        guardado_centavos=m.guardado_centavos,
        falta_centavos=m.falta_centavos,
        prazo=m.prazo,
        aporte_mensal_necessario_centavos=m.aporte_mensal_necessario(c.diagnostico.hoje()),
        criada_em=m.criada_em,
    )


def _nome(texto: str) -> str:
    nome = mascarar(" ".join(texto.split()))
    if not nome:
        raise RespostaInvalida("Dê um nome à meta.")
    return nome


@perfil.get("/metas", summary="Listar metas (RF13)")
def listar_metas(usuario: UsuarioDep, c: ConteinerDep) -> list[MetaSaida]:
    return [_meta(m, c) for m in c.metas.listar(usuario.id)]


@perfil.post("/metas", status_code=status.HTTP_201_CREATED, summary="Criar meta", responses=_ESCRITA)
def criar_meta(dados: MetaEntrada, usuario: UsuarioDep, c: ConteinerDep) -> MetaSaida:
    return _meta(c.metas.criar(usuario.id, dados.model_dump() | {"nome": _nome(dados.nome)}), c)


@perfil.patch("/metas/{meta_id}", summary="Atualizar meta", responses=_ESCRITA | respostas(404))
def alterar_meta(meta_id: UUID, dados: MetaAlteracao, usuario: UsuarioDep, c: ConteinerDep) -> MetaSaida:
    mudancas = dados.model_dump(exclude_unset=True)
    if any(valor is None for campo, valor in mudancas.items() if campo != "prazo"):
        raise RespostaInvalida("Só o prazo pode ficar vazio.")
    if "nome" in mudancas:
        mudancas["nome"] = _nome(mudancas["nome"])
    return _meta(c.metas.alterar(usuario.id, meta_id, mudancas), c)


@perfil.delete(
    "/metas/{meta_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Apagar meta", responses=respostas(404)
)
def apagar_meta(meta_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.metas.remover(usuario.id, meta_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Cartões -----------------------------------------------------------------


def _cartao(x) -> CartaoSaida:
    return CartaoSaida(
        id=x.id,
        apelido=x.apelido,
        conta_id=x.conta_id,
        dia_fechamento=x.dia_fechamento,
        dia_vencimento=x.dia_vencimento,
        criado_em=x.criado_em,
    )


@perfil.get("/cartoes", summary="Cartões com fechamento e vencimento informados (RF13)")
def listar_cartoes(usuario: UsuarioDep, c: ConteinerDep) -> CartoesSaida:
    return CartoesSaida(
        cartoes=[_cartao(x) for x in c.cartoes.listar(usuario.id)],
        contas_para_cadastrar=[
            ContaDeCartaoSaida(conta_id=x.conta_id, lancamentos=x.lancamentos)
            for x in c.cartoes.contas_de_cartao(usuario.id)
        ],
    )


@perfil.post(
    "/cartoes",
    status_code=status.HTTP_201_CREATED,
    summary="Informar o fechamento e o vencimento de um cartão",
    responses=_ESCRITA | respostas(409),
)
def criar_cartao(dados: CartaoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> CartaoSaida:
    apelido = mascarar(" ".join(dados.apelido.split()))
    if not apelido:
        raise RespostaInvalida("Dê um nome ao cartão.")
    return _cartao(
        c.cartoes.criar(usuario.id, apelido, dados.conta_id, dados.dia_fechamento, dados.dia_vencimento)
    )


@perfil.delete(
    "/cartoes/{cartao_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Apagar um cartão",
    responses=respostas(404),
)
def apagar_cartao(cartao_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.cartoes.remover(usuario.id, cartao_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Reserva e perfil de investidor ------------------------------------------


@reserva.get("/reserva", summary="Degraus da reserva de emergência (RF14)", responses=respostas(409))
def obter_reserva(
    usuario: UsuarioDep,
    c: ConteinerDep,
    aporte_mensal_centavos: Annotated[int | None, Query(gt=0, le=100_000_000)] = None,
) -> ReservaSaida:
    r = c.reserva.situacao(usuario.id, aporte_mensal_centavos)
    return ReservaSaida(
        guardado_centavos=r.guardado_centavos,
        guardado_informado=r.guardado_informado,
        essencial_centavos=r.essencial_centavos,
        dias_protegidos=r.dias_protegidos,
        degraus=[DegrauDaReserva.model_validate(d) for d in r.degraus],
        calculo=calculo(
            (
                Entrada("Gastos essenciais por mês", reais(r.essencial_centavos)),
                Entrada("Guardado", reais(r.guardado_centavos) if r.guardado_informado else "não informado"),
                Entrada("Dias protegidos = guardado × 30 ÷ essenciais", str(r.dias_protegidos)),
            )
        ),
    )


@reserva.post(
    "/reserva/simulacao",
    summary="Simular a reserva com Selic, CDI e IPCA do Banco Central (RF14)",
    description="Educativo, sobre classes gerais. Não recomenda produto nem instituição (Res. CVM 19 e 20).",
    responses=respostas(503),
)
def simular_reserva(dados: SimulacaoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> SimulacaoSaida:
    return simulacao(c.reserva.simular(dados.aporte_mensal_centavos, dados.meses, dados.valor_inicial_centavos))


def _suitability(r: ResultadoSuitability) -> SuitabilitySaida:
    return SuitabilitySaida(
        perfil=r.perfil,
        explicacao=r.explicacao,
        motivos=list(r.motivos),
        aviso=r.aviso,
        versao=r.versao,
        respondido_em=r.respondido_em,
    )


@reserva.get("/suitability/perguntas", summary="Questionário educacional de perfil (RF14, Res. CVM 30)")
def listar_perguntas_de_suitability(usuario: UsuarioDep) -> list[PerguntaSuitability]:
    return [
        PerguntaSuitability(
            id=p.id,
            dimensao=p.dimensao,
            enunciado=p.enunciado,
            opcoes=[OpcaoSuitability(id=o.id, texto=o.texto) for o in p.opcoes],
        )
        for p in PERGUNTAS
    ]


@reserva.post("/suitability", summary="Responder ao questionário", responses=_ESCRITA)
def responder_suitability(dados: SuitabilityEntrada, usuario: UsuarioDep, c: ConteinerDep) -> SuitabilitySaida:
    return _suitability(c.suitability.responder(usuario.id, dados.respostas))


@reserva.get("/suitability", summary="Último resultado", responses=respostas(404))
def obter_suitability(usuario: UsuarioDep, c: ConteinerDep) -> SuitabilitySaida:
    return _suitability(c.suitability.ultimo(usuario.id))


# --- Travas ------------------------------------------------------------------


def _trava(t: Trava, c) -> TravaSaida:
    agora = c.relogio.agora()
    return TravaSaida(
        id=t.id,
        tipo=t.tipo,
        resfriamento_horas=t.resfriamento_horas,
        inicio=t.inicio,
        fim=t.fim,
        dia_da_semana=t.dia_da_semana,
        criada_em=t.criada_em,
        situacao=t.situacao(agora),
        desliga_em=t.desliga_em,
        valendo_agora=t.valendo_agora(agora),
    )


@travas.get("/travas", summary="Listar as travas voluntárias (RF11)")
def listar_travas(usuario: UsuarioDep, c: ConteinerDep) -> list[TravaSaida]:
    return [_trava(t, c) for t in c.travas.listar(usuario.id)]


@travas.post(
    "/travas",
    status_code=status.HTTP_201_CREATED,
    summary="Ligar uma trava",
    description=(
        "Vale na hora. É um lembrete firme dentro do PANDORA: não bloqueia o banco nem movimenta dinheiro."
    ),
    responses=respostas(409, 422),
)
def ligar_trava(dados: TravaEntrada, usuario: UsuarioDep, c: ConteinerDep) -> TravaSaida:
    return _trava(c.travas.ligar(usuario.id, **dados.model_dump()), c)


@travas.post(
    "/travas/{trava_id}/desligamento",
    summary="Pedir para desligar: vale depois da espera",
    description=(
        "Na pausa noturna, avisa os contatos de confiança escolhidos para isso (RF16). A trava continua valendo "
        "até o fim da espera."
    ),
    responses=respostas(404),
)
def pedir_desligamento_da_trava(trava_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> TravaSaida:
    trava, avisados = c.travas.pedir_desligamento(usuario.id, trava_id)
    return _trava(trava, c).model_copy(update={"contatos_avisados": avisados})


@travas.delete(
    "/travas/{trava_id}/desligamento", summary="Desistir de desligar", responses=respostas(404)
)
def manter_trava(trava_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> TravaSaida:
    return _trava(c.travas.manter(usuario.id, trava_id), c)


@travas.delete(
    "/travas/{trava_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Apagar uma trava já desligada",
    responses=respostas(404, 409),
)
def apagar_trava(trava_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.travas.apagar(usuario.id, trava_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Regra das 48 horas ------------------------------------------------------


def _cabe(compra: CompraEmEspera, sobra: SobraDoMes | None, impacto: ImpactoDoCredito | None) -> bool | None:
    """Na compra, o preço precisa caber no mês; no crédito, o mês com a parcela nova."""
    if compra.tipo == TipoDeEspera.CREDITO:
        return impacto.cabe_no_mes if impacto else None
    return sobra.cabe(compra.valor_centavos) if sobra else None


def _compra(
    compra: CompraEmEspera, sobra: SobraDoMes | None, impacto: ImpactoDoCredito | None, c
) -> CompraEmEsperaSaida:
    return CompraEmEsperaSaida(
        id=compra.id,
        descricao=compra.descricao,
        valor_centavos=compra.valor_centavos,
        criada_em=compra.criada_em,
        libera_em=compra.libera_em,
        situacao=compra.situacao(c.relogio.agora()),
        decidida_em=compra.decidida_em,
        cabe_no_mes=_cabe(compra, sobra, impacto),
        tipo=compra.tipo,
        parcela_centavos=compra.parcela_centavos,
        meses=compra.meses,
        quita=list(compra.quita),
        impacto=impacto and ImpactoDoCreditoSaida.model_validate(impacto),
    )


def _uma_compra(compra: CompraEmEspera, usuario_id: UUID, c) -> CompraEmEsperaSaida:
    sobra = c.esperas.sobra_do_mes(usuario_id)
    return _compra(compra, sobra, c.esperas.impactos(usuario_id, [compra], sobra).get(compra.id), c)


@travas.get("/compras-em-espera", summary="Compras e ofertas de crédito em espera (RF11)")
def listar_compras_em_espera(usuario: UsuarioDep, c: ConteinerDep) -> ComprasEmEsperaSaida:
    sobra = c.esperas.sobra_do_mes(usuario.id)
    entradas = (
        (
            Entrada("Renda menos gastos essenciais", reais(sobra.folga_centavos)),
            Entrada("Parcelas das dívidas", reais(sobra.parcelas_centavos)),
            Entrada("Metas com prazo, por mês", reais(sobra.metas_centavos)),
            Entrada("Livre no mês = primeiro − os outros dois", reais(sobra.livre_centavos)),
        )
        if sobra
        else (Entrada("Livre no mês", "falta a renda: envie um extrato ou informe no perfil"),)
    )
    itens = c.esperas.listar(usuario.id)
    impactos = c.esperas.impactos(usuario.id, itens, sobra)
    return ComprasEmEsperaSaida(
        itens=[_compra(x, sobra, impactos.get(x.id), c) for x in itens],
        sobra=sobra and SobraDoMesSaida.model_validate(sobra),
        calculo=calculo(entradas),
    )


@travas.post(
    "/compras-em-espera",
    status_code=status.HTTP_201_CREATED,
    summary="Anotar uma compra (48 horas) ou uma oferta de crédito (24 horas) para decidir depois",
    description=(
        "O PANDORA não bloqueia nada: guarda a anotação e conta o tempo. Na oferta de crédito, mostra como a dívida "
        "e as parcelas do mês ficariam."
    ),
    responses=_ESCRITA,
)
def anotar_compra(dados: CompraEmEsperaEntrada, usuario: UsuarioDep, c: ConteinerDep) -> CompraEmEsperaSaida:
    descricao = mascarar(" ".join(dados.descricao.split()))
    if not descricao:
        raise RespostaInvalida("Diga o que você quer comprar ou quem ofereceu o crédito.")
    compra = c.esperas.anotar(
        usuario.id,
        descricao,
        dados.valor_centavos,
        dados.tipo,
        dados.parcela_centavos,
        dados.meses,
        tuple(dados.quita),
    )
    return _uma_compra(compra, usuario.id, c)


@travas.patch(
    "/compras-em-espera/{compra_id}",
    summary="Registrar a decisão sobre uma compra",
    description="Desistir vale a qualquer hora; `comprou` (ou aceitei) só depois do tempo de espera.",
    responses=_ESCRITA | respostas(404, 409),
)
def decidir_compra(
    compra_id: UUID, dados: DecisaoDaCompra, usuario: UsuarioDep, c: ConteinerDep
) -> CompraEmEsperaSaida:
    compra = c.esperas.decidir(usuario.id, compra_id, dados.decisao)
    return _uma_compra(compra, usuario.id, c)


@travas.delete(
    "/compras-em-espera/{compra_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Apagar uma anotação de compra",
    responses=respostas(404),
)
def apagar_compra(compra_id: UUID, usuario: UsuarioDep, c: ConteinerDep) -> Response:
    c.esperas.remover(usuario.id, compra_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
