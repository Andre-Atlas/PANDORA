"""Transação: RASCUNHO do esquema único.

Os campos seguem o dataset sintético da #51 (`services/ml/sintetico`), que é o
que o classificador da Mariana consome. Falta fechar com a ingestão da Luana
(#57) — passo 3 da #62. Valores sempre em centavos inteiros (RNF03).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID
from zoneinfo import ZoneInfo

FUSO_DA_PESSOA = ZoneInfo("America/Sao_Paulo")
"""O mês do Raio-X é o mês do calendário da pessoa, não o de UTC."""


class Categoria(StrEnum):
    # Consumo (alvo do F1 macro do classificador)
    MORADIA = "MORADIA"
    UTILIDADES = "UTILIDADES"
    ALIMENTACAO = "ALIMENTACAO"
    SAUDE = "SAUDE"
    TRANSPORTE = "TRANSPORTE"
    EDUCACAO = "EDUCACAO"
    LAZER = "LAZER"
    PET = "PET"
    """Ração, pet shop e veterinário. O modelo não aprendeu esta categoria: ela vem das regras pelo nome e da pessoa."""
    COMPRAS_IMPULSO = "COMPRAS_IMPULSO"
    INSUMO_MEI = "INSUMO_MEI"
    # Contexto
    RENDA = "RENDA"
    DIVIDA_JUROS = "DIVIDA_JUROS"
    INVESTIMENTO = "INVESTIMENTO"
    TRANSFERENCIA = "TRANSFERENCIA"
    APOSTAS_BETS = "APOSTAS_BETS"
    FRAUDE_SUSPEITA = "FRAUDE_SUSPEITA"


NOMES_DAS_CATEGORIAS: dict[Categoria, str] = {
    Categoria.MORADIA: "Moradia",
    Categoria.UTILIDADES: "Água, luz, gás e telefone",
    Categoria.ALIMENTACAO: "Alimentação",
    Categoria.SAUDE: "Saúde",
    Categoria.TRANSPORTE: "Transporte",
    Categoria.EDUCACAO: "Educação",
    Categoria.LAZER: "Lazer",
    Categoria.PET: "Pet",
    Categoria.COMPRAS_IMPULSO: "Compras",
    Categoria.INSUMO_MEI: "Insumos de trabalho",
    Categoria.RENDA: "Renda",
    Categoria.DIVIDA_JUROS: "Dívidas e juros",
    Categoria.INVESTIMENTO: "Aplicações",
    Categoria.TRANSFERENCIA: "Transferências",
    Categoria.APOSTAS_BETS: "Apostas",
    Categoria.FRAUDE_SUSPEITA: "Suspeita de golpe",
}

CATEGORIAS_CONSUMO = frozenset(
    {
        Categoria.MORADIA,
        Categoria.UTILIDADES,
        Categoria.ALIMENTACAO,
        Categoria.SAUDE,
        Categoria.TRANSPORTE,
        Categoria.EDUCACAO,
        Categoria.LAZER,
        Categoria.PET,
        Categoria.COMPRAS_IMPULSO,
        Categoria.INSUMO_MEI,
    }
)


class FormaPagamento(StrEnum):
    PIX = "PIX"
    CARTAO_DEBITO = "DEBIT_CARD"
    CARTAO_CREDITO = "CREDIT_CARD"
    BOLETO = "BOLETO"
    DEBITO_AUTOMATICO = "DIRECT_DEBIT"
    OUTRA = "OTHER"
    """O extrato não diz a forma de pagamento. Melhor assumir que não sabe do que chutar."""


class OrigemCategoria(StrEnum):
    MODELO = "modelo"
    PESSOA = "pessoa"
    """Corrigida pela pessoa com um toque (RF10). Vence a do modelo."""


@dataclass(frozen=True)
class Parcela:
    numero: int
    total: int


@dataclass(frozen=True)
class Transacao:
    id: UUID
    conta_id: str
    data_hora: datetime
    valor_centavos: int
    """Negativo para saída, positivo para entrada."""
    forma_pagamento: FormaPagamento
    descricao_mascarada: str
    """Sem PII: nome, CPF e conta já mascarados (RNF01)."""
    mcc: str | None
    categoria: Categoria
    origem_categoria: OrigemCategoria
    confianca_categoria: float | None
    versao_modelo: str | None
    essencial: bool
    """Faz parte do Mínimo Existencial (Lei 14.181/2021)."""
    parcela: Parcela | None = None
    contraparte: str | None = field(default=None, repr=False)
    """Pseudônimo de quem está do outro lado (Open Finance): nunca o documento, e nunca sai pela API."""

    @property
    def mes(self) -> str:
        return mes_local(self.data_hora)

    def corrigida_pela_pessoa(self, categoria: Categoria, essencial: bool) -> Transacao:
        """RF10: a correção da pessoa vence a do modelo e não tem confiança de modelo."""
        return replace(
            self,
            categoria=categoria,
            origem_categoria=OrigemCategoria.PESSOA,
            confianca_categoria=None,
            essencial=essencial,
        )

    def ensina_regra(self) -> bool:
        """Só correções humanas fora de `NUNCA_APRENDIDAS` ensinam regra para futuras importações."""
        return self.origem_categoria == OrigemCategoria.PESSOA and self.categoria not in NUNCA_APRENDIDAS


@dataclass(frozen=True)
class TransacaoLida:
    """Linha lida de um extrato, antes da classificação (saída da ingestão, #57)."""

    conta_id: str
    data_hora: datetime
    valor_centavos: int
    forma_pagamento: FormaPagamento
    descricao_mascarada: str
    mcc: str | None = None
    parcela: Parcela | None = None
    categoria_no_arquivo: Categoria | None = None
    """Só o dataset sintético (#51) traz rótulo. O classificador real ignora este campo."""
    essencial_no_arquivo: bool | None = None
    descricao_original: str = field(default="", repr=False, compare=False)
    """Texto como veio na fonte, com PII. Vive só até a classificação (RF02): `Transacao` não tem este
    campo, então ele não é guardado, devolvido nem registrado (RNF01)."""
    id_externo: str | None = None
    """Identificador estável dado pela fonte (Open Finance): reimportar atualiza em vez de duplicar."""
    documento_da_contraparte: str = field(default="", repr=False, compare=False)
    """CPF ou CNPJ de quem recebeu (saída) ou pagou (entrada). Como a descrição original, não é guardado:
    vira um pseudônimo na importação."""


def mes_local(momento: datetime) -> str:
    return momento.astimezone(FUSO_DA_PESSOA).strftime("%Y-%m")


LIMIAR_CONFIANCA_REVISAO_PADRAO = 0.9

NUNCA_APRENDIDAS = frozenset({Categoria.APOSTAS_BETS, Categoria.FRAUDE_SUSPEITA})
"""O que o modelo reconhece como aposta ou golpe continua valendo: uma correção antiga não esconde um novo."""


def validar_limiar_confianca(limiar: float) -> float:
    if not (math.isfinite(limiar) and 0.0 < limiar <= 1.0):
        raise ValueError(f"limiar de confiança deve estar em (0.0, 1.0], recebido: {limiar!r}")
    return limiar


def chave_mesma_descricao(t: Transacao) -> tuple[bool, str]:
    """A descrição sem o número da parcela, no mesmo sentido (entrada ou saída)."""
    texto = re.sub(r"\bPARC(ELA)?\s*\d{1,2}/\d{1,2}\b|\b\d{1,2}/\d{1,2}\b", " ", t.descricao_mascarada.upper())
    return t.valor_centavos > 0, " ".join(texto.split())


def chave_identificavel(chave: tuple[bool, str]) -> bool:
    """Descrições vazias ou mascaradas com `***` são genéricas demais para propagar correção."""
    return bool(chave[1]) and "***" not in chave[1]


def chave_de_aprendizado(t: Transacao) -> tuple[bool, str, str | None]:
    """Quando o texto está mascarado (`PIX ***`), quem recebeu distingue um lançamento do outro."""
    positivo, texto = chave_mesma_descricao(t)
    return positivo, texto, None if chave_identificavel((positivo, texto)) else t.contraparte


def pode_propagar(origem: Transacao, outra: Transacao) -> bool:
    """Uma correção vale para outro lançamento já salvo se o texto identifica ou se a contraparte é a mesma."""
    if chave_de_aprendizado(origem) != chave_de_aprendizado(outra):
        return False
    return chave_identificavel(chave_mesma_descricao(origem)) or origem.contraparte is not None
