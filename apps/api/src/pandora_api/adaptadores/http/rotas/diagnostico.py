"""Previsão e orçamento (RF13), apostas (RF04) e lançamentos atípicos (RF11)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep
from pandora_api.adaptadores.http.esquemas import (
    Horizonte,
    LancamentoAtipico,
    LancamentoRecorrente,
    MesDeApostasSaida,
    PisoDeRendaSaida,
    PontoPrevisao,
    Previsao,
    ResumoApostas,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo, transacao
from pandora_api.dominio.apostas import AVISO_PROIBICAO

previsao = APIRouter(tags=["previsao"], responses=respostas(401, 409))
protecao = APIRouter(tags=["protecao"], responses=respostas(401))

TRANSACOES_NA_RESPOSTA = 100


@previsao.get("/previsao", summary="Previsão de caixa para 30, 60 ou 90 dias (RF13)")
def obter_previsao(
    usuario: UsuarioDep,
    c: ConteinerDep,
    horizonte: Annotated[Horizonte, Query(description="Dias à frente: 30, 60 ou 90.")] = Horizonte.DIAS_30,
    a_partir_de: Annotated[
        date | None,
        Query(
            ge=date(2000, 1, 1),
            le=date(2100, 1, 1),
            description="Padrão: hoje. Só entram os lançamentos anteriores a esta data.",
        ),
    ] = None,
) -> Previsao:
    p = c.diagnostico.previsao(usuario.id, horizonte.value, a_partir_de)
    return Previsao(
        horizonte_dias=horizonte,
        pontos=[
            PontoPrevisao(
                data=d.data,
                entradas_centavos=d.entradas_centavos,
                saidas_centavos=d.saidas_centavos,
                saldo_previsto_centavos=d.saldo_centavos,
                faixa_inferior_centavos=d.inferior_centavos,
                faixa_superior_centavos=d.superior_centavos,
            )
            for d in p.dias
        ],
        saldo_inicial_centavos=p.saldo_inicial_centavos,
        saldo_informado=p.saldo_informado,
        probabilidade_furo=p.probabilidade_de_furo,
        dia_do_furo=p.dia_do_furo,
        alerta_furo=p.alerta,
        recorrentes=[
            LancamentoRecorrente(
                descricao=r.descricao,
                valor_centavos=r.valor_centavos,
                intervalo=r.intervalo,
                proximas=list(r.proximas),
            )
            for r in p.recorrentes
        ],
        observacoes=list(p.observacoes),
        calculo=calculo(p.entradas),
    )


@previsao.get("/orcamento/piso", summary="Orçamento pelo piso de renda, para renda que varia (RF13)")
def obter_piso_de_renda(usuario: UsuarioDep, c: ConteinerDep) -> PisoDeRendaSaida:
    p = c.diagnostico.piso_de_renda(usuario.id)
    return PisoDeRendaSaida(
        meses=list(p.meses),
        piso_centavos=p.piso_centavos,
        tipica_centavos=p.tipica_centavos,
        essencial_centavos=p.essencial_centavos,
        disponivel_no_piso_centavos=p.disponivel_no_piso_centavos,
        sobra_dos_meses_bons_centavos=p.sobra_dos_meses_bons_centavos,
        calculo=calculo(p.entradas),
    )


@protecao.get("/apostas", summary="Apostas nos lançamentos: perda líquida e horários (RF04)")
def obter_apostas(
    usuario: UsuarioDep,
    c: ConteinerDep,
    meses: Annotated[int, Query(ge=1, le=12, description="Quantos meses, contando o atual.")] = 3,
) -> ResumoApostas:
    r = c.diagnostico.apostas(usuario.id, meses)
    return ResumoApostas(
        desde=r.desde,
        ate=r.ate,
        quantidade=r.quantidade,
        apostado_centavos=r.apostado_centavos,
        premios_centavos=r.premios_centavos,
        perda_liquida_centavos=r.perda_liquida_centavos,
        renda_centavos=r.renda_centavos,
        percentual_da_renda=r.percentual_da_renda,
        com_horario=r.com_horario,
        noturnas=r.noturnas,
        noturnas_centavos=r.noturnas_centavos,
        apos_receber=r.apos_receber,
        apos_receber_centavos=r.apos_receber_centavos,
        dias_desde_a_ultima=r.dias_desde_a_ultima,
        meses=[
            MesDeApostasSaida(
                mes=m.mes,
                apostado_centavos=m.apostado_centavos,
                premios_centavos=m.premios_centavos,
                perda_centavos=m.perda_centavos,
            )
            for m in r.meses
        ],
        operadoras=list(r.operadoras),
        transacoes=[transacao(t) for t in r.transacoes[:TRANSACOES_NA_RESPOSTA]],
        aviso_legal=AVISO_PROIBICAO,
        calculo=calculo(r.entradas),
    )


@protecao.get(
    "/atipicos",
    summary="Saídas fora do seu padrão: impulso e possível golpe (RF11)",
    description="Compara cada saída recente com o próprio histórico. Precisa de pelo menos 30 saídas anteriores.",
)
def listar_atipicos(
    usuario: UsuarioDep, c: ConteinerDep, dias: Annotated[int, Query(ge=1, le=90)] = 30
) -> list[LancamentoAtipico]:
    return [
        LancamentoAtipico(transacao=transacao(t), pontuacao=a.pontuacao, motivos=list(a.motivos))
        for t, a in c.diagnostico.atipicas(usuario.id, dias)
    ]
