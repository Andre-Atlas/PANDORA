"""Previsão e orçamento (RF13), apostas (RF04) e lançamentos atípicos (RF11)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep
from pandora_api.adaptadores.http.esquemas import (
    AvisoDoRepasseSaida,
    CofreDoBeneficioSaida,
    ComprasANoiteSaida,
    ComprometidoSaida,
    CompromissoSaida,
    ContaQuePesaSaida,
    ContestacaoDePixSaida,
    CreditoDeBeneficioSaida,
    DiaDaSemanaSaida,
    FuroDeCaixaSaida,
    Horizonte,
    ImpulsoSaida,
    LancamentoAtipico,
    LancamentoRecorrente,
    MesDeApostasSaida,
    PisoDeRendaSaida,
    PixParaContestarSaida,
    PontoPrevisao,
    Previsao,
    ReferenciaDoRepasse,
    ResumoApostas,
    SaidaVigiadaSaida,
    SemanaDeComprasSaida,
    SituacaoDoRepasse,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo, transacao
from pandora_api.dominio.apostas import AVISO_PROIBICAO
from pandora_api.dominio.cofre import HORAS_DE_VIGIA, LIMITE_CENTAVOS
from pandora_api.dominio.med import PRAZO_DO_MED_DIAS
from pandora_api.dominio.travas import SituacaoTrava, TipoTrava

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
    saldo_centavos: Annotated[
        int | None,
        Query(
            ge=-100_000_000_000,
            le=100_000_000_000,
            description="Saldo na data de partida. Sem ele, vale o saldo do perfil quando a partida é hoje.",
        ),
    ] = None,
) -> Previsao:
    p = c.diagnostico.previsao(usuario.id, horizonte.value, a_partir_de, saldo_centavos)
    hoje = c.diagnostico.hoje()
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
        furo=p.furo
        and FuroDeCaixaSaida(
            data=p.furo.data,
            falta_centavos=p.furo.falta_centavos,
            dias_de_antecedencia=(p.furo.data - hoje).days,
            causas=[
                ContaQuePesaSaida(descricao=x.descricao, valor_centavos=x.valor_centavos, data=x.data)
                for x in p.furo.causas
            ],
        ),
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


@previsao.get(
    "/orcamento/parcelas", summary="Quanto de um mês que vem já está comprometido com parcelas (RF13)"
)
def obter_parcelas(
    usuario: UsuarioDep,
    c: ConteinerDep,
    mes: Annotated[
        str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Padrão: o mês que vem.")
    ] = None,
) -> ComprometidoSaida:
    r = c.diagnostico.parcelas_comprometidas(usuario.id, mes)
    return ComprometidoSaida(
        mes=r.mes,
        total_centavos=r.total_centavos,
        piso_centavos=r.piso_centavos,
        percentual_do_piso=r.percentual_do_piso,
        itens=[CompromissoSaida.model_validate(i) for i in r.itens],
        calculo=calculo(r.entradas),
    )


@protecao.get(
    "/impulso",
    summary="Compras não essenciais das 22h à 1h e o resumo da semana (RF11)",
    description="Insumos do MEI e gastos essenciais não contam. Compra sem hora no extrato não entra na noite.",
)
def obter_impulso(usuario: UsuarioDep, c: ConteinerDep) -> ImpulsoSaida:
    r = c.diagnostico.impulso(usuario.id)
    return ImpulsoSaida(
        noite=r.noite and ComprasANoiteSaida.model_validate(r.noite),
        semana=r.semana and SemanaDeComprasSaida.model_validate(r.semana),
        calculo=calculo(r.entradas),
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


@protecao.get(
    "/protecao/med",
    summary="Dados dos Pix recentes para pedir a devolução (MED, RF08)",
    description=(
        "Os Pix enviados que ainda estão no prazo, tirados dos extratos, para a pessoa copiar no pedido ao banco. "
        "O PANDORA não envia o pedido. Pede consentimento para `diagnostico_financeiro`."
    ),
    responses=respostas(403),
)
def dados_do_med(usuario: UsuarioDep, c: ConteinerDep) -> ContestacaoDePixSaida:
    pix = c.contestacao.pix_no_prazo(usuario.id)
    return ContestacaoDePixSaida(
        prazo_dias=PRAZO_DO_MED_DIAS, pix=[PixParaContestarSaida.model_validate(p) for p in pix]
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
        dias_da_semana=[DiaDaSemanaSaida.model_validate(d) for d in r.dias_da_semana],
        depois_da_proibicao=r.depois_da_proibicao,
        depois_da_proibicao_centavos=r.depois_da_proibicao_centavos,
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
    "/apostas/repasse",
    summary="Aviso de quando o dinheiro entra: o que separar antes (RF11)",
    description=(
        "Há aviso quando entrou dinheiro hoje ou ontem e a pessoa costuma apostar logo depois de receber, "
        "ou quando ela pediu o aviso. A comparação usa só os números dela."
    ),
)
def obter_aviso_do_repasse(usuario: UsuarioDep, c: ConteinerDep) -> SituacaoDoRepasse:
    a = c.diagnostico.aviso_do_repasse(usuario.id, c.travas.listar(usuario.id))
    if a is None:
        return SituacaoDoRepasse(aviso=None)
    ref = a.referencia
    return SituacaoDoRepasse(
        aviso=AvisoDoRepasseSaida(
            data_da_entrada=a.data_da_entrada,
            entrada_centavos=a.entrada_centavos,
            entradas_comparadas=a.entradas_comparadas,
            apostado_apos_centavos=a.apostado_apos_centavos,
            referencia=ref
            and ReferenciaDoRepasse(
                tipo=ref.tipo, valor_centavos=ref.valor_centavos, credor=ref.credor, categoria=ref.categoria
            ),
            proporcao_pct=a.proporcao_pct,
            separar_centavos=a.separar_centavos,
            pausa_noturna_ativa=a.pausa_noturna_ativa,
            calculo=calculo(a.entradas),
        )
    )


@protecao.get(
    "/protecao/beneficio",
    summary="O que saiu da conta logo depois de o benefício cair (RF11)",
    description=(
        "Olha os lançamentos enviados ou conectados: o PANDORA não vê a conta ao vivo nem bloqueia saída. "
        "`ligado` diz se a pessoa pediu o aviso; ligar e desligar é pela trava `cofre_do_beneficio`."
    ),
)
def cofre_do_beneficio(usuario: UsuarioDep, c: ConteinerDep) -> CofreDoBeneficioSaida:
    agora = c.relogio.agora()
    ligado = any(
        t.tipo == TipoTrava.COFRE_DO_BENEFICIO and t.situacao(agora) != SituacaoTrava.DESLIGADA
        for t in c.travas.listar(usuario.id)
    )
    return CofreDoBeneficioSaida(
        ligado=ligado,
        limite_centavos=LIMITE_CENTAVOS,
        horas=HORAS_DE_VIGIA,
        creditos=[
            CreditoDeBeneficioSaida(
                data_hora=x.data_hora,
                descricao=x.descricao,
                valor_centavos=x.valor_centavos,
                saiu_centavos=x.saiu_centavos,
                saidas=[SaidaVigiadaSaida.model_validate(s) for s in x.saidas],
                calculo=calculo(x.entradas),
            )
            for x in c.diagnostico.cofre_do_beneficio(usuario.id)
        ],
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
