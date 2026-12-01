from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from pandora_api.dominio.citacao import Citacao, OrigemCitacao
from pandora_api.dominio.conversa import Anexo, ContextoDaPessoa, SimulacaoPedida, Verificacao

OrigemResposta = Literal["corpus", "web", "misto"]

__all__ = ["AssistenteElpis", "Citacao", "OrigemCitacao", "OrigemResposta", "PedidoDeConversa", "RespostaElpis"]


@dataclass(frozen=True)
class RespostaElpis:
    texto: str
    abstencao: bool
    modelo: str
    citacoes: tuple[Citacao, ...] = field(default_factory=tuple)
    crise: bool = False
    # Consulta monitorada: de onde vieram as fontes e o aviso que o RAG pede para mostrar.
    origem_resposta: OrigemResposta = "corpus"
    aviso: str | None = None
    # Só nas conversas que passam pelos agentes.
    bloqueio_cvm: bool = False
    agentes: tuple[str, ...] = ()
    transcricao: str | None = None
    """O que foi entendido do áudio, já sem dado pessoal."""
    resumo_falado: str = ""
    audio_wav: bytes | None = field(default=None, repr=False)
    verificacao: Verificacao | None = None
    pode_contestar_pix: bool = False
    """Há golpe em Pix relatado ou indicado: vale oferecer os dados para o pedido de devolução."""
    simulacao: SimulacaoPedida | None = None
    """Preenchida por quem calcula (a aplicação), nunca pelo assistente."""
    simulou_troca: bool = False
    """A resposta leva a conta da troca de dívida. Preenchido pela aplicação."""
    contatos_avisados: int = 0
    """Contatos de confiança que ficaram sabendo de um sinal de golpe. Preenchido pela aplicação."""


@dataclass(frozen=True)
class PedidoDeConversa:
    mensagem: str = ""
    contexto: ContextoDaPessoa | None = None
    anexo: Anexo | None = None
    linha_digitavel: str | None = None
    qrcode_pix: str | None = None
    gerar_audio: bool = False
    audio: Anexo | None = None
    """A fala que acompanha um arquivo: foto ou PDF em `anexo`, a pergunta gravada aqui."""


class AssistenteElpis(Protocol):
    """Quem responde com fontes. A implementação real chama o serviço do RAG."""

    def responder(self, pergunta: str, contexto: str | None = None) -> RespostaElpis:
        """Uma pergunta solta, sobre as fontes. Não leva nada sobre a pessoa."""
        ...

    def conversar(self, pedido: PedidoDeConversa) -> RespostaElpis:
        """A conversa pelos agentes, com os números da pessoa e o que ela anexou."""
        ...

    def preparar(self, pergunta: str) -> None:
        """Adianta a busca de uma pergunta ainda em digitação. Falha aqui é ignorada: é só ganho de tempo."""
        ...

    def transcrever(self, audio: Anexo) -> str:
        """O que foi dito, sem dado pessoal e sem passar pelo modelo de linguagem. Nada é guardado."""
        ...

    def ler_anuncio(self, imagem: Anexo) -> str:
        """O texto visível num print de anúncio, como dado não confiável e sem dado pessoal, exceto o CNPJ.
        Nada é guardado."""
        ...
