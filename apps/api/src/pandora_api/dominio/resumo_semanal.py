"""Os últimos 7 dias numa mensagem só, para ler ou ouvir (modo leve)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from pandora_api.dominio.apostas import Detector, resumir
from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.raio_x import FORA_DOS_GASTOS
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, NOMES_DAS_CATEGORIAS, Categoria, Transacao

DIAS_DO_RESUMO = 7


@dataclass(frozen=True)
class ResumoSemanal:
    desde: date
    ate: date
    lancamentos: int
    entrou_centavos: int
    gasto_centavos: int
    essencial_centavos: int
    apostas: int
    apostas_centavos: int
    maior_categoria: Categoria | None
    maior_categoria_centavos: int
    ultimo_lancamento: date | None
    """Do histórico inteiro: diz até quando o app tem dados."""
    texto: str
    entradas: tuple[Entrada, ...]


def _dia(t: Transacao) -> date:
    return t.data_hora.astimezone(FUSO_DA_PESSOA).date()


def resumir_semana(transacoes: Sequence[Transacao], detector: Detector, ate: date) -> ResumoSemanal:
    desde = ate - timedelta(days=DIAS_DO_RESUMO - 1)
    ate_agora = [t for t in transacoes if _dia(t) <= ate]
    ultimo = max((_dia(t) for t in ate_agora), default=None)
    semana = [t for t in ate_agora if _dia(t) >= desde]

    entrou = sum(t.valor_centavos for t in semana if t.categoria == Categoria.RENDA and t.valor_centavos > 0)
    gastos = [t for t in semana if t.valor_centavos < 0 and t.categoria not in FORA_DOS_GASTOS]
    gasto = -sum(t.valor_centavos for t in gastos)
    essencial = -sum(t.valor_centavos for t in gastos if t.essencial)
    apostas = resumir(semana, detector, desde, ate)

    # As apostas têm frase própria: não contam como "Compras" nem como outra categoria.
    das_apostas = {t.id for t in apostas.transacoes}
    por_categoria: dict[Categoria, int] = {}
    for t in (t for t in gastos if t.id not in das_apostas):
        por_categoria[t.categoria] = por_categoria.get(t.categoria, 0) - t.valor_centavos
    maior = max(por_categoria.items(), key=lambda i: (i[1], i[0].value), default=(None, 0))

    periodo = f"De {desde:%d/%m} a {ate:%d/%m}"
    if not semana:
        texto = f"Não há lançamentos nos últimos {DIAS_DO_RESUMO} dias."
        if ultimo:
            texto += f" O último que tenho é de {ultimo:%d/%m}. Envie um print novo do extrato."
        else:
            texto += " Envie um print do extrato."
    else:
        frases = [f"{periodo}: entraram {reais(entrou)} e você gastou {reais(gasto)}."]
        if gasto:
            frases.append(f"Para o essencial foram {reais(essencial)}.")
        if maior[0] is not None:
            nome = NOMES_DAS_CATEGORIAS[maior[0]]
            sem_apostas = " fora as apostas" if apostas.quantidade else ""
            frases.append(f"O maior gasto{sem_apostas} foi {nome}, {reais(maior[1])}.")
        if apostas.quantidade:
            envios = "envio" if apostas.quantidade == 1 else "envios"
            frases.append(
                f"Houve {apostas.quantidade} {envios} para apostas, somando {reais(apostas.apostado_centavos)}."
            )
        texto = " ".join(frases)

    entradas = (
        Entrada("Período", f"{desde:%d/%m/%Y} a {ate:%d/%m/%Y}"),
        Entrada("Lançamentos no período", str(len(semana))),
        Entrada("Gastos, sem transferências nem aplicações", reais(gasto)),
    )
    return ResumoSemanal(
        desde,
        ate,
        len(semana),
        entrou,
        gasto,
        essencial,
        apostas.quantidade,
        apostas.apostado_centavos,
        maior[0],
        maior[1],
        ultimo,
        texto,
        entradas,
    )
