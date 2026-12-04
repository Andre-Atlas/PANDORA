from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from falsos import AgendadorNaMao, BancoFalso, ClassificadorFalso, ConsultaFalsa, OcrFalso, TaxasFalsas
from fastapi.testclient import TestClient

from pandora_api.adaptadores.deteccao.anomalias import AnomaliasIsolationForest
from pandora_api.adaptadores.deteccao.apostas import DetectorSpa
from pandora_api.adaptadores.http.app import criar_app
from pandora_api.adaptadores.http.conteiner import Agregador, Apoio, Conteiner, Financeiro, Motores, montar
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.adaptadores.persistencia.memoria import (
    AvisosEmMemoria,
    CasaisEmMemoria,
    ConexoesEmMemoria,
    ConsentimentosEmMemoria,
    CustosDoCuidadoEmMemoria,
    DelegacoesEmMemoria,
    DiarioEmMemoria,
    DividasEmMemoria,
    EsperasEmMemoria,
    ExtratosEmMemoria,
    MetasEmMemoria,
    PerfisEmMemoria,
    SessoesEmMemoria,
    SuitabilityEmMemoria,
    TransacoesEmMemoria,
    TravasEmMemoria,
    UsuariosEmMemoria,
    VinculosEmMemoria,
)
from pandora_api.adaptadores.relatorios.dossie_pdf import DossiePdf
from pandora_api.adaptadores.seguranca.scrypt import HasherScrypt
from pandora_api.dominio.citacao import Citacao
from pandora_api.dominio.erros import AssistenteIndisponivel
from pandora_api.dominio.trilha import Etapa, Licao, Opcao, Pergunta, Tema
from pandora_api.portas.assistente import PedidoDeConversa, RespostaElpis


class RelogioParado:
    def __init__(self) -> None:
        self.momento = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)

    def agora(self) -> datetime:
        return self.momento

    def avancar(self, **delta) -> None:
        self.momento += timedelta(**delta)


FONTE = Citacao(
    1, "Lei 14.181/2021", "Art. 104-A", "https://www.planalto.gov.br/x", "O plano pode durar até cinco anos."
)


class LeitorDeDocumentoFalso:
    """O "PDF" de teste é o cabeçalho seguido do texto."""

    def texto(self, conteudo: bytes) -> str:
        return conteudo.removeprefix(b"%PDF-teste\n").decode("utf-8")


class AssistenteFalso:
    """Registra as chamadas e devolve a resposta combinada, ou falha como o serviço fora do ar."""

    def __init__(self) -> None:
        self.chamadas: list[tuple[str, str | None]] = []
        self.preparos: list[str] = []
        self.audios: list = []
        self.fala = ""
        self.anuncio_lido = ""
        self.imagens: list = []
        self.pedidos: list[PedidoDeConversa] = []
        self.resposta = RespostaElpis("O plano dura até cinco anos [1].", False, "falso", (FONTE,))
        self.indisponivel = False

    def responder(self, pergunta: str, contexto: str | None = None) -> RespostaElpis:
        self.chamadas.append((pergunta, contexto))
        if self.indisponivel:
            raise AssistenteIndisponivel("fora do ar")
        return self.resposta

    def preparar(self, pergunta: str) -> None:
        self.preparos.append(pergunta)

    def ler_anuncio(self, imagem) -> str:
        self.imagens.append(imagem)
        if self.indisponivel:
            raise AssistenteIndisponivel("fora do ar")
        return self.anuncio_lido

    def transcrever(self, audio) -> str:
        self.audios.append(audio)
        if self.indisponivel:
            raise AssistenteIndisponivel("fora do ar")
        return self.fala

    def conversar(self, pedido: PedidoDeConversa) -> RespostaElpis:
        self.pedidos.append(pedido)
        if self.indisponivel:
            raise AssistenteIndisponivel("fora do ar")
        return self.resposta


class TrilhaFalsa:
    def etapas(self) -> list[Etapa]:
        perguntas = (
            Pergunta(
                "Qual o prazo máximo do plano de pagamento?",
                (
                    Opcao("Cinco anos", "Certo: o plano vai até cinco anos [1]."),
                    Opcao("Um ano", "Não: um ano é menos do que o limite [1]."),
                    Opcao("Sem prazo", "Não: a lei fixa o prazo [1]."),
                    Opcao("Dez anos", "Não: passa do limite [1]."),
                    Opcao("Dois anos", "Não: é menos do que o limite [1]."),
                ),
                0,
                "Até cinco anos [1].",
                (1,),
            ),
        )
        licao = Licao("rotativo", "Rotativo", "Explicação do rotativo [1].", (1,), (FONTE,), perguntas)
        return [Etapa("rotativo", 3, "Rotativo", 288, "e", None, "espiral", licao)]


