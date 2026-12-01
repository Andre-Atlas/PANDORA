"""Uma matriz só para decisões grandes depois da demissão (RF08, RF14; ficha da Fernanda, caso 3).

A mesma régua para todas as opções: quanto do caixa vai, quando o dinheiro volta, o que se pode perder e
quantos meses de fôlego sobram. Não há opção "melhor" apontada, nem produto, instituição ou negócio
indicado.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import arredondar_centavos, reais
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.folego import TETO_DE_MESES, Situacao

VALOR_QUE_PEDE_ESPERA_CENTAVOS = 500_000
DIAS_DE_ESPERA = 60
DIAS_DE_PRAZO_CURTO = 7
MAXIMO_DE_OPCOES = 6

PRINCIPIO = (
    "Primeiro, garantir dinheiro disponível para o tempo sem salário. Amortizar dívida barata é decisão para "
    "depois de voltar a ter renda."
)
SEM_INDICACAO = (
    "O PANDORA não indica produto financeiro, instituição nem negócio. Recomendar investimento é atividade "
    "regulada pela CVM (Resoluções 19 e 20/2021)."
)
CRITERIOS_PARA_GUARDAR = (
    "Para a reserva deste período, compare só opções com resgate no mesmo dia e baixo risco de crédito, e confira "
    "taxas e imposto."
)
LEI_DE_FRANQUIA = "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13966.htm"


class TipoDeDecisao(StrEnum):
    GUARDAR = "guardar"
    AMORTIZAR = "amortizar"
    COM_CARENCIA = "com_carencia"
    NEGOCIO = "negocio"


@dataclass(frozen=True)
class Opcao:
    tipo: TipoDeDecisao
    descricao: str
    valor_centavos: int
    carencia_meses: int | None = None
    reducao_na_parcela_centavos: int | None = None
    """Informada pelo banco."""
    juros_ao_mes_pct: Decimal | None = None
    parcelas_restantes: int | None = None
    prazo_da_oferta: date | None = None


@dataclass(frozen=True)
class Linha:
    tipo: TipoDeDecisao
    descricao: str
    valor_centavos: int
    percentual_do_caixa: Decimal
    liquidez: str
    risco: str
    meses_depois: Decimal
    reducao_na_parcela_centavos: int | None
    reducao_estimada: bool
    pede_espera: bool
    alertas: tuple[str, ...]
    perguntas: tuple[str, ...]


@dataclass(frozen=True)
class Matriz:
    situacao: Situacao
    meses_hoje: Decimal
    linhas: tuple[Linha, ...]
    espera_ate: date | None
    """Fim dos 60 dias depois da saída, quando a data é conhecida e ainda não passou."""

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        s = self.situacao
        return (
            Entrada("Dinheiro disponível hoje", reais(s.caixa_centavos)),
            Entrada(
                "Seguro-desemprego que falta",
                f"{s.parcelas_do_seguro} de {reais(s.parcela_do_seguro_centavos)}",
            ),
            Entrada("Despesas essenciais por mês", reais(s.essencial_centavos)),
            Entrada("Fôlego hoje, em meses", f"{self.meses_hoje}"),
            Entrada("Depois de cada opção = o mesmo cálculo sem o valor dela", f"{len(self.linhas)} opções"),
        )


def parcela_a_menos(valor: int, juros_ao_mes_pct: Decimal, parcelas: int) -> int:
    """Quanto a parcela cai amortizando `valor` e mantendo o prazo (tabela Price). É estimativa."""
    i = juros_ao_mes_pct / 100
    if i == 0:
        return arredondar_centavos(Decimal(valor) / parcelas)
    return arredondar_centavos(Decimal(valor) * i / (1 - (1 + i) ** -parcelas))


def _folego(s: Situacao, volta_no_mes: int | None = None, volta_centavos: int = 0) -> Decimal:
    saldo = s.caixa_centavos
    for mes in range(1, TETO_DE_MESES + 1):
        entra = s.parcela_do_seguro_centavos if mes <= s.parcelas_do_seguro else 0
        if mes == volta_no_mes:
            entra += volta_centavos
        if saldo + entra < s.essencial_centavos:
            total = Decimal(mes - 1) + Decimal(saldo + entra) / s.essencial_centavos
            return total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        saldo += entra - s.essencial_centavos
    return Decimal(TETO_DE_MESES)


def _linha(s: Situacao, o: Opcao, hoje: date, espera_ate: date | None) -> Linha:
    percentual = (Decimal(o.valor_centavos) * 100 / s.caixa_centavos).quantize(Decimal("0.1"), ROUND_HALF_UP)
    sem_o_valor = replace(s, caixa_centavos=s.caixa_centavos - o.valor_centavos)
    reducao, estimada, alertas = None, False, []
    if o.tipo is TipoDeDecisao.GUARDAR:
        depois = _folego(s)
        liquidez = "Continua disponível, se a aplicação tiver resgate no mesmo dia."
        risco = "Baixo se o risco de crédito for baixo. Confira taxas e imposto."
        perguntas = (
            "Consigo sacar no mesmo dia?",
            "Quem garante o dinheiro se a instituição quebrar, e até quanto?",
            "Quanto cobram de taxa e quanto fica de imposto?",
        )
    elif o.tipo is TipoDeDecisao.AMORTIZAR:
        if o.reducao_na_parcela_centavos is not None:
            reducao = o.reducao_na_parcela_centavos
        elif o.juros_ao_mes_pct is not None and o.parcelas_restantes:
            reducao = parcela_a_menos(o.valor_centavos, o.juros_ao_mes_pct, o.parcelas_restantes)
            estimada = True
        if reducao is not None:
            if reducao >= s.essencial_centavos:
                raise RespostaInvalida("A parcela não pode cair mais que a despesa essencial inteira.")
            sem_o_valor = replace(sem_o_valor, essencial_centavos=s.essencial_centavos - reducao)
        else:
            alertas.append("Sem a redução da parcela, o fôlego é mostrado como se ela não mudasse. Peça ao banco.")
        depois = _folego(sem_o_valor)
        liquidez = "Não volta: o dinheiro vira parte do bem financiado."
        risco = "Não há perda do valor, mas ele deixa de pagar as contas deste período."
        perguntas = (
            "Quanto cai a parcela, ou quantos meses saem do fim?",
            "O saldo do FGTS que não está comprometido pode ser usado neste contrato?",
            "Dá para amortizar mais tarde nas mesmas condições?",
        )
    elif o.tipo is TipoDeDecisao.COM_CARENCIA:
        if not o.carencia_meses or o.carencia_meses <= 0:
            raise RespostaInvalida("Informe de quantos meses é a carência.")
        depois = _folego(sem_o_valor, o.carencia_meses + 1, o.valor_centavos)
        meses = f"{o.carencia_meses} {'mês' if o.carencia_meses == 1 else 'meses'}"
        liquidez = f"Presa por {meses}."
        risco = "Se precisar antes, pode não conseguir sacar ou pagar para sair. Taxas diminuem o que volta."
        perguntas = (
            "Qual é a carência e quanto recebo se precisar sacar antes?",
            "Quais são as taxas de administração e de carregamento?",
            "Como fica o imposto no resgate?",
        )
    else:
        depois = _folego(sem_o_valor)
        liquidez = "Presa no negócio, sem data para voltar."
        risco = "Dá para perder o valor inteiro. O fôlego depois é o cenário em que nada volta."
        perguntas = (
            "Que parte do meu caixa vai para um negócio só?",
            "O que acontece com o dinheiro e com as dívidas se o negócio fechar?",
            "Já recebi a Circular de Oferta de Franquia, se for franquia? A lei exige pelo menos 10 dias antes de "
            "assinar ou pagar qualquer taxa (Lei 13.966/2019, art. 2º, § 1º).",
        )
    grande = o.tipo is not TipoDeDecisao.GUARDAR and o.valor_centavos > VALOR_QUE_PEDE_ESPERA_CENTAVOS
    pede_espera = grande and espera_ate is not None
    if pede_espera:
        alertas.append(
            f"Acima de {reais(VALOR_QUE_PEDE_ESPERA_CENTAVOS)}: a sugestão é não decidir antes de "
            f"{espera_ate:%d/%m/%Y}, 60 dias depois da saída."
        )
    if o.prazo_da_oferta is not None and 0 <= (o.prazo_da_oferta - hoje).days <= DIAS_DE_PRAZO_CURTO:
        alertas.append("A oferta tem prazo curto. Pressa é sinal para parar: oferta séria aceita que você pense.")
    return Linha(
        o.tipo,
        o.descricao.strip() or o.tipo.value,
        o.valor_centavos,
        percentual,
        liquidez,
        risco,
        depois,
        reducao,
        estimada,
        pede_espera,
        tuple(alertas),
        perguntas,
    )


def comparar(situacao: Situacao, opcoes: Sequence[Opcao], hoje: date, saida: date | None = None) -> Matriz:
    situacao.conferir()
    if not 1 <= len(opcoes) <= MAXIMO_DE_OPCOES:
        raise RespostaInvalida(f"Compare de 1 a {MAXIMO_DE_OPCOES} opções.")
    for o in opcoes:
        if o.valor_centavos <= 0:
            raise RespostaInvalida("Cada opção precisa de um valor maior que zero.")
        if o.valor_centavos > situacao.caixa_centavos:
            raise RespostaInvalida(f"“{o.descricao.strip() or o.tipo.value}” usa mais dinheiro do que há disponível.")
    # Sem a data da saída, a espera conta de hoje.
    fim = (saida or hoje) + timedelta(days=DIAS_DE_ESPERA)
    espera_ate = fim if fim > hoje else None
    return Matriz(situacao, _folego(situacao), tuple(_linha(situacao, o, hoje, espera_ate) for o in opcoes), espera_ate)
