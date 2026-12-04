"""Renda, Mínimo Existencial e folga de um mês típico: a base do plano, do score e do dossiê."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pandora_api.dominio.calculo import Entrada
from pandora_api.dominio.dinheiro import reais
from pandora_api.dominio.perfil import Perfil
from pandora_api.dominio.raio_x import RaioX

MESES_NA_MEDIA = 3


@dataclass(frozen=True)
class Orcamento:
    renda_centavos: int
    minimo_existencial_centavos: int
    meses: tuple[str, ...]
    """Meses das transações usadas. Vazio quando os valores são os declarados no perfil."""
    renda_declarada: bool
    essencial_declarado: bool
    ajuste_informado_centavos: int = 0
    """Quanto os envelopes informados pela pessoa mudaram o Mínimo Existencial."""
    sobra_centavos: int | None = None
    """Média de renda menos todos os gastos nos meses usados. `None` quando a renda é a declarada."""

    @property
    def folga_centavos(self) -> int:
        return self.renda_centavos - self.minimo_existencial_centavos

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        base = f"média de {', '.join(self.meses)}" if self.meses else "informado no perfil"
        renda = "informada no perfil" if self.renda_declarada else base
        essencial = "informado no perfil" if self.essencial_declarado else base
        ajuste = ()
        if self.ajuste_informado_centavos:
            essencial += ", com os envelopes que você informou"
            ajuste = (Entrada("Ajuste dos envelopes", reais(self.ajuste_informado_centavos)),)
        return (
            Entrada(f"Renda mensal ({renda})", reais(self.renda_centavos)),
            *ajuste,
            Entrada(f"Mínimo Existencial ({essencial})", reais(self.minimo_existencial_centavos)),
            Entrada("Folga = renda − Mínimo Existencial", reais(self.folga_centavos)),
        )


def montar_orcamento(meses: Sequence[RaioX], mes_atual: str, perfil: Perfil | None) -> Orcamento | None:
    """Média dos últimos meses fechados com transações; o mês corrente só entra se for o único.

    Sem transações (ou sem renda nelas), vale o que a pessoa declarou. `None` quando não há renda
    nem medida nem declarada: nada é presumido.
    """
    com_dados = sorted((r for r in meses if r.transacoes_consideradas), key=lambda r: r.mes)
    fechados = [r for r in com_dados if r.mes < mes_atual]
    usados = (fechados or [r for r in com_dados if r.mes == mes_atual])[-MESES_NA_MEDIA:]

    renda = _media([r.renda_da_folga_centavos for r in usados])
    essencial = _media([r.minimo_existencial_centavos for r in usados])
    renda_declarada = essencial_declarado = False
    if not renda and perfil and perfil.renda_mensal_centavos:
        renda, renda_declarada = perfil.renda_mensal_centavos, True
    if not essencial and perfil and perfil.gasto_essencial_centavos:
        essencial, essencial_declarado = perfil.gasto_essencial_centavos, True
    if not renda:
        return None
    sobra = None if renda_declarada else _media([r.sobra_centavos for r in usados])
    return Orcamento(
        renda, essencial, tuple(r.mes for r in usados), renda_declarada, essencial_declarado, sobra_centavos=sobra
    )


def _media(valores: list[int]) -> int:
    return (sum(valores) + len(valores) // 2) // len(valores) if valores else 0


MESES_DO_PISO = 6


@dataclass(frozen=True)
class PisoDeRenda:
    """Orçamento adaptativo (RF13) para quem tem renda que varia: planeje pelo pior mês recente."""

    piso_centavos: int
    tipica_centavos: int
    essencial_centavos: int
    meses: tuple[str, ...]

    @property
    def disponivel_no_piso_centavos(self) -> int:
        return self.piso_centavos - self.essencial_centavos

    @property
    def sobra_dos_meses_bons_centavos(self) -> int:
        """O que passa do piso num mês típico: é o que vai para a reserva."""
        return self.tipica_centavos - self.piso_centavos

    @property
    def entradas(self) -> tuple[Entrada, ...]:
        periodo = ", ".join(self.meses)
        return (
            Entrada(f"Piso = menor renda mensal ({periodo})", reais(self.piso_centavos)),
            Entrada("Renda típica = mediana dos mesmos meses", reais(self.tipica_centavos)),
            Entrada("Gastos essenciais, média", reais(self.essencial_centavos)),
            Entrada("Disponível no piso = piso − essenciais", reais(self.disponivel_no_piso_centavos)),
        )


def montar_piso(meses: Sequence[RaioX], mes_atual: str) -> PisoDeRenda | None:
    """Usa os últimos meses fechados com transações. Precisa de pelo menos dois."""
    fechados = sorted((r for r in meses if r.transacoes_consideradas and r.mes < mes_atual), key=lambda r: r.mes)
    usados = fechados[-MESES_DO_PISO:]
    if len(usados) < 2 or not any(r.renda_centavos for r in usados):
        return None
    rendas = sorted(r.renda_centavos for r in usados)
    meio = len(rendas) // 2
    tipica = rendas[meio] if len(rendas) % 2 else (rendas[meio - 1] + rendas[meio]) // 2
    essencial = _media([r.minimo_existencial_centavos for r in usados])
    return PisoDeRenda(rendas[0], tipica, essencial, tuple(r.mes for r in usados))
