"""O que acompanha uma conversa com a Elpis: anexos, os números da pessoa e a conferência de documentos."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from pandora_api.dominio.antecipacao import Antecipacao
from pandora_api.dominio.apostas import ResumoDeApostas
from pandora_api.dominio.cartao import SimulacaoDoMinimo
from pandora_api.dominio.cuidado import CustosDoCuidado, DescontoRecorrente
from pandora_api.dominio.divida import DividaAnalisada, Serie
from pandora_api.dominio.erros import ArquivoGrandeDemais, RespostaInvalida
from pandora_api.dominio.folego import Folego
from pandora_api.dominio.maiores_gastos import MaioresGastos
from pandora_api.dominio.orcamento import Orcamento
from pandora_api.dominio.plano import PlanoCalculado
from pandora_api.dominio.reserva import SimulacaoDeReserva, degraus
from pandora_api.dominio.troca import Troca

TAMANHO_MAXIMO_DO_ANEXO = 5 * 1024 * 1024
FORMATOS_ACEITOS = "Envie uma foto ou print (PNG, JPG ou WEBP), um PDF ou um áudio."


class TipoDeAnexo(StrEnum):
    IMAGEM = "imagem"
    PDF = "pdf"
    AUDIO = "audio"


@dataclass(frozen=True)
class Anexo:
    """Um arquivo enviado na conversa. Vive só durante o pedido: nunca é guardado nem registrado (RNF01)."""

    tipo: TipoDeAnexo
    nome: str
    mime_type: str
    conteudo: bytes = field(repr=False)


_ASSINATURAS: tuple[tuple[int, bytes, TipoDeAnexo, str], ...] = (
    (0, b"%PDF-", TipoDeAnexo.PDF, "application/pdf"),
    (0, b"\x89PNG\r\n\x1a\n", TipoDeAnexo.IMAGEM, "image/png"),
    (0, b"\xff\xd8\xff", TipoDeAnexo.IMAGEM, "image/jpeg"),
    (8, b"WEBP", TipoDeAnexo.IMAGEM, "image/webp"),
    (8, b"WAVE", TipoDeAnexo.AUDIO, "audio/wav"),
    (0, b"OggS", TipoDeAnexo.AUDIO, "audio/ogg"),
    (0, b"\x1a\x45\xdf\xa3", TipoDeAnexo.AUDIO, "audio/webm"),
    (4, b"ftyp", TipoDeAnexo.AUDIO, "audio/mp4"),
    (0, b"ID3", TipoDeAnexo.AUDIO, "audio/mpeg"),
    (0, b"\xff\xfb", TipoDeAnexo.AUDIO, "audio/mpeg"),
    (0, b"\xff\xf3", TipoDeAnexo.AUDIO, "audio/mpeg"),
)
_MARCAS_DE_FOTO_HEIF = (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif")
"""Fotos HEIC/AVIF usam o mesmo recipiente `ftyp` do áudio MP4, mas ainda não são lidas."""


def identificar_anexo(nome: str, conteudo: bytes) -> Anexo:
    """O tipo vem do conteúdo, não do nome nem do que o navegador declarou."""
    if len(conteudo) > TAMANHO_MAXIMO_DO_ANEXO:
        raise ArquivoGrandeDemais(TAMANHO_MAXIMO_DO_ANEXO)
    if conteudo[4:8] == b"ftyp" and conteudo[8:12] in _MARCAS_DE_FOTO_HEIF:
        raise RespostaInvalida(FORMATOS_ACEITOS)
    for inicio, assinatura, tipo, mime in _ASSINATURAS:
        if conteudo[inicio : inicio + len(assinatura)] == assinatura:
            return Anexo(tipo, (nome or "arquivo")[-128:], mime, conteudo)
    raise RespostaInvalida(FORMATOS_ACEITOS)


@dataclass(frozen=True)
class SimulacaoPedida:
    """O que a mensagem pediu para simular, já calculado: um cenário por prazo (RF14)."""

    aporte_mensal_centavos: int
    valor_inicial_centavos: int
    cenarios: tuple[SimulacaoDeReserva, ...]


@dataclass(frozen=True)
class DescontosNaConversa:
    """Descontos que se repetem no benefício, de quem pergunta ou de quem ela cuida (só se a titular mostra)."""

    de: str | None
    """`None` quando é a conta de quem pergunta; senão, o nome de quem ela cuida."""
    descontos: tuple[DescontoRecorrente, ...]

    @property
    def mensal_centavos(self) -> int:
        return sum(d.valor_centavos for d in self.descontos)

    @property
    def total_centavos(self) -> int:
        return sum(d.total_centavos for d in self.descontos)

    @property
    def meses(self) -> int:
        return max((d.meses for d in self.descontos), default=0)


@dataclass(frozen=True)
class ContextoDaPessoa:
    """Os números de quem pergunta, já calculados pelos motores. Quem responde só os repete (RNF03).

    Cada parte é opcional: o que não há como medir fica de fora, nunca vira zero.
    """

    orcamento: Orcamento | None = None
    dividas: tuple[DividaAnalisada, ...] = ()
    avalanche: PlanoCalculado | None = None
    bola_de_neve: PlanoCalculado | None = None
    apostas: ResumoDeApostas | None = None
    taxas: tuple[Serie, ...] = ()
    """Séries do Banco Central: dado público, vai mesmo sem consentimento."""
    simulacao: SimulacaoPedida | None = None
    """Feita com os valores da própria mensagem: não usa dado guardado, vai mesmo sem consentimento."""
    troca: Troca | None = None
    """A conta de trocar as dívidas caras por um empréstimo, quando a mensagem pergunta isso."""
    minimo: SimulacaoDoMinimo | None = None
    """O que acontece pagando só o mínimo, com os valores que a própria mensagem traz."""
    minimo_sem_valor: bool = False
    folego: Folego | None = None
    folego_sem_dados: bool = False
    """Perguntou quanto tempo o dinheiro dura e falta saber quanto há ou quanto custa o mês."""
    cuidado: CustosDoCuidado | None = None
    """O que a pessoa marcou como custo do cuidado de alguém, quando a mensagem pergunta quanto custa."""
    cuidado_sem_marcas: bool = False
    descontos: DescontosNaConversa | None = None
    """Descontos no benefício, quando a mensagem fala deles e a conta (ou a delegação) os mostra."""
    palavra_da_familia: bool | None = None
    """A família combinou uma palavra (o app não a guarda). Só vai quando alguém pede dinheiro em nome de outro."""
    dica_da_palavra: str | None = None
    antecipacao: Antecipacao | None = None
    antecipacao_sem_divida: bool = False
    """Perguntou como sair do parcelamento e não há dívida parcelada cadastrada."""
    """A pergunta é sobre pagar o mínimo, mas não diz o valor da fatura."""
    gastos: MaioresGastos | None = None
    """Os maiores gastos por categoria, quando a mensagem pergunta para onde vai o dinheiro."""
    gastos_sem_dados: bool = False
    """Perguntou dos maiores gastos e ainda não há extrato (ou consentimento) para a conta."""

    @property
    def parcelas_centavos(self) -> int:
        return sum(a.divida.parcela_mensal_centavos or 0 for a in self.dividas if a.divida.saldo_centavos)

    @property
    def sobra_para_poupar_centavos(self) -> int:
        """A folga menos as parcelas, limitada ao que de fato sobrou nos últimos meses."""
        if not self.orcamento:
            return 0
        pela_folga = self.orcamento.folga_centavos - self.parcelas_centavos
        if self.orcamento.sobra_centavos is not None:
            pela_folga = min(pela_folga, self.orcamento.sobra_centavos)
        return max(0, pela_folga)

    @property
    def meta_de_reserva_centavos(self) -> int:
        """O último degrau da reserva: o mesmo da tela de reserva (RF14)."""
        essencial = self.orcamento.minimo_existencial_centavos if self.orcamento else 0
        return degraus(essencial, 0)[-1].valor_centavos if essencial else 0


class Veredito(StrEnum):
    PARE = "pare"
    SEM_INDICIOS = "sem_indicios"
    """Foi lido e nada conhecido de golpe apareceu. Não é garantia de que o documento é verdadeiro."""
    NAO_LIDO = "nao_lido"


@dataclass(frozen=True)
class BoletoConferido:
    suspeito: bool
    motivos: tuple[str, ...]
    codigo_banco: str | None
    valor_centavos: int | None
    linha_valida: bool


@dataclass(frozen=True)
class PixConferido:
    suspeito: bool
    motivos: tuple[str, ...]
    tipo_chave: str | None
    valor_centavos: int | None
    recebedor: str | None


@dataclass(frozen=True)
class Verificacao:
    """O que se conseguiu conferir num boleto, print ou código Pix (RF08)."""

    lido: bool
    fraude: bool
    motivos: tuple[str, ...]
    sinais: tuple[str, ...]
    boleto: BoletoConferido | None
    pix: PixConferido | None
    instrucao_oculta_bloqueada: bool
    roteiro_med: tuple[str, ...]
    prazo_med_dias: int
    id_fim_a_fim: str | None = None
    """Identificador do Pix lido no comprovante; o banco usa para localizar a transação no MED."""

    @property
    def veredito(self) -> Veredito:
        if self.fraude:
            return Veredito.PARE
        return Veredito.SEM_INDICIOS if self.lido else Veredito.NAO_LIDO
