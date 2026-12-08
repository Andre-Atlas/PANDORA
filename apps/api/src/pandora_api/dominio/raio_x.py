"""Raio-X do mês (RF02): renda, Mínimo Existencial e folga, a partir das transações.

Conta pura: soma o que está nas transações do mês. A única expectativa é a do salário no mês que ainda corre,
tirada dos meses anteriores e sempre separada do que já entrou.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from pandora_api.dominio.encargos import e_encargo
from pandora_api.dominio.mei import NegocioDoMes, separar
from pandora_api.dominio.renda import FOLGA_DO_VALOR, MESES_DO_HISTORICO, meses_antes, salario_esperado, salarios
from pandora_api.dominio.transacao import Categoria, FormaPagamento, Transacao

FORA_DOS_GASTOS = frozenset({Categoria.RENDA, Categoria.TRANSFERENCIA, Categoria.INVESTIMENTO})
"""Não são gasto: entrada, dinheiro que só muda de conta (inclui o pagamento integral da fatura) e aplicação."""


@dataclass(frozen=True)
class GastoCategoria:
    categoria: Categoria
    total_centavos: int
    essencial_centavos: int


@dataclass(frozen=True)
class RaioX:
    mes: str
    renda_centavos: int
    """Tudo o que entrou como renda no mês: salário e outras entradas."""
    minimo_existencial_centavos: int
    """Soma dos gastos essenciais do mês. Nenhum plano mexe nesse valor (Lei 14.181/2021)."""
    folga_centavos: int
    """Salário menos o Mínimo Existencial (a renda inteira, se o mês não tem salário). Pode ser negativa."""
    gastos: tuple[GastoCategoria, ...]
    transacoes_consideradas: int
    encargos_centavos: int = 0
    """Parte dos gastos que foi só juros, multa, IOF, anuidade ou tarifa."""
    negocio: NegocioDoMes | None = None
    """Dinheiro do MEI separado do da pessoa, quando o mês tem sinal de MEI."""
    salario_centavos: int = 0
    """A parte da renda que se repete todo mês, do mesmo pagador. Zero quando não deu para reconhecer."""
    fatura_sem_detalhe_centavos: int = 0
    """Pagamento de fatura num mês sem as compras do cartão: conta como gasto até a fatura ser enviada."""
    salario_esperado_centavos: int | None = None
    """Só no mês que ainda corre e enquanto o salário não entrou: o que costuma entrar, pelo histórico."""
    meses_do_salario_esperado: tuple[str, ...] = ()
    essencial_esperado_centavos: int | None = None
    """Junto com o salário esperado: a média do essencial dos meses anteriores com lançamentos."""
    meses_do_essencial_esperado: tuple[str, ...] = ()

    @property
    def a_guardar_centavos(self) -> int | None:
        """O essencial que ainda deve vir no mês: o esperado menos o que já foi pago, nunca negativo."""
        if self.essencial_esperado_centavos is None:
            return None
        return max(self.essencial_esperado_centavos - self.minimo_existencial_centavos, 0)

    @property
    def margem_folga_centavos(self) -> int | None:
        """Salário esperado menos tudo o que já saiu e menos o que guardar para o essencial. Pode ser negativa."""
        if self.salario_esperado_centavos is None:
            return None
        return self.salario_esperado_centavos - self.gastos_centavos - (self.a_guardar_centavos or 0)

    @property
    def outras_entradas_centavos(self) -> int:
        return self.renda_centavos - self.salario_centavos

    @property
    def renda_da_folga_centavos(self) -> int:
        """Com salário reconhecido, a folga conta só com ele: o resto pode não se repetir."""
        return self.salario_centavos or self.renda_centavos

    @property
    def gastos_centavos(self) -> int:
        return sum(g.total_centavos for g in self.gastos) + self.fatura_sem_detalhe_centavos

    @property
    def gasto_total_centavos(self) -> int:
        return sum(g.total_centavos for g in self.gastos)

    @property
    def sobra_centavos(self) -> int:
        """Renda menos tudo o que saiu como gasto: o que de fato sobrou. A folga só desconta o essencial."""
        return self.renda_centavos - self.gasto_total_centavos


def montar_raio_x(mes: str, transacoes: Iterable[Transacao], em_andamento: bool = False) -> RaioX:
    """`transacoes` pode trazer outros meses: só entram nas contas as do mês, e as outras ajudam a achar o salário."""
    todas = list(transacoes)
    do_mes = [t for t in todas if t.mes == mes]
    renda = sum(t.valor_centavos for t in do_mes if t.categoria == Categoria.RENDA and t.valor_centavos > 0)
    do_salario = salarios(todas)
    salario = sum(t.valor_centavos for t in do_mes if t.id in do_salario)

    totais: dict[Categoria, list[int]] = {}
    for t in do_mes:
        if t.categoria in FORA_DOS_GASTOS or t.valor_centavos >= 0:
            continue
        total, essencial = totais.setdefault(t.categoria, [0, 0])
        valor = -t.valor_centavos
        totais[t.categoria] = [total + valor, essencial + (valor if t.essencial else 0)]

    gastos = tuple(
        sorted(
            (GastoCategoria(c, total, essencial) for c, (total, essencial) in totais.items()),
            key=lambda g: (-g.total_centavos, g.categoria.value),
        )
    )
    minimo = sum(g.essencial_centavos for g in gastos)
    encargos = -sum(t.valor_centavos for t in do_mes if t.categoria not in FORA_DOS_GASTOS and e_encargo(t))
    negocio = separar(do_mes, FORA_DOS_GASTOS)
    base_da_folga = salario or renda
    esperado = salario_esperado(todas, mes) if em_andamento else None
    # Um salário dentro da variação de sempre já é o salário do mês; só um adiantamento ainda deixa a esperar.
    if esperado and salario >= esperado[0] * (1 - FOLGA_DO_VALOR):
        esperado = None
    essencial = _essencial_esperado(todas, mes) if esperado else None
    return RaioX(
        mes,
        renda,
        minimo,
        base_da_folga - minimo,
        gastos,
        len(do_mes),
        encargos,
        negocio,
        salario_centavos=salario,
        fatura_sem_detalhe_centavos=_fatura_sem_detalhe(do_mes),
        salario_esperado_centavos=esperado[0] if esperado else None,
        meses_do_salario_esperado=esperado[1] if esperado else (),
        essencial_esperado_centavos=essencial[0] if essencial else None,
        meses_do_essencial_esperado=essencial[1] if essencial else (),
    )


def _essencial_esperado(todas: list[Transacao], mes: str) -> tuple[int, tuple[str, ...]] | None:
    """Média do essencial gasto nos até três meses anteriores que têm lançamentos."""
    usados = tuple(m for m in meses_antes(mes, MESES_DO_HISTORICO) if any(t.mes == m for t in todas))
    if not usados:
        return None
    totais = [
        -sum(
            t.valor_centavos
            for t in todas
            if t.mes == m and t.essencial and t.valor_centavos < 0 and t.categoria not in FORA_DOS_GASTOS
        )
        for m in usados
    ]
    return (sum(totais) + len(totais) // 2) // len(totais), usados


def _fatura_sem_detalhe(do_mes: list[Transacao]) -> int:
    """Quem só manda o extrato da conta vê a fatura paga, mas não as compras: sem isso o gasto do mês some.

    Com qualquer compra no cartão no mês, a fatura foi enviada e o pagamento volta a ser só transferência,
    para não contar a mesma compra duas vezes.
    """
    if any(t.forma_pagamento == FormaPagamento.CARTAO_CREDITO and t.valor_centavos < 0 for t in do_mes):
        return 0
    return -sum(
        t.valor_centavos
        for t in do_mes
        if t.categoria == Categoria.TRANSFERENCIA and t.valor_centavos < 0 and _e_pagamento_de_fatura(t)
    )


def _e_pagamento_de_fatura(t: Transacao) -> bool:
    texto = unicodedata.normalize("NFKD", t.descricao_mascarada).encode("ascii", "ignore").decode().upper()
    return "FATURA" in texto and "ESTORNO" not in texto
