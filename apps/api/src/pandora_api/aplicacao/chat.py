from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from pandora_api.aplicacao.contatos import Contatos
from pandora_api.aplicacao.contexto import ContextoDaConversa
from pandora_api.aplicacao.pessoa import Reserva
from pandora_api.dominio.antecipacao import (
    Antecipacao,
    escolher_divida,
    pedido_de_antecipacao,
    pergunta_de_antecipacao,
    simular_antecipacao,
)
from pandora_api.dominio.cartao import (
    SERIE_DO_ROTATIVO,
    PedidoDeMinimo,
    SimulacaoDoMinimo,
    pedido_de_minimo,
    simular_minimo,
)
from pandora_api.dominio.conversa import Anexo, ContextoDaPessoa, SimulacaoPedida, TipoDeAnexo
from pandora_api.dominio.crise import detecta_crise
from pandora_api.dominio.cuidado import (
    pedido_de_dinheiro_em_nome_de_alguem,
    pergunta_de_custo_do_cuidado,
    pergunta_de_desconto_no_beneficio,
)
from pandora_api.dominio.erros import (
    AssistenteIndisponivel,
    DadosInsuficientes,
    RespostaInvalida,
    TaxasIndisponiveis,
)
from pandora_api.dominio.folego import pergunta_de_folego
from pandora_api.dominio.maiores_gastos import pergunta_de_maiores_gastos
from pandora_api.dominio.pedido_de_simulacao import PedidoDeSimulacao, pedido_de_simulacao
from pandora_api.dominio.pedido_de_troca import pede_troca
from pandora_api.dominio.troca import PedidoDeTroca, Troca, simular_troca
from pandora_api.dominio.vinculo import TipoAviso
from pandora_api.portas.assistente import AssistenteElpis, PedidoDeConversa, RespostaElpis

MENSAGEM_CRISE = (
    "Sinto muito que esteja tão pesado. Você não precisa passar por isso sem apoio. "
    "Se pensa em se machucar, ligue agora para o CVV no 188 (24 horas, gratuito) ou para o SAMU no 192. "
    "Deixei os contatos de apoio na tela. Quando quiser, a gente volta às dívidas, no seu ritmo."
)
PEDIDO_DE_VERIFICACAO = "Analise este boleto ou print que recebi e diga se há sinais de golpe."

_log = logging.getLogger(__name__)


def _acolhimento(transcricao: str | None = None) -> RespostaElpis:
    return RespostaElpis(MENSAGEM_CRISE, abstencao=True, modelo="regra-crise", crise=True, transcricao=transcricao)


def _trocar(contexto: ContextoDaPessoa) -> Troca | None:
    """Só com as dívidas que a conversa já pode ver, e com a taxa do consignado que a pessoa tem."""
    try:
        return simular_troca(contexto.dividas, PedidoDeTroca())
    except DadosInsuficientes:
        return None


def _antecipar(contexto: ContextoDaPessoa, mensagem: str) -> Antecipacao | None:
    """Só com a dívida parcelada mais cara que a conversa já pode ver e com o que a própria mensagem traz."""
    pedido = pedido_de_antecipacao(mensagem)
    escolhida = escolher_divida(contexto.dividas) if pedido else None
    return simular_antecipacao(escolhida, pedido) if pedido and escolhida else None


def _pagando_o_minimo(contexto: ContextoDaPessoa, pedido: PedidoDeMinimo | None) -> SimulacaoDoMinimo | None:
    """Só com o valor da fatura que a própria mensagem traz, e com a taxa média do Banco Central."""
    taxa = next((s for s in contexto.taxas if s.codigo == SERIE_DO_ROTATIVO), None)
    if pedido is None or pedido.fatura_centavos is None or taxa is None:
        return None
    return simular_minimo(pedido.fatura_centavos, taxa.valor, taxa.data, pedido.minimo_centavos)


