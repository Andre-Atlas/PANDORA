"""Contato de confiança (RF16): convite, consentimento dos dois lados e avisos dentro do app.

O contato nunca vê valores, extratos nem documentos: o aviso diz só o que aconteceu, com um texto fixo.
Nada é enviado por e-mail, SMS ou notificação do celular: o aviso aparece quando o contato abre o app.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from pandora_api.dominio.erros import RespostaInvalida

DIAS_DO_CONVITE = 7
MAXIMO_DE_CONTATOS = 3
INTERVALO_ENTRE_AVISOS = timedelta(hours=1)
"""Um aviso do mesmo tipo, para o mesmo contato, no máximo uma vez neste intervalo."""
TAMANHO_DO_NOME = 40
TAMANHO_DO_CODIGO = 8
ALFABETO_DO_CODIGO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I/L, que se confundem ao ditar


class TipoAviso(StrEnum):
    TRAVA = "trava_noturna"
    """Pediram para desligar a pausa noturna."""
    GOLPE = "golpe"
    """Uma conferência de documento achou sinais de golpe."""
    PEDIDO = "pedido_de_ajuda"
    """A pessoa tocou no botão pedindo contato."""


AVISOS_ESCOLHIVEIS = (TipoAviso.TRAVA, TipoAviso.GOLPE)
"""O pedido de ajuda não é escolhido: só sai quando a própria pessoa toca no botão."""

_TEXTOS = {
    TipoAviso.TRAVA: (
        "{nome} pediu para desligar a pausa noturna. Ela continua ligada durante a espera. "
        "Que tal dar um oi, sem cobrança?"
    ),
    TipoAviso.GOLPE: (
        "{nome} conferiu um documento com sinais de golpe. Converse antes de qualquer pagamento. "
        "Se o Pix já saiu, o banco recebe o pedido de devolução (MED)."
    ),
    TipoAviso.PEDIDO: "{nome} pediu para você entrar em contato.",
}


def texto_do_aviso(tipo: TipoAviso, nome_do_titular: str) -> str:
    return _TEXTOS[tipo].format(nome=nome_do_titular)


class SituacaoVinculo(StrEnum):
    PENDENTE = "pendente"
    """Convite criado, esperando a outra pessoa aceitar."""
    ATIVO = "ativo"
    EXPIRADO = "expirado"
    ENCERRADO = "encerrado"
    """O contato saiu. A pessoa que convidou é quem apaga o registro."""


@dataclass(frozen=True)
class Vinculo:
    id: UUID
    titular_id: UUID
    nome_do_titular: str
    """Como a pessoa quer aparecer nos avisos."""
    nome_do_contato: str
    avisos: tuple[TipoAviso, ...]
    codigo_hash: str
    criado_em: datetime
    expira_em: datetime
    contato_id: UUID | None = None
    aceito_em: datetime | None = None
    encerrado_em: datetime | None = None

    def situacao(self, agora: datetime) -> SituacaoVinculo:
        if self.encerrado_em is not None:
            return SituacaoVinculo.ENCERRADO
        if self.contato_id is not None:
            return SituacaoVinculo.ATIVO
        return SituacaoVinculo.PENDENTE if agora < self.expira_em else SituacaoVinculo.EXPIRADO

    def ocupa_vaga(self, agora: datetime) -> bool:
        return self.situacao(agora) in (SituacaoVinculo.PENDENTE, SituacaoVinculo.ATIVO)

    def recebe(self, tipo: TipoAviso) -> bool:
        return tipo == TipoAviso.PEDIDO or tipo in self.avisos

    def aceitar(self, contato_id: UUID, agora: datetime) -> Vinculo:
        return replace(self, contato_id=contato_id, aceito_em=agora)

    def sair(self, agora: datetime) -> Vinculo:
        """O contato sai: deixa de estar ligado à conta dele e não recebe mais nada."""
        return replace(self, contato_id=None, encerrado_em=agora)


@dataclass(frozen=True)
class Aviso:
    id: UUID
    vinculo_id: UUID
    titular_id: UUID
    destinatario_id: UUID
    tipo: TipoAviso
    nome_do_titular: str
    criado_em: datetime
    lido_em: datetime | None = None

    @property
    def texto(self) -> str:
        return texto_do_aviso(self.tipo, self.nome_do_titular)

    def ler(self, agora: datetime) -> Aviso:
        return self if self.lido_em else replace(self, lido_em=agora)


def limpar_nome(nome: str, rotulo: str) -> str:
    """Só letras, espaços, apóstrofo e hífen: o nome aparece para outra pessoa e não pode levar link,
    telefone nem documento."""
    limpo = " ".join(nome.split())
    if not limpo or len(limpo) > TAMANHO_DO_NOME or not all(c.isalpha() or c in " '-" for c in limpo):
        raise RespostaInvalida(f"{rotulo}: use só letras, com até {TAMANHO_DO_NOME} caracteres.")
    return limpo


def escolher_avisos(avisos: Iterable[TipoAviso]) -> tuple[TipoAviso, ...]:
    pedidos = set(avisos)
    if pedidos - set(AVISOS_ESCOLHIVEIS):
        raise RespostaInvalida("Escolha entre o aviso da pausa noturna e o de golpe.")
    return tuple(t for t in AVISOS_ESCOLHIVEIS if t in pedidos)


def novo_codigo() -> str:
    return "".join(secrets.choice(ALFABETO_DO_CODIGO) for _ in range(TAMANHO_DO_CODIGO))


def hash_do_codigo(codigo: str) -> str:
    """O banco guarda só o resumo do código: quem ler a tabela não consegue aceitar um convite."""
    normalizado = "".join(c for c in codigo.upper() if c.isalnum())
    return hashlib.sha256(normalizado.encode()).hexdigest()
