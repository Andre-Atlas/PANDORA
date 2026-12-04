"""Previsão e orçamento (RF13), apostas (RF04) e lançamentos atípicos (RF11)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from pandora_api.adaptadores.http.dependencias import ConteinerDep, UsuarioDep
from pandora_api.adaptadores.http.esquemas import (
    AntecipacaoSaida,
    AssinaturaSaida,
    AvisoDoRepasseSaida,
    CalendarioEntrada,
    CalendarioSaida,
    ChequeEspecialEntrada,
    ChequeEspecialSaida,
    CofreDoBeneficioSaida,
    ComprasANoiteSaida,
    ComprometidoSaida,
    CompromissoSaida,
    ContaDoExtratoSaida,
    ContaQuePesaSaida,
    ContestacaoDePixSaida,
    CreditoDeBeneficioSaida,
    CustoDoVermelhoSaida,
    DiaDaSemanaSaida,
    DiaDoCalendarioSaida,
    DividaForaDoPlano,
    DividaNaSobra,
    DivisaoSaida,
    EnvelopeSaida,
    FaturaPrevistaSaida,
    FuroDeCaixaSaida,
    Horizonte,
    ImpulsoSaida,
    LancamentoAtipico,
    LancamentoRecorrente,
    MesDaLinhaSaida,
    MesDeApostasSaida,
    MesNoVermelhoSaida,
    MinimoEntrada,
    MinimoSaida,
    MovimentoSaida,
    MudancaDeDataSaida,
    OrcamentoEmEnvelopesSaida,
    PisoDeRendaSaida,
    PixNoCreditoSaida,
    PixParaContestarSaida,
    PontoPrevisao,
    Previsao,
    PrimeiraFaturaSaida,
    ProximoVermelhoSaida,
    RaioXDoChequeSaida,
    RajadaDeComprasSaida,
    ReferenciaDoRepasse,
    ResumoApostas,
    ResumoDoCalendarioSaida,
    ResumoSemanalSaida,
    SaidaVigiadaSaida,
    SaldoDoDiaSaida,
    SemanaDeComprasSaida,
    SituacaoDoCalendarioSaida,
    SituacaoDoRepasse,
    TaxaDoChequeSaida,
)
from pandora_api.adaptadores.http.problemas import respostas
from pandora_api.adaptadores.http.rotas.comum import calculo, transacao
from pandora_api.dominio.apostas import AVISO_PROIBICAO
from pandora_api.dominio.calendario import Calendario
from pandora_api.dominio.cheque_especial import RaioXDoCheque
from pandora_api.dominio.cofre import HORAS_DE_VIGIA, LIMITE_CENTAVOS
from pandora_api.dominio.divida import ORIENTACAO_INFORMAL, TETO_MENSAL_CHEQUE_ESPECIAL, Modalidade
from pandora_api.dominio.envelopes import NOMES_DOS_ENVELOPES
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
        faturas=[
            FaturaPrevistaSaida(
                cartao_id=f.cartao_id,
                apelido=f.apelido,
                fechamento=f.fechamento,
                vencimento=f.vencimento,
                lancado_centavos=f.lancado_centavos,
                estimado_centavos=f.estimado_centavos,
                valor_centavos=f.valor_centavos,
            )
            for f in p.faturas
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


@previsao.get("/orcamento/fatura", summary="Assinaturas, parcelas à frente e divisão da renda (RF06, RF13)")
def obter_primeira_fatura(usuario: UsuarioDep, c: ConteinerDep) -> PrimeiraFaturaSaida:
    f = c.diagnostico.primeira_fatura(usuario.id)
    return PrimeiraFaturaSaida(
        renda_centavos=f.renda_centavos,
        assinaturas=[AssinaturaSaida.model_validate(a) for a in f.assinaturas],
        linha=[MesDaLinhaSaida.model_validate(m) for m in f.linha],
        divisao=f.divisao and DivisaoSaida.model_validate(f.divisao),
        pix_no_credito=f.pix_no_credito and PixNoCreditoSaida.model_validate(f.pix_no_credito),
        calculo=calculo(f.entradas),
    )


@previsao.post(
    "/cartao/minimo",
    summary="O que acontece pagando só o mínimo da fatura (RF06)",
    description="Usa a taxa média do rotativo no Banco Central. Nada é guardado. IOF e multa ficam de fora.",
    responses=respostas(422, 503),
)
def simular_pagamento_minimo(entrada: MinimoEntrada, usuario: UsuarioDep, c: ConteinerDep) -> MinimoSaida:
    s = c.diagnostico.pagando_o_minimo(entrada.fatura_centavos, entrada.minimo_centavos)
    campos = {nome: getattr(s, nome) for nome in MinimoSaida.model_fields if nome != "calculo"}
    return MinimoSaida(**campos, calculo=calculo(s.entradas))


@previsao.get(
    "/orcamento/envelopes",
    summary="Quanto separar para viver e o que pagar com o que sobra (RF02, RF06)",
    description="Os valores informados entram pelo perfil (`envelopes`). Empréstimo informal fica fora do plano.",
)
def obter_envelopes(usuario: UsuarioDep, c: ConteinerDep) -> OrcamentoEmEnvelopesSaida:
    r = c.diagnostico.envelopes(usuario.id)
    dividas = {a.divida.id: a.divida for a in r.dividas}
    ordem = r.plano.ordem if r.plano else ()
    return OrcamentoEmEnvelopesSaida(
        meses=list(r.orcamento.meses),
        renda_centavos=r.orcamento.renda_centavos,
        envelopes=[
            EnvelopeSaida(
                envelope=e.envelope,
                nome=NOMES_DOS_ENVELOPES[e.envelope],
                valor_centavos=e.valor_centavos,
                no_extrato_centavos=e.no_extrato_centavos,
                informado_centavos=e.informado_centavos,
            )
            for e in r.envelopes
        ],
        essenciais_centavos=r.orcamento.minimo_existencial_centavos,
        nao_distribuido_centavos=r.nao_distribuido_centavos,
        sobra_centavos=r.orcamento.folga_centavos,
        dividas=[
            DividaNaSobra(
                divida_id=i.divida_id,
                credor=dividas[i.divida_id].credor,
                modalidade=dividas[i.divida_id].modalidade,
                pagar_centavos=i.pagamento_primeiro_mes_centavos,
                motivo=i.motivo,
            )
            for i in ordem
        ],
        fora_do_plano=[
            DividaForaDoPlano(
                divida_id=d.id,
                credor=d.credor,
                pago_hoje_centavos=d.parcela_mensal_centavos,
                orientacao=ORIENTACAO_INFORMAL,
            )
            for d in dividas.values()
            if d.modalidade == Modalidade.INFORMAL and d.saldo_centavos > 0
        ],
        alertas=list(r.plano.alertas) if r.plano else [],
        calculo=calculo(r.plano.entradas if r.plano else r.orcamento.entradas),
    )


@previsao.get(
    "/resumo-semanal",
    summary="Os últimos 7 dias numa mensagem só",
    description="Sem lançamento na semana, o texto diz a data do último que o app tem.",
)
def obter_resumo_semanal(
    usuario: UsuarioDep,
    c: ConteinerDep,
    ate: Annotated[
        date | None, Query(ge=date(2000, 1, 1), le=date(2100, 1, 1), description="Último dia. Padrão: hoje.")
    ] = None,
) -> ResumoSemanalSaida:
    r = c.diagnostico.resumo_semanal(usuario.id, ate)
    return ResumoSemanalSaida(
        desde=r.desde,
        ate=r.ate,
        lancamentos=r.lancamentos,
        entrou_centavos=r.entrou_centavos,
        gasto_centavos=r.gasto_centavos,
        essencial_centavos=r.essencial_centavos,
        apostas=r.apostas,
        apostas_centavos=r.apostas_centavos,
        maior_categoria=r.maior_categoria,
        maior_categoria_centavos=r.maior_categoria_centavos,
        ultimo_lancamento=r.ultimo_lancamento,
        texto=r.texto,
        calculo=calculo(r.entradas),
    )


@previsao.post(
    "/cheque-especial",
    summary="Raio-X do cheque especial: o saldo de cada dia sem o limite e quanto o vermelho custa (RF02, RF10)",
    description=(
        "Só calcula: nada é guardado. É POST para o saldo não ficar no endereço do pedido. Sem saldo informado e "
        "com uma conta só, vale o saldo do perfil; senão, a resposta traz as contas e `analise` nula."
    ),
)
def analisar_cheque_especial(
    pedido: ChequeEspecialEntrada, usuario: UsuarioDep, c: ConteinerDep
) -> ChequeEspecialSaida:
    r = c.diagnostico.cheque_especial(usuario.id, pedido.conta_id, pedido.saldo_centavos, pedido.meses)
    return ChequeEspecialSaida(
        contas=[ContaDoExtratoSaida.model_validate(x) for x in r.contas],
        conta_id=r.conta_id,
        saldo_do_perfil=r.saldo_do_perfil,
        analise=r.analise and _raio_x_do_cheque(r.analise),
    )


@previsao.post(
    "/cheque-especial/calendario",
    summary="Plano de Saída do Vermelho: o saldo previsto dia a dia e o que adiar (RF13)",
    description=(
        "Só calcula: nada é guardado. É POST para o saldo não ficar no endereço do pedido. Sem saldo informado, "
        "vale o do perfil quando todas as contas entram; sem nenhum, a resposta traz as contas e `calendario` nulo."
    ),
)
def montar_calendario_do_vermelho(
    pedido: CalendarioEntrada, usuario: UsuarioDep, c: ConteinerDep
) -> SituacaoDoCalendarioSaida:
    r = c.diagnostico.calendario(usuario.id, pedido.contas, pedido.saldo_centavos)
    return SituacaoDoCalendarioSaida(
        contas=[ContaDoExtratoSaida.model_validate(x) for x in r.contas],
        saldo_do_perfil=r.saldo_do_perfil,
        calendario=r.calendario and _calendario(r.calendario),
    )


def _calendario(k: Calendario) -> CalendarioSaida:
    return CalendarioSaida(
        dias=[
            DiaDoCalendarioSaida(
                data=d.data,
                saldo_centavos=d.saldo_centavos,
                movimentos=[MovimentoSaida.model_validate(m) for m in d.movimentos],
            )
            for d in k.dias
        ],
        saldo_inicial_centavos=k.saldo_inicial_centavos,
        situacao=ResumoDoCalendarioSaida.model_validate(k.situacao),
        pior_saldo_centavos=k.pior_saldo_centavos,
        volta_ao_azul=k.volta_ao_azul,
        proximo_vermelho=k.proximo_vermelho and ProximoVermelhoSaida.model_validate(k.proximo_vermelho),
        mudancas=[MudancaDeDataSaida.model_validate(m) for m in k.mudancas],
        com_as_mudancas=k.com_as_mudancas and ResumoDoCalendarioSaida.model_validate(k.com_as_mudancas),
        antecipacao=k.antecipacao and AntecipacaoSaida.model_validate(k.antecipacao),
        taxa=k.taxa and TaxaDoChequeSaida.model_validate(k.taxa),
        contas=list(k.contas),
        observacoes=list(k.observacoes),
        calculo=calculo(k.entradas),
    )


def _raio_x_do_cheque(a: RaioXDoCheque) -> RaioXDoChequeSaida:
    return RaioXDoChequeSaida(
        desde=a.desde,
        ate=a.ate,
        dias=[SaldoDoDiaSaida.model_validate(d) for d in a.dias],
        meses=[MesNoVermelhoSaida.model_validate(m) for m in a.meses],
        mes_de_referencia=a.mes_de_referencia and MesNoVermelhoSaida.model_validate(a.mes_de_referencia),
        dias_no_vermelho=a.dias_no_vermelho,
        taxa=a.taxa and TaxaDoChequeSaida.model_validate(a.taxa),
        media_bcb=a.media_bcb and TaxaDoChequeSaida.model_validate(a.media_bcb),
        custo=a.custo and CustoDoVermelhoSaida.model_validate(a.custo),
        custo_na_media_por_ano_centavos=a.custo_na_media_por_ano_centavos,
        teto_mensal_percentual=TETO_MENSAL_CHEQUE_ESPECIAL,
        acima_do_teto=a.acima_do_teto,
        cobrado_no_extrato_centavos=a.cobrado_no_extrato_centavos,
        volta_ao_azul_dia=a.volta_ao_azul_dia,
        volta_ao_vermelho_dia=a.volta_ao_vermelho_dia,
        observacoes=list(a.observacoes),
        calculo=calculo(a.entradas),
    )


@protecao.get(
    "/impulso",
    summary="Compras não essenciais das 22h à 1h, rajadas no mesmo dia e o resumo da semana (RF11)",
    description=(
        "Insumos do MEI e gastos essenciais não contam. Compra sem hora no extrato não entra na noite, "
        "mas entra nas rajadas, que só olham o dia."
    ),
)
def obter_impulso(usuario: UsuarioDep, c: ConteinerDep) -> ImpulsoSaida:
    r = c.diagnostico.impulso(usuario.id)
    return ImpulsoSaida(
        noite=r.noite and ComprasANoiteSaida.model_validate(r.noite),
        semana=r.semana and SemanaDeComprasSaida.model_validate(r.semana),
        rajadas=[RajadaDeComprasSaida.model_validate(x) for x in r.rajadas],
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
        versao_modelo=r.versao_modelo,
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
    description=(
        "Compara cada saída recente com o próprio histórico. Com 30 saídas anteriores ou mais, usa a Isolation "
        "Forest; com menos, só aponta saída muito acima do que a pessoa costuma mandar para o mesmo destino."
    ),
)
def listar_atipicos(
    usuario: UsuarioDep, c: ConteinerDep, dias: Annotated[int, Query(ge=1, le=90)] = 30
) -> list[LancamentoAtipico]:
    return [
        LancamentoAtipico(
            transacao=transacao(t),
            pontuacao=a.pontuacao,
            motivos=list(a.motivos),
            versao_modelo=a.versao_modelo,
        )
        for t, a in c.diagnostico.atipicas(usuario.id, dias)
    ]