class GeradorDeLicoesFalso:
    """Escreve uma lição por tema. Temas em `sem_fonte` não rendem lição, como quando o RAG se abstém."""

    def __init__(self) -> None:
        self.temas: list[Tema] = []
        self.sem_fonte: set[str] = set()
        self.indisponivel = False

    def gerar(self, tema: Tema, licao_id: str) -> Licao | None:
        if self.indisponivel:
            raise AssistenteIndisponivel("fora do ar")
        self.temas.append(tema)
        if tema.id in self.sem_fonte:
            return None
        perguntas = TrilhaFalsa().etapas()[0].licao.perguntas
        return Licao(licao_id, tema.titulo, f"Sobre {tema.titulo} [1].", (1,), (FONTE,), perguntas)


@pytest.fixture
def gerador() -> GeradorDeLicoesFalso:
    return GeradorDeLicoesFalso()


@pytest.fixture
def assistente() -> AssistenteFalso:
    return AssistenteFalso()


@pytest.fixture
def relogio() -> RelogioParado:
    return RelogioParado()


@pytest.fixture
def repos():
    """Todos os repositórios com dado pessoal: o teste de exclusão total confere cada um."""
    return (
        UsuariosEmMemoria(),
        SessoesEmMemoria(),
        ConsentimentosEmMemoria(),
        ExtratosEmMemoria(),
        TransacoesEmMemoria(),
        ConexoesEmMemoria(),
        DividasEmMemoria(),
        PerfisEmMemoria(),
        TravasEmMemoria(),
        MetasEmMemoria(),
        EsperasEmMemoria(),
        SuitabilityEmMemoria(),
        VinculosEmMemoria(),
        AvisosEmMemoria(),
        DiarioEmMemoria(),
    )


@pytest.fixture
def ocr() -> OcrFalso:
    return OcrFalso()


@pytest.fixture
def agendador() -> AgendadorNaMao:
    return AgendadorNaMao()


@pytest.fixture
def banco() -> BancoFalso:
    return BancoFalso()


@pytest.fixture
def taxas() -> TaxasFalsas:
    return TaxasFalsas()


@pytest.fixture(scope="session")
def detector_apostas() -> DetectorSpa:
    return DetectorSpa()


@pytest.fixture
def lojas() -> ConsultaFalsa:
    return ConsultaFalsa()


@pytest.fixture
def conteiner(
    repos, relogio, assistente, ocr, agendador, banco, taxas, detector_apostas, lojas, gerador
) -> Conteiner:
    usuarios, sessoes, consentimentos, extratos, transacoes, conexoes, *dos_motores, vinculos, avisos, diario = repos
    financeiro = Financeiro(
        extratos, transacoes, LeitorPandora(), ClassificadorFalso(), LeitorDeDocumentoFalso(), ocr, agendador
    )
    return montar(
        usuarios,
        sessoes,
        consentimentos,
        HasherScrypt(),
        relogio,
        timedelta(hours=24),
        assistente,
        TrilhaFalsa(),
        financeiro,
        Agregador(conexoes, banco, agendador, aceita_webhook=True, esperar=banco.esperar),
        Motores(*dos_motores, taxas, detector_apostas, AnomaliasIsolationForest(), DossiePdf(), lojas),
        Apoio(vinculos, avisos, diario, CasaisEmMemoria(), DelegacoesEmMemoria(), CustosDoCuidadoEmMemoria()),
        gerador_de_licoes=gerador,
    )


@pytest.fixture
def cliente(conteiner) -> TestClient:
    return TestClient(criar_app(conteiner))


@pytest.fixture
def autenticado(cliente) -> TestClient:
    """Cliente com conta criada e token no cabeçalho."""
    cliente.post("/auth/cadastro", json={"email": "carla@exemplo.com", "senha": "senha-forte-1"})
    token = cliente.post("/auth/sessoes", json={"email": "carla@exemplo.com", "senha": "senha-forte-1"}).json()["token"]
    cliente.headers["Authorization"] = f"Bearer {token}"
    return cliente
