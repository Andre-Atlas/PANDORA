from __future__ import annotations

from uuid import UUID

from pandora_api.aplicacao.contexto import ContextoDaConversa
from pandora_api.dominio.conversa import Anexo
from pandora_api.dominio.crise import detecta_crise
from pandora_api.dominio.erros import AssistenteIndisponivel, RespostaInvalida
from pandora_api.portas.assistente import AssistenteElpis, PedidoDeConversa, RespostaElpis

MENSAGEM_CRISE = (
    "Sinto muito que esteja tão pesado. Você não precisa passar por isso sozinho. "
    "Se pensa em se machucar, ligue agora para o CVV no 188 (24 horas, gratuito) ou para o SAMU no 192. "
    "Deixei os contatos de apoio na tela. Quando quiser, a gente volta às dívidas, no seu ritmo."
)
PEDIDO_DE_VERIFICACAO = "Analise este boleto ou print que recebi e diga se há sinais de golpe."


def _acolhimento(transcricao: str | None = None) -> RespostaElpis:
    return RespostaElpis(MENSAGEM_CRISE, abstencao=True, modelo="regra-crise", crise=True, transcricao=transcricao)


class Chat:
    def __init__(self, assistente: AssistenteElpis, contexto: ContextoDaConversa) -> None:
        self._assistente = assistente
        self._contexto = contexto

    def conversar(
        self, usuario_id: UUID, mensagem: str = "", anexo: Anexo | None = None, gerar_audio: bool = False
    ) -> RespostaElpis:
        if not mensagem.strip() and anexo is None:
            raise RespostaInvalida("Escreva uma mensagem ou envie um arquivo.")
        if detecta_crise(mensagem):
            # Em crise, a prioridade é o acolhimento e os contatos: nada de buscar fontes nem chamar o modelo.
            return _acolhimento()
        resposta = self._assistente.conversar(
            PedidoDeConversa(mensagem, self._contexto.montar(usuario_id), anexo, gerar_audio=gerar_audio)
        )
        # A mensagem falada só é conhecida depois da transcrição: confere de novo.
        if not resposta.crise and detecta_crise(resposta.transcricao or ""):
            return _acolhimento(resposta.transcricao)
        return resposta

    def preparar(self, pergunta: str) -> None:
        """Leva ao RAG o que a pessoa digitou até agora, sem nada sobre ela. Crise não sai daqui."""
        if not detecta_crise(pergunta):
            self._assistente.preparar(pergunta)

    def verificar(
        self, anexo: Anexo | None = None, linha_digitavel: str | None = None, qrcode_pix: str | None = None
    ) -> RespostaElpis:
        """Confere um documento. Não leva nada sobre a pessoa: só o que ela mandou para olhar."""
        linha, pix = (linha_digitavel or "").strip() or None, (qrcode_pix or "").strip() or None
        if anexo is None and linha is None and pix is None:
            raise RespostaInvalida("Envie a foto ou o PDF, a linha digitável do boleto ou o código Pix.")
        resposta = self._assistente.conversar(
            PedidoDeConversa(PEDIDO_DE_VERIFICACAO, anexo=anexo, linha_digitavel=linha, qrcode_pix=pix)
        )
        if resposta.verificacao is None:
            raise AssistenteIndisponivel("o RAG não devolveu a conferência")
        return resposta
