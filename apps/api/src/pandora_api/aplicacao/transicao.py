"""A saída do emprego: conferir a rescisão, ver o fôlego e comparar decisões (ficha da Fernanda).

Os documentos são lidos, comparados e descartados: nada deles é guardado. As simulações usam os números que
a pessoa confirma na tela.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.aplicacao.diagnostico import Diagnostico
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.conversa import Anexo, TipoDeAnexo
from pandora_api.dominio.decisoes import Matriz, Opcao, comparar
from pandora_api.dominio.erros import RespostaInvalida
from pandora_api.dominio.folego import Ajuste, Folego, PontoDePartida, Situacao, calcular
from pandora_api.dominio.rescisao import Conferencia, Informado, conferir, ler_fgts, ler_termo
from pandora_api.portas.ingestao import LeitorDeDocumento


class Transicao:
    def __init__(
        self,
        leitor: LeitorDeDocumento,
        diagnostico: Diagnostico,
        consentimentos: Consentimentos,
    ) -> None:
        self._leitor = leitor
        self._diagnostico = diagnostico
        self._consentimentos = consentimentos

    def conferir(self, usuario_id: UUID, termo: Anexo | None, fgts: Anexo | None, informado: Informado) -> Conferencia:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        lido = ler_termo(self._texto(termo)) if termo else None
        extrato = ler_fgts(self._texto(fgts)) if fgts else None
        return conferir(lido, extrato, informado, self._diagnostico.hoje())

    def dados(self, usuario_id: UUID) -> PontoDePartida:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        return self._diagnostico.ponto_de_partida(usuario_id)

    def folego(self, situacao: Situacao, ajustes: Sequence[Ajuste]) -> Folego:
        return calcular(situacao, ajustes)

    def decisoes(self, situacao: Situacao, opcoes: Sequence[Opcao], saida: date | None) -> Matriz:
        hoje = self._diagnostico.hoje()
        if saida is not None and saida > hoje:
            raise RespostaInvalida("A data da saída não pode ser no futuro.")
        return comparar(situacao, opcoes, hoje, saida)

    def _texto(self, arquivo: Anexo) -> str:
        if arquivo.tipo != TipoDeAnexo.PDF:
            raise RespostaInvalida("Envie o documento em PDF, ou digite o salário e as datas.")
        return self._leitor.texto(arquivo.conteudo)
