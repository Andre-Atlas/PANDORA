"""Troca de dívida cara por um empréstimo mais barato (RF06, RNF03): a conta, mês a mês, antes de assinar.

Compara o que a pessoa paga hoje com um empréstimo novo na Tabela Price, mostra o que acontece no mesmo
prazo, a portabilidade como outra saída e o que acontece se o cheque especial voltar a ser usado. A taxa
nova é a que a pessoa informa ou a do consignado que ela já tem. Nada é contratado nem gravado.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais, taxa
from pandora_api.dominio.divida import DividaAnalisada, Modalidade
from pandora_api.dominio.erros import DadosInsuficientes, RespostaInvalida
from pandora_api.dominio.financeiro import parcela_price, tabela_price

PRAZO_PADRAO = 36
LIMITE_NOVO_PADRAO = 50_000
MESES_NO_MAXIMO = 360
_CEM = Decimal(100)
CONSIGNADOS = frozenset({Modalidade.CONSIGNADO, Modalidade.CONSIGNADO_INSS})
FICAM_DE_FORA = CONSIGNADOS | {Modalidade.INFORMAL, Modalidade.SERVICO_ESSENCIAL, Modalidade.FINANCIAMENTO_IMOVEL}
"""Não entram numa troca por empréstimo: já são baratas, têm regra própria ou não são dívida de banco."""


@dataclass(frozen=True)
class PedidoDeTroca:
    divida_ids: tuple[UUID, ...] | None = None
    """`None`: todas as que custam mais que o empréstimo novo."""
    juros_mensal: Decimal | None = None
    """Taxa oferecida, em % ao mês. `None`: a do consignado que a pessoa já tem."""
    prazo_meses: int = PRAZO_PADRAO
    margem_livre_centavos: int | None = None
    limite_novo_centavos: int = LIMITE_NOVO_PADRAO
    juros_portabilidade_mensal: Decimal | None = None


@dataclass(frozen=True)
class DividaDaTroca:
    divida_id: UUID
    credor: str
    modalidade: Modalidade
    saldo_centavos: int
    juros_mensal_percentual: Decimal
    mensal_centavos: int
    so_juros: bool
    """Sem parcela: o que se paga por mês é só juro e o saldo não cai."""
    meses_restantes: int | None
    """`None` quando, no ritmo de hoje, não acaba."""
    taxa_estimada: bool


@dataclass(frozen=True)
class NoPrazo:
    """O que acontece com as dívidas de hoje no mesmo prazo do empréstimo novo."""

    pago_centavos: int
    juros_centavos: int
    ainda_deve_centavos: int


@dataclass(frozen=True)
class EmprestimoNovo:
    valor_centavos: int
    juros_mensal_percentual: Decimal
    taxa_informada: bool
    meses: int
    parcela_centavos: int
    juros_centavos: int
    total_centavos: int


@dataclass(frozen=True)
class PagandoOMesmo:
    meses: int
    juros_centavos: int


@dataclass(frozen=True)
class Portabilidade:
    divida_id: UUID
    credor: str
    parcela_atual_centavos: int
    parcela_nova_centavos: int
    meses: int
    juros_atuais_centavos: int
    juros_novos_centavos: int


@dataclass(frozen=True)
class SeOLimiteVoltar:
    """O que acontece se o cheque especial quitado voltar a ser usado até o mesmo saldo."""

    limite_novo_centavos: int
    mensal_centavos: int
    divida_total_centavos: int


@dataclass(frozen=True)
class Troca:
    dividas: tuple[DividaDaTroca, ...]
    mensal_hoje_centavos: int
    acaba_em_meses: int | None
    no_prazo: NoPrazo
    novo: EmprestimoNovo
    diferenca_mensal_centavos: int
    """Positiva quando o mês fica mais leve."""
    cabe_na_margem: bool | None
    pagando_o_mesmo: PagandoOMesmo | None
    portabilidades: tuple[Portabilidade, ...]
    se_o_limite_voltar: SeOLimiteVoltar | None
    avisos: tuple[str, ...]
    entradas: tuple[Entrada, ...]


@dataclass(frozen=True)
class _Corrida:
    meses: int | None
    pago: int
    juros: int
    saldo: int


def _correr(saldo: int, taxa_mensal: Decimal, pagamento: int | None, ate: int, ultima: int | None = None) -> _Corrida:
    """Mês a mês. Sem `pagamento`, paga só os juros. Na parcela de número `ultima`, quita o que faltar."""
    pago = juros_total = 0
    for mes in range(1, ate + 1):
        juros = arredondar_centavos(Decimal(saldo) * taxa_mensal)
        saldo += juros
        juros_total += juros
        quanto = juros if pagamento is None else saldo if mes == ultima else min(saldo, pagamento)
        saldo -= quanto
        pago += quanto
        if saldo <= 0:
            return _Corrida(mes, pago, juros_total, 0)
    return _Corrida(None, pago, juros_total, saldo)


def _analisar_divida(a: DividaAnalisada) -> DividaDaTroca:
    d, taxa_mensal = a.divida, a.taxa_mensal
    juros_do_mes = arredondar_centavos(Decimal(d.saldo_centavos) * taxa_mensal)
    parcela = d.parcela_mensal_centavos
    so_juros = d.modalidade == Modalidade.CHEQUE_ESPECIAL or not parcela
    if so_juros:
        mensal, meses = juros_do_mes, None
    else:
        mensal = parcela
        meses = d.parcelas_restantes or _correr(d.saldo_centavos, taxa_mensal, parcela, MESES_NO_MAXIMO).meses
    return DividaDaTroca(
        d.id,
        d.credor,
        d.modalidade,
        d.saldo_centavos,
        (taxa_mensal * _CEM).quantize(Decimal("0.01")),
        mensal,
        so_juros,
        meses,
        d.cet_anual is None and a.media_bcb_anual is not None,
    )


def simular_troca(dividas: Sequence[DividaAnalisada], pedido: PedidoDeTroca) -> Troca:
    abertas = {a.divida.id: a for a in dividas if a.divida.saldo_centavos > 0}
    taxa_nova, informada = pedido.juros_mensal, pedido.juros_mensal is not None
    if taxa_nova is None:
        consignados = [
            (a.taxa_mensal, a) for a in abertas.values() if a.divida.modalidade in CONSIGNADOS and a.taxa_mensal > 0
        ]
        if not consignados:
            raise DadosInsuficientes("Informe os juros ao mês que o banco ofereceu no empréstimo novo.")
        taxa_nova = (min(c[0] for c in consignados) * _CEM).quantize(Decimal("0.01"))
    fracao = taxa_nova / _CEM

    if pedido.divida_ids is None:
        escolhidas = [
            a for a in abertas.values() if a.divida.modalidade not in FICAM_DE_FORA and a.taxa_mensal > fracao
        ]
        if not escolhidas:
            raise DadosInsuficientes(
                f"Não achei dívida com juros acima de {taxa(taxa_nova, 'a.m.')}: a troca não ajudaria. "
                "Confira as taxas cadastradas."
            )
    else:
        faltam = [i for i in pedido.divida_ids if i not in abertas]
        if faltam or not pedido.divida_ids:
            raise RespostaInvalida("Escolha dívidas com saldo que estejam no seu mapa.")
        escolhidas = [abertas[i] for i in dict.fromkeys(pedido.divida_ids)]
        if any(a.divida.modalidade == Modalidade.INFORMAL for a in escolhidas):
            raise RespostaInvalida("Empréstimo informal fica fora da troca: procure a Defensoria Pública antes.")
    escolhidas.sort(key=lambda a: (-a.taxa_mensal, a.divida.credor, str(a.divida.id)))

    itens = tuple(map(_analisar_divida, escolhidas))
    prazo = pedido.prazo_meses
    valor = sum(i.saldo_centavos for i in itens)
    mensal_hoje = sum(i.mensal_centavos for i in itens)

    corridas = [
        _correr(
            a.divida.saldo_centavos,
            a.taxa_mensal,
            None if i.so_juros else i.mensal_centavos,
            prazo,
            None if i.so_juros else a.divida.parcelas_restantes,
        )
        for a, i in zip(escolhidas, itens, strict=True)
    ]
    no_prazo = NoPrazo(sum(c.pago for c in corridas), sum(c.juros for c in corridas), sum(c.saldo for c in corridas))
    acaba_em = None if any(i.meses_restantes is None for i in itens) else max(i.meses_restantes for i in itens)

    tabela = tabela_price(valor, fracao, prazo)
    juros_novo = sum(p.juros for p in tabela)
    novo = EmprestimoNovo(
        valor, taxa_nova, informada, prazo, parcela_price(valor, fracao, prazo), juros_novo, valor + juros_novo
    )

    mesmo = None
    if mensal_hoje > novo.parcela_centavos:
        corrida = _correr(valor, fracao, mensal_hoje, MESES_NO_MAXIMO)
        if corrida.meses is not None:
            mesmo = PagandoOMesmo(corrida.meses, corrida.juros)

    portabilidades = _portabilidades(escolhidas, itens, pedido.juros_portabilidade_mensal)
    cheques = [(a, i) for a, i in zip(escolhidas, itens, strict=True) if i.modalidade == Modalidade.CHEQUE_ESPECIAL]
    voltar = None
    if cheques:
        do_cheque = sum(i.saldo_centavos for _, i in cheques)
        voltar = SeOLimiteVoltar(
            pedido.limite_novo_centavos,
            novo.parcela_centavos + sum(i.mensal_centavos for _, i in cheques),
            valor + do_cheque,
        )

    cabe = None if pedido.margem_livre_centavos is None else novo.parcela_centavos <= pedido.margem_livre_centavos
    diferenca = mensal_hoje - novo.parcela_centavos

    entradas = [
        *(
            Entrada(
                f"{i.credor}: {reais(i.saldo_centavos)} a {taxa(i.juros_mensal_percentual, 'a.m.')}",
                f"{reais(i.mensal_centavos)} por mês" + (" (só juros)" if i.so_juros else ""),
            )
            for i in itens
        ),
        Entrada("Valor do empréstimo novo = soma dos saldos", reais(valor)),
        Entrada(f"Parcela na Tabela Price, {prazo} meses a {taxa(taxa_nova, 'a.m.')}", reais(novo.parcela_centavos)),
        Entrada("Diferença por mês = hoje − parcela nova", reais(diferenca)),
    ]
    return Troca(
        itens,
        mensal_hoje,
        acaba_em,
        no_prazo,
        novo,
        diferenca,
        cabe,
        mesmo,
        portabilidades,
        voltar,
        _avisos(itens, novo, diferenca, cabe, pedido, portabilidades),
        tuple(entradas),
    )


def _portabilidades(
    escolhidas: Sequence[DividaAnalisada], itens: Sequence[DividaDaTroca], juros_mensal: Decimal | None
) -> tuple[Portabilidade, ...]:
    """Mesma modalidade: o valor e o prazo não passam do que falta (Res. CMN 5.057/2022, art. 6º)."""
    if juros_mensal is None:
        return ()
    resultado = []
    for a, i in zip(escolhidas, itens, strict=True):
        if i.so_juros or i.meses_restantes is None:
            continue
        fracao = juros_mensal / _CEM
        parcela = parcela_price(i.saldo_centavos, fracao, i.meses_restantes)
        atual = _correr(
            i.saldo_centavos, a.taxa_mensal, i.mensal_centavos, MESES_NO_MAXIMO, a.divida.parcelas_restantes
        )
        novos = sum(p.juros for p in tabela_price(i.saldo_centavos, fracao, i.meses_restantes))
        resultado.append(
            Portabilidade(i.divida_id, i.credor, i.mensal_centavos, parcela, i.meses_restantes, atual.juros, novos)
        )
    return tuple(resultado)


def _avisos(
    itens: Sequence[DividaDaTroca],
    novo: EmprestimoNovo,
    diferenca: int,
    cabe: bool | None,
    pedido: PedidoDeTroca,
    portabilidades: Sequence[Portabilidade],
) -> tuple[str, ...]:
    avisos = []
    for i in itens:
        if i.juros_mensal_percentual <= novo.juros_mensal_percentual:
            avisos.append(
                f"Trocar a dívida com {i.credor} não ajuda: ela custa {taxa(i.juros_mensal_percentual, 'a.m.')}, "
                f"e o empréstimo novo, {taxa(novo.juros_mensal_percentual, 'a.m.')}."
            )
    if cabe is False:
        avisos.append(
            f"A parcela nova ({reais(novo.parcela_centavos)}) passa da margem livre que você informou "
            f"({reais(pedido.margem_livre_centavos)})."
        )
    if diferenca < 0:
        avisos.append(f"A parcela nova é {reais(-diferenca)} maior do que o que você paga hoje nessas dívidas.")
    for i in itens:
        if i.meses_restantes is not None and i.meses_restantes < novo.meses:
            avisos.append(
                f"O prazo estica: a dívida com {i.credor} acabaria em {i.meses_restantes} meses, "
                f"e o empréstimo novo vai até {novo.meses}."
            )
    for p in portabilidades:
        # A parcela pode cair e a conta ficar mais cara: o que vale são os juros.
        if p.juros_novos_centavos >= p.juros_atuais_centavos:
            avisos.append(f"Na taxa informada, a portabilidade da dívida com {p.credor} não reduz os juros.")
    if any(i.taxa_estimada for i in itens):
        avisos.append("Há dívida sem taxa informada: a conta usou a média do Banco Central.")
    if not novo.taxa_informada:
        avisos.append(
            "Usei a taxa do consignado que você já tem. A proposta nova pode vir com outra: informe os juros dela."
        )
    avisos.append(
        "A conta usa só os juros. Peça o Custo Efetivo Total (CET) da proposta: IOF, seguro e tarifas entram nele."
    )
    return tuple(avisos)
