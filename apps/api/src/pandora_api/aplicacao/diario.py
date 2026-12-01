"""Diário de humor (RF15). Dado sensível: pede consentimento próprio, não vai à Elpis nem aos contatos."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.dominio.apostas import e_aposta
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.conversa import Anexo, TipoDeAnexo
from pandora_api.dominio.crise import detecta_crise
from pandora_api.dominio.erros import ConsentimentoNecessario, RegistroNaoEncontrado, RespostaInvalida
from pandora_api.dominio.humor import (
    NIVEIS,
    CausaDoHumor,
    OrigemDoRegistro,
    RegistroDeHumor,
    SituacaoDaComparacao,
    comparar,
    sugerir_humor,
)
from pandora_api.portas.assistente import AssistenteElpis
from pandora_api.portas.motores import DetectorDeApostas
from pandora_api.portas.repositorios import RepositorioDiario, RepositorioTransacoes
from pandora_api.portas.servicos import Relogio

REGISTROS_NA_LISTA = 60


@dataclass(frozen=True)
class SugestaoDaFala:
    transcricao: str
    humor: int | None = None
    causa: CausaDoHumor | None = None
    crise: bool = False


class Diario:
    def __init__(
        self,
        repositorio: RepositorioDiario,
        transacoes: RepositorioTransacoes,
        detector_apostas: DetectorDeApostas,
        assistente: AssistenteElpis,
        consentimentos: Consentimentos,
        relogio: Relogio,
    ) -> None:
        self._repo = repositorio
        self._transacoes = transacoes
        self._detector = detector_apostas
        self._assistente = assistente
        self._consentimentos = consentimentos
        self._relogio = relogio

    def consentido(self, usuario_id: UUID) -> bool:
        return self._tem(usuario_id, Finalidade.DIARIO_DE_HUMOR)

    def registrar(
        self,
        usuario_id: UUID,
        humor: int,
        causa: CausaDoHumor | None = None,
        origem: OrigemDoRegistro = OrigemDoRegistro.TOQUE,
    ) -> RegistroDeHumor:
        self._consentimentos.exigir(usuario_id, Finalidade.DIARIO_DE_HUMOR)
        if humor not in NIVEIS:
            raise RespostaInvalida("O humor vai de 1 (muito mal) a 5 (muito bem).")
        registro = RegistroDeHumor(uuid4(), usuario_id, humor, self._relogio.agora(), origem, causa)
        self._repo.salvar(registro)
        return registro

    def listar(self, usuario_id: UUID) -> list[RegistroDeHumor]:
        """Ver e apagar o que é seu não depende de consentimento."""
        return self._todos(usuario_id)[:REGISTROS_NA_LISTA]

    def apagar(self, usuario_id: UUID, registro_id: UUID) -> None:
        if self._repo.por_id(usuario_id, registro_id) is None:
            raise RegistroNaoEncontrado()
        self._repo.remover(usuario_id, registro_id)

    def apagar_tudo(self, usuario_id: UUID) -> None:
        self._repo.apagar_do_usuario(usuario_id)

    def comparacao(self, usuario_id: UUID) -> SituacaoDaComparacao | None:
        """`None` sem os dois consentimentos: a conta cruza o diário com os extratos."""
        if not (self.consentido(usuario_id) and self._tem(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)):
            return None
        registros = self._todos(usuario_id)
        if not registros:
            return SituacaoDaComparacao(None)
        # O dia seguinte entra por causa da noite que vira o mês e do último dia que o extrato cobre.
        um_dia = timedelta(days=1)
        meses = sorted({f"{d:%Y-%m}" for r in registros for d in (r.dia, r.dia + um_dia)})
        return comparar(
            registros,
            self._transacoes.dos_meses(usuario_id, meses),
            lambda t: e_aposta(t, self._detector) is not None,
        )

    def sugerir(self, usuario_id: UUID, audio: Anexo) -> SugestaoDaFala:
        """Ouve, sugere e esquece: nada é guardado até a pessoa confirmar."""
        self._consentimentos.exigir(usuario_id, Finalidade.DIARIO_DE_HUMOR)
        if audio.tipo != TipoDeAnexo.AUDIO:
            raise RespostaInvalida("Envie um áudio.")
        transcricao = self._assistente.transcrever(audio).strip()
        if detecta_crise(transcricao):
            return SugestaoDaFala(transcricao, crise=True)
        humor, causa = sugerir_humor(transcricao)
        return SugestaoDaFala(transcricao, humor, causa)

    def _todos(self, usuario_id: UUID) -> list[RegistroDeHumor]:
        return sorted(
            self._repo.do_usuario(usuario_id), key=lambda r: (r.registrado_em, str(r.id)), reverse=True
        )

    def _tem(self, usuario_id: UUID, finalidade: Finalidade) -> bool:
        try:
            self._consentimentos.exigir(usuario_id, finalidade)
        except ConsentimentoNecessario:
            return False
        return True