class Chat:
    def __init__(
        self, assistente: AssistenteElpis, contexto: ContextoDaConversa, reserva: Reserva, contatos: Contatos
    ) -> None:
        self._assistente = assistente
        self._contexto = contexto
        self._reserva = reserva
        self._contatos = contatos

    def conversar(
        self,
        usuario_id: UUID,
        mensagem: str = "",
        anexo: Anexo | None = None,
        gerar_audio: bool = False,
        audio: Anexo | None = None,
        ao_parcial: Callable[[str, str], None] | None = None,
    ) -> RespostaElpis:
        """`audio` é a fala que acompanha uma foto ou um PDF; um áudio sozinho vem em `anexo`.

        Com `ao_parcial`, o rascunho da resposta chega enquanto o modelo escreve (ver `conversar_em_fluxo` do
        assistente); a resposta devolvida no fim é a que vale e substitui o rascunho."""
        if not mensagem.strip() and anexo is None:
            raise RespostaInvalida("Escreva uma mensagem ou envie um arquivo.")
        if detecta_crise(mensagem):
            # Em crise, a prioridade é o acolhimento e os contatos: nada de buscar fontes nem chamar o modelo.
            return _acolhimento()
        base = self._contexto.montar(usuario_id)
        contexto = self._com_contas(usuario_id, base, mensagem)
        pedido = PedidoDeConversa(mensagem, contexto, anexo, gerar_audio=gerar_audio, audio=audio)
        em_fluxo = getattr(self._assistente, "conversar_em_fluxo", None)
        if ao_parcial is not None and em_fluxo is not None:
            resposta = em_fluxo(pedido, ao_parcial)
        else:
            resposta = self._assistente.conversar(pedido)
        # A mensagem falada só é conhecida depois da transcrição: confere de novo.
        if not resposta.crise and detecta_crise(resposta.transcricao or ""):
            return _acolhimento(resposta.transcricao)
        falada = resposta.transcricao
        if contexto == base and falada and not resposta.crise:
            # O pedido veio na fala: só agora há o que calcular, e a resposta é refeita com os números.
            escrito = f"{mensagem.strip()} {falada}".strip()
            contexto = self._com_contas(usuario_id, base, escrito)
            if contexto != base:
                if ao_parcial is not None:
                    ao_parcial("reinicio", "")  # o rascunho era da resposta sem os números
                arquivo = None if anexo is not None and anexo.tipo == TipoDeAnexo.AUDIO else anexo
                resposta = self._assistente.conversar(
                    PedidoDeConversa(escrito, contexto, arquivo, gerar_audio=gerar_audio)
                )
                resposta = replace(resposta, transcricao=falada)
        resposta = replace(
            resposta,
            simulacao=None if resposta.crise else contexto.simulacao,
            simulou_troca=not resposta.crise and contexto.troca is not None,
        )
        return self._avisar_golpe(usuario_id, resposta)

    def _avisar_golpe(self, usuario_id: UUID, resposta: RespostaElpis) -> RespostaElpis:
        """Sinal de golpe num documento: quem a pessoa escolheu fica sabendo, sem ver o documento."""
        if resposta.verificacao is None or not resposta.verificacao.fraude:
            return resposta
        return replace(resposta, contatos_avisados=self._contatos.avisar_sem_falhar(usuario_id, TipoAviso.GOLPE))

    def _com_contas(self, usuario_id: UUID, contexto: ContextoDaPessoa, texto: str) -> ContextoDaPessoa:
        """O que a mensagem pede para calcular. A conta é dos motores: o modelo só repete os números."""
        minimo = pedido_de_minimo(texto)
        pede_folego = pergunta_de_folego(texto)
        folego = self._contexto.folego(usuario_id) if pede_folego else None
        pede_custo = pergunta_de_custo_do_cuidado(texto)
        custos = self._contexto.custos_do_cuidado(usuario_id) if pede_custo else None
        pede_descontos = pergunta_de_desconto_no_beneficio(texto)
        descontos = self._contexto.descontos_no_beneficio(usuario_id) if pede_descontos else None
        pede_palavra = pedido_de_dinheiro_em_nome_de_alguem(texto)
        palavra, dica = self._contexto.palavra_da_familia(usuario_id) if pede_palavra else (None, None)
        antecipacao = _antecipar(contexto, texto)
        pede_gastos = pergunta_de_maiores_gastos(texto)
        gastos = self._contexto.maiores_gastos(usuario_id) if pede_gastos else None
        return replace(
            contexto,
            simulacao=self._simular(pedido_de_simulacao(texto)),
            troca=_trocar(contexto) if pede_troca(texto) else None,
            minimo=_pagando_o_minimo(contexto, minimo),
            minimo_sem_valor=minimo is not None and minimo.fatura_centavos is None,
            folego=folego,
            folego_sem_dados=pede_folego and folego is None,
            cuidado=custos,
            cuidado_sem_marcas=pede_custo and custos is None,
            descontos=descontos,
            palavra_da_familia=palavra,
            dica_da_palavra=dica,
            antecipacao=antecipacao,
            antecipacao_sem_divida=pergunta_de_antecipacao(texto) and antecipacao is None,
            gastos=gastos,
            gastos_sem_dados=pede_gastos and gastos is None,
        )

    def _simular(self, pedido: PedidoDeSimulacao | None) -> SimulacaoPedida | None:
        if pedido is None:
            return None
        try:
            cenarios = tuple(
                self._reserva.simular(pedido.aporte_mensal_centavos, meses, pedido.valor_inicial_centavos)
                for meses in pedido.prazos_em_meses
            )
        except TaxasIndisponiveis:
            _log.warning("conversa sem simulação: séries do Banco Central indisponíveis")
            return None
        if not any(c.classes for c in cenarios):
            return None
        return SimulacaoPedida(pedido.aporte_mensal_centavos, pedido.valor_inicial_centavos, cenarios)

    def preparar(self, pergunta: str) -> None:
        """Leva ao RAG o que a pessoa digitou até agora, sem nada sobre ela. Crise não sai daqui."""
        if not detecta_crise(pergunta):
            self._assistente.preparar(pergunta)

    def verificar(
        self,
        usuario_id: UUID,
        anexo: Anexo | None = None,
        linha_digitavel: str | None = None,
        qrcode_pix: str | None = None,
    ) -> RespostaElpis:
        """Confere um documento. Ao assistente não vai nada sobre a pessoa: só o que ela mandou para olhar."""
        linha, pix = (linha_digitavel or "").strip() or None, (qrcode_pix or "").strip() or None
        if anexo is None and linha is None and pix is None:
            raise RespostaInvalida("Envie a foto ou o PDF, a linha digitável do boleto ou o código Pix.")
        resposta = self._assistente.conversar(
            PedidoDeConversa(PEDIDO_DE_VERIFICACAO, anexo=anexo, linha_digitavel=linha, qrcode_pix=pix)
        )
        if resposta.verificacao is None:
            raise AssistenteIndisponivel("o RAG não devolveu a conferência")
        return self._avisar_golpe(usuario_id, resposta)
