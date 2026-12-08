"""Lançamentos fora do padrão da própria pessoa (RF11 e componente 3 do escopo/06).

Para cada saída, uma Isolation Forest compara valor, horário, destinatário e forma de pagamento com o
histórico da pessoa. A pontuação é calibrada nesse histórico: 0,80 corresponde ao percentil 95,5 do que ela
faz normalmente, o que limita os falsos alarmes a cerca de 5%. Combinações típicas de golpe (destinatário
novo com valor muito acima do comum, cobrança repetida) somam um piso explicável.

Nada aqui usa rótulo, nome da pessoa ou categoria do dataset.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest

from pandora_ml._versao import versao_componente

LIMIAR = 0.80
PERCENTIL_DO_LIMIAR = 95.5
HISTORICO_MINIMO = 30
"""Com menos saídas que isto não há padrão para comparar."""
SEMENTE = 42
VALOR_ALTO = 3.0
"""Vezes a mediana das saídas da pessoa."""
VALOR_MUITO_ALTO = 8.0
INTERVALO_DA_SEQUENCIA = timedelta(hours=1)
MESES_DE_CONTA_FIXA = 2
FOLGA_DA_CONTA_FIXA = 0.02
"""Mesmo destino e praticamente o mesmo valor em dois meses anteriores: é conta fixa, não novidade."""
_LANCADO_PELO_BANCO = re.compile(r"^(JUROS|ENCARGOS|IOF|TARIFA|ANUIDADE)\b")
_GOLPES_CONHECIDOS: tuple[tuple[re.Pattern[str], float, str], ...] = (
    (
        re.compile(r"\b(?:DESCONTO|MENSALIDADE|CONTRIBUICAO)\s+(?:DE\s+)?ASSOCIA"),
        0.85,
        "Desconto de associação: confira se você autorizou (é um golpe comum em aposentados)",
    ),
    (
        re.compile(r"\bTAXA\s+(?:DE\s+)?LIBERACAO|\bLIBERACAO\s+DE\s+CREDITO"),
        0.9,
        "Pagamento de taxa para liberar crédito: empréstimo de verdade não cobra adiantado",
    ),
    (
        re.compile(r"\bTAXA\s+(?:DE\s+)?CADASTRO\b.*\b(?:BENEFICIO|AUXILIO)"),
        0.85,
        "Taxa para cadastrar benefício ou auxílio: o cadastro oficial é de graça",
    ),
    (
        re.compile(r"\bRENTABILIDAD|\bRENDIMENTO\s+GARANTIDO|\bLUCRO\s+GARANTIDO"),
        0.85,
        "Promessa de rendimento: confira se a plataforma é autorizada pela CVM",
    ),
)
"""Golpes conhecidos que o próprio texto do lançamento entrega, mesmo em valor baixo e horário comum."""


@dataclass(frozen=True)
class Lancamento:
    id: str
    momento: datetime
    """Hora local. Meia-noite em ponto significa que só a data é conhecida."""
    valor_centavos: int
    forma_pagamento: str
    descricao: str
    renda: bool = False
    aposta: bool = False
    """Já tem o alerta de aposta (RF04): fica no histórico, mas não é repetido como atípico."""


VERSAO_MODELO = versao_componente("anomalias", (Path(__file__).resolve(),))


@dataclass(frozen=True)
class Resultado:
    id: str
    pontuacao: float
    motivos: tuple[str, ...]
    versao_modelo: str = VERSAO_MODELO


@dataclass(frozen=True)
class _Contexto:
    destinatario_novo: bool
    vezes_a_mediana: float
    horas_desde_renda: float | None
    em_sequencia: bool
    """Outra transferência de valor alto para o mesmo destino na hora anterior ou seguinte."""
    conta_fixa: bool


def destinatario(descricao: str) -> str:
    """A descrição sem números e marcas de máscara: aproxima "para quem foi"."""
    return " ".join(re.sub(r"[\d*/.\-]+", " ", descricao.upper()).split())


def avaliar(historico: Sequence[Lancamento], novas: frozenset[str]) -> list[Resultado]:
    """Pontua as saídas listadas em `novas`; o restante do histórico é a referência."""
    ordenado = sorted(historico, key=lambda x: (x.momento, x.id))
    saidas = [x for x in ordenado if x.valor_centavos < 0]
    referencia = [x for x in saidas if x.id not in novas]
    alvos = [x for x in saidas if x.id in novas]
    if len(referencia) < HISTORICO_MINIMO or not alvos:
        return []
    mediana = float(np.median([-x.valor_centavos for x in referencia])) or 1.0
    contextos = _contextos(ordenado, mediana)

    matriz = np.array([_atributos(x, contextos[x.id]) for x in referencia])
    floresta = IsolationForest(n_estimators=200, random_state=SEMENTE).fit(matriz)
    normais = np.sort(-floresta.score_samples(matriz))
    corte = float(np.percentile(normais, PERCENTIL_DO_LIMIAR))
    teto = float(max(normais[-1], corte + 1e-6))
    brutos = -floresta.score_samples(np.array([_atributos(x, contextos[x.id]) for x in alvos]))

    resultados = []
    for lancamento, bruto in zip(alvos, brutos, strict=True):
        if bruto < corte:
            pontuacao = LIMIAR * float(np.searchsorted(normais, bruto)) / len(normais) / (PERCENTIL_DO_LIMIAR / 100)
            pontuacao = min(pontuacao, LIMIAR - 0.01)
        else:
            pontuacao = LIMIAR + (1 - LIMIAR) * min(1.0, (float(bruto) - corte) / (teto - corte))
        piso, motivos = _sinais(lancamento, contextos[lancamento.id])
        pontuacao = max(pontuacao, piso)
        golpe = _golpe_conhecido(lancamento)
        if (contextos[lancamento.id].conta_fixa and golpe is None) or lancamento.aposta:
            pontuacao, motivos = min(pontuacao, LIMIAR - 0.01), ()
        elif golpe is not None:  # o golpe conhecido explica melhor que qualquer outro motivo
            pontuacao, motivos = max(pontuacao, golpe[0]), (golpe[1], *motivos)
        if pontuacao >= LIMIAR and not motivos:
            motivos = _descrever(lancamento, contextos[lancamento.id])
        resultados.append(Resultado(lancamento.id, round(float(pontuacao), 4), motivos))
    return resultados


def _contextos(ordenado: Sequence[Lancamento], mediana: float) -> dict[str, _Contexto]:
    vistos: dict[str, list[Lancamento]] = {}
    ultima_renda: datetime | None = None
    contextos = {}
    em_sequencia = _sequencias(ordenado, mediana)
    for x in ordenado:
        if x.renda:
            ultima_renda = x.momento
        if x.valor_centavos >= 0:
            continue
        quem = destinatario(x.descricao)
        horas = None if ultima_renda is None else (x.momento - ultima_renda).total_seconds() / 3600
        anteriores = vistos.setdefault(quem, [])
        sequencia = x.id in em_sequencia
        contextos[x.id] = _Contexto(
            not anteriores,
            -x.valor_centavos / mediana,
            horas,
            sequencia,
            not sequencia and _conta_fixa(x, anteriores),
        )
        anteriores.append(x)
    return contextos


def _conta_fixa(x: Lancamento, anteriores: Sequence[Lancamento]) -> bool:
    meses = {
        (a.momento.year, a.momento.month)
        for a in anteriores
        if abs(a.valor_centavos - x.valor_centavos) <= abs(x.valor_centavos) * FOLGA_DA_CONTA_FIXA
    }
    meses.discard((x.momento.year, x.momento.month))
    return len(meses) >= MESES_DE_CONTA_FIXA


def _sequencias(ordenado: Sequence[Lancamento], mediana: float) -> set[str]:
    anteriores: dict[str, Lancamento] = {}
    achadas: set[str] = set()
    for x in ordenado:
        alta = -x.valor_centavos >= mediana * VALOR_ALTO
        if not alta or x.forma_pagamento not in ("PIX", "BOLETO") or not _tem_hora(x):
            continue
        quem = destinatario(x.descricao)
        antes = anteriores.get(quem)
        if antes and x.momento - antes.momento <= INTERVALO_DA_SEQUENCIA:
            achadas |= {antes.id, x.id}
        anteriores[quem] = x
    return achadas


def _golpe_conhecido(x: Lancamento) -> tuple[float, str] | None:
    texto = "".join(c for c in unicodedata.normalize("NFD", x.descricao.upper()) if not unicodedata.combining(c))
    for padrao, piso, motivo in _GOLPES_CONHECIDOS:
        if padrao.search(texto):
            return piso, motivo
    return None


def _tem_hora(x: Lancamento) -> bool:
    """A hora de uma cobrança lançada pelo próprio banco não diz nada sobre o que a pessoa fez."""
    if _LANCADO_PELO_BANCO.match(x.descricao.upper()):
        return False
    return (x.momento.hour, x.momento.minute, x.momento.second) != (0, 0, 0)


def _a_noite(x: Lancamento) -> bool:
    return _tem_hora(x) and (x.momento.hour >= 23 or x.momento.hour < 6)


def _atributos(x: Lancamento, c: _Contexto) -> list[float]:
    angulo = 2 * np.pi * (x.momento.hour + x.momento.minute / 60) / 24 if _tem_hora(x) else None
    return [
        float(np.log10(max(c.vezes_a_mediana, 1e-3))),
        0.0 if angulo is None else float(np.sin(angulo)),
        0.0 if angulo is None else float(np.cos(angulo)),
        float(_a_noite(x)),
        float(c.destinatario_novo),
        float(np.log10(1 + min(c.horas_desde_renda if c.horas_desde_renda is not None else 720, 720))),
        float(x.forma_pagamento == "PIX"),
        float(x.forma_pagamento == "BOLETO"),
    ]


def _sinais(x: Lancamento, c: _Contexto) -> tuple[float, tuple[str, ...]]:
    """Combinações que merecem atenção mesmo que a floresta não as isole."""
    achados: list[tuple[float, str]] = []
    transferencia = x.forma_pagamento in ("PIX", "BOLETO")
    if c.destinatario_novo and c.vezes_a_mediana >= VALOR_ALTO and _a_noite(x):
        achados.append((0.9, "Valor alto, de madrugada, para um destino que não aparecia antes"))
    elif c.destinatario_novo and transferencia and c.vezes_a_mediana >= VALOR_MUITO_ALTO:
        achados.append((0.85, "Pix ou boleto muito acima do comum para um destino que não aparecia antes"))
    elif c.vezes_a_mediana >= VALOR_MUITO_ALTO and _a_noite(x):
        achados.append((0.85, "Valor muito acima do comum, de madrugada"))
    if c.em_sequencia:
        achados.append((0.88, "Várias transferências altas seguidas para o mesmo destino"))
    if c.destinatario_novo and x.forma_pagamento == "DIRECT_DEBIT":
        achados.append((0.8, "Débito automático novo: confira se você autorizou"))
    return max((piso for piso, _ in achados), default=0.0), tuple(motivo for _, motivo in achados)


def _descrever(x: Lancamento, c: _Contexto) -> tuple[str, ...]:
    motivos = []
    if c.vezes_a_mediana >= VALOR_ALTO:
        motivos.append(f"Valor cerca de {c.vezes_a_mediana:.0f} vezes o seu gasto típico")
    if _a_noite(x):
        motivos.append("Feito de madrugada")
    if c.destinatario_novo:
        motivos.append("Destino que não aparecia antes")
    return tuple(motivos) or ("Fora do seu padrão de gastos",)
