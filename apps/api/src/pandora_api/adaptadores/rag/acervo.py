"""Modo de consulta: quando a Elpis (RAG com o modelo) não responde, a API procura no acervo copiado para o
próprio banco e mostra os trechos oficiais, sem texto gerado.

A cópia é feita por `scripts/exportar_acervo.py`. Só há fontes oficiais nela, nada sobre pessoas.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Protocol

from pandora_api.adaptadores.http.monitoramento import registrar_evento
from pandora_api.adaptadores.persistencia.postgres import BancoPostgres
from pandora_api.dominio.citacao import Citacao
from pandora_api.dominio.conversa import Anexo
from pandora_api.dominio.erros import AssistenteIndisponivel
from pandora_api.portas.assistente import AssistenteElpis, PedidoDeConversa, RespostaElpis

MODELO_DO_ACERVO = "acervo"
VALIDADE_DA_SONDA_S = 30.0
TRECHOS_POR_RESPOSTA = 3
TAMANHO_DO_TRECHO = 400

ABERTURA = (
    "Estou em modo de consulta: não consegui usar o modelo agora, então não vou explicar com as minhas "
    "palavras. Separei trechos das fontes oficiais sobre a sua pergunta:"
)
SEM_TRECHOS = (
    "Estou em modo de consulta, sem o modelo, e não achei no acervo um trecho sobre isso. "
    "Tente com outras palavras ou pergunte de novo mais tarde."
)


@dataclass(frozen=True)
class TrechoDoAcervo:
    norma: str
    artigo: str | None
    link: str
    texto: str
    pagina: int | None = None
    ressalva: str | None = None
    data_coleta: str | None = None


class Acervo(Protocol):
    def buscar(self, pergunta: str, k: int) -> list[TrechoDoAcervo]: ...


class Principal(AssistenteElpis, Protocol):
    def vivo(self) -> bool: ...


def normalizar(texto: str) -> str:
    """Minúsculas e sem acento, dos dois lados da busca: quem escreve sem acento também encontra."""
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in sem_acento if not unicodedata.combining(c))


# Palavras de pergunta que não dizem o assunto: sozinhas, puxavam trechos sem relação.
_DE_PERGUNTA = frozenset("qual quais como quando onde posso pode podem quero devo faco fazer sobre melhor".split())
# A palavra de quem pergunta raramente é a da lei.
_NA_LEI = (
    ("penhor", "impenhoraveis impenhorabilidade"),
    ("golpe", "fraude devolucao"),
    ("contest", "devolucao contestacao"),
    ("aposta", "bets"),
    ("nome sujo", "negativacao inadimplentes"),
)


def termos_de_busca(pergunta: str) -> str:
    texto = normalizar(pergunta)
    palavras = [p for p in re.findall(r"\w+", texto) if p not in _DE_PERGUNTA]
    palavras += [extra for marca, extra in _NA_LEI if marca in texto]
    return " ".join(palavras)


class AcervoPostgres:
    # A pergunta vira uma lista de termos com OU (com E, uma frase comum não acha nada), e só conta o trecho
    # que casa com pelo menos dois deles, ou com o único que houver.
    _BUSCA = """
        WITH termos AS (
            SELECT lexeme FROM unnest(to_tsvector('portuguese', %(pergunta)s))
        ), consulta AS (
            SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS q, count(*) AS total FROM termos
        )
        SELECT a.norma, a.artigo, a.link, a.texto, a.pagina, a.ressalva, a.data_coleta
        FROM acervo_trecho a, consulta c
        WHERE c.total > 0 AND a.tsv @@ c.q
          AND (SELECT count(*) FROM termos t WHERE a.tsv @@ quote_literal(t.lexeme)::tsquery) >= least(c.total, 2)
        -- lei e resolução antes de cartilha e estudo quando casam parecido
        ORDER BY ts_rank_cd(a.tsv, c.q, 1) * CASE WHEN a.norma ~ '^(Lei|Código|Resolução|Decreto)' THEN 2 ELSE 1 END
            DESC, a.id
        LIMIT %(k)s
    """

    def __init__(self, banco: BancoPostgres) -> None:
        self._banco = banco

    def buscar(self, pergunta: str, k: int) -> list[TrechoDoAcervo]:
        with self._banco.conexao() as con:
            linhas = con.execute(self._BUSCA, {"pergunta": termos_de_busca(pergunta), "k": k}).fetchall()
        return [TrechoDoAcervo(**linha) for linha in linhas]


class AssistenteComReserva:
    """O assistente de sempre, com o acervo por baixo. O que precisa de modelo para existir (ler foto, ouvir
    áudio, conferir documento) continua respondendo "indisponível"."""

    def __init__(
        self, principal: Principal, acervo: Acervo, segundos: Callable[[], float] = monotonic
    ) -> None:
        self._principal = principal
        self._acervo = acervo
        self._segundos = segundos
        self._sonda: tuple[float, bool] | None = None

    def responder(self, pergunta: str, contexto: str | None = None) -> RespostaElpis:
        return self._tentar(lambda: self._principal.responder(pergunta, contexto), pergunta)

    def conversar(self, pedido: PedidoDeConversa) -> RespostaElpis:
        return self._tentar(lambda: self._principal.conversar(pedido), _pergunta_do(pedido))

    def conversar_em_fluxo(self, pedido: PedidoDeConversa, ao_parcial: Callable[[str, str], None]) -> RespostaElpis:
        em_fluxo = getattr(self._principal, "conversar_em_fluxo", None)
        if em_fluxo is None:
            return self.conversar(pedido)

        def chamar() -> RespostaElpis:
            try:
                return em_fluxo(pedido, ao_parcial)
            except AssistenteIndisponivel:
                ao_parcial("reinicio", "")  # o rascunho ficou pela metade
                raise

        return self._tentar(chamar, _pergunta_do(pedido))

    def preparar(self, pergunta: str) -> None:
        if self._no_ar():
            self._principal.preparar(pergunta)

    def transcrever(self, audio: Anexo) -> str:
        return self._principal.transcrever(audio)

    def ler_anuncio(self, imagem: Anexo) -> str:
        return self._principal.ler_anuncio(imagem)

    def _tentar(self, chamar: Callable[[], RespostaElpis], pergunta: str) -> RespostaElpis:
        falha = AssistenteIndisponivel("o RAG não está no ar")
        if self._no_ar():
            try:
                return chamar()
            except AssistenteIndisponivel as exc:
                self._sonda = None
                falha = exc
        if not pergunta:
            raise falha
        trechos = self._acervo.buscar(pergunta, TRECHOS_POR_RESPOSTA)
        registrar_evento("modo_de_consulta", logging.WARNING, trechos=len(trechos))
        return _resposta_do_acervo(trechos)

    def _no_ar(self) -> bool:
        agora = self._segundos()
        if self._sonda is None or agora - self._sonda[0] > VALIDADE_DA_SONDA_S:
            self._sonda = (agora, self._principal.vivo())
        return self._sonda[1]


def _pergunta_do(pedido: PedidoDeConversa) -> str:
    """Vazia quando o pedido depende de ler um arquivo ou conferir um documento: isso o acervo não faz."""
    if pedido.linha_digitavel or pedido.qrcode_pix or pedido.anexo is not None or pedido.audio is not None:
        return ""
    return pedido.mensagem.strip()


def _resposta_do_acervo(trechos: list[TrechoDoAcervo]) -> RespostaElpis:
    if not trechos:
        return RespostaElpis(texto=SEM_TRECHOS, abstencao=True, modelo=MODELO_DO_ACERVO)
    citacoes = tuple(
        Citacao(
            n, t.norma, t.artigo, t.link, t.texto[:TAMANHO_DO_TRECHO], t.pagina, t.ressalva, data_coleta=t.data_coleta
        )
        for n, t in enumerate(trechos, start=1)
    )
    linhas = [f"• {c.norma}{f', {c.artigo}' if c.artigo else ''} [{c.n}]" for c in citacoes]
    return RespostaElpis(
        texto="\n".join([ABERTURA, *linhas]), abstencao=False, modelo=MODELO_DO_ACERVO, citacoes=citacoes
    )
