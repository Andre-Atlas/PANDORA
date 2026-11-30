"""Casos de uso da #72: envio de extrato, transações, correção de categoria e Raio-X."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import replace
from functools import partial
from typing import Protocol
from uuid import UUID, uuid4

from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import (
    ArquivoGrandeDemais,
    ArquivoIlegivel,
    ConsentimentoNecessario,
    ExtratoNaoEncontrado,
    FormatoNaoSuportado,
    OcrIndisponivel,
    PrecisaDeOcr,
    TransacaoNaoEncontrada,
)
from pandora_api.dominio.extrato import TAMANHO_MAXIMO_BYTES, Extrato, StatusExtrato
from pandora_api.dominio.raio_x import RaioX, montar_raio_x
from pandora_api.dominio.transacao import Categoria, OrigemCategoria, Transacao, TransacaoLida, mes_local
from pandora_api.portas.ingestao import (
    Classificacao,
    ClassificadorTransacoes,
    LeitorExtrato,
    LeitorOcr,
    LeituraExtrato,
)
from pandora_api.portas.repositorios import RepositorioExtratos, RepositorioTransacoes
from pandora_api.portas.servicos import Agendador, Relogio

logger = logging.getLogger("pandora.extratos")

AVISO_LENDO_IMAGEM = "Este PDF é uma imagem. A leitura leva alguns minutos."
AVISO_FALHA_NA_IMAGEM = "Não conseguimos ler a imagem agora. Tente de novo mais tarde ou envie o OFX ou CSV do banco."
AVISO_CONSENTIMENTO_REVOGADO = "O consentimento foi revogado durante a leitura. Nada foi importado."
AVISO_INTERROMPIDO = "A leitura foi interrompida. Envie o arquivo de novo."


class ExigeConsentimento(Protocol):
    """O pedaço de `Consentimentos` que este caso de uso usa."""

    def exigir(self, usuario_id: UUID, finalidade: Finalidade) -> None: ...


class Extratos:
    def __init__(
        self,
        extratos: RepositorioExtratos,
        transacoes: RepositorioTransacoes,
        leitor: LeitorExtrato,
        classificador: ClassificadorTransacoes,
        consentimentos: ExigeConsentimento,
        relogio: Relogio,
        ocr: LeitorOcr | None = None,
        agendador: Agendador | None = None,
    ) -> None:
        self._extratos = extratos
        self._transacoes = transacoes
        self._leitor = leitor
        self._classificador = classificador
        self._consentimentos = consentimentos
        self._relogio = relogio
        self._ocr = ocr
        self._agendador = agendador

    def enviar(self, usuario_id: UUID, nome_arquivo: str, conteudo: bytes) -> Extrato:
        """Lê, classifica e guarda. PDF escaneado fica `processando` e termina depois."""
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        if len(conteudo) > TAMANHO_MAXIMO_BYTES:
            raise ArquivoGrandeDemais(TAMANHO_MAXIMO_BYTES)

        extrato = Extrato(uuid4(), usuario_id, nome_arquivo, StatusExtrato.PROCESSANDO, self._relogio.agora())
        self._extratos.salvar(extrato)
        try:
            leitura = self._leitor.ler(nome_arquivo, conteudo)
        except PrecisaDeOcr as erro:
            if self._ocr is None or self._agendador is None:
                return self._falhar(extrato, str(erro))
            extrato = replace(extrato, avisos=(AVISO_LENDO_IMAGEM,))
            self._extratos.salvar(extrato)
            self._agendador.agendar(partial(self._ler_imagem, extrato, conteudo))
            return extrato
        except (FormatoNaoSuportado, ArquivoIlegivel) as erro:
            return self._falhar(extrato, str(erro))
        return self._importar(extrato, leitura)

    def situacao(self, usuario_id: UUID, extrato_id: UUID) -> Extrato:
        extrato = self._extratos.por_id(usuario_id, extrato_id)
        if extrato is None:
            raise ExtratoNaoEncontrado()
        return extrato

    def _ler_imagem(self, extrato: Extrato, conteudo: bytes) -> None:
        """A leitura leva minutos: a pessoa pode ter excluído os dados ou revogado o consentimento."""
        assert self._ocr is not None
        try:
            leitura = self._ocr.ler(conteudo)
            if self._extratos.por_id(extrato.usuario_id, extrato.id) is None:
                return
            self._consentimentos.exigir(extrato.usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
            self._importar(extrato, leitura)
        except ConsentimentoNecessario:
            self._falhar_se_existir(extrato, AVISO_CONSENTIMENTO_REVOGADO)
        except ArquivoIlegivel as erro:
            self._falhar_se_existir(extrato, str(erro))
        except OcrIndisponivel as erro:
            logger.warning("leitura de imagem indisponível: %s", erro)
            self._falhar_se_existir(extrato, AVISO_FALHA_NA_IMAGEM)
        except Exception as erro:  # sem isto o extrato ficaria "processando" para sempre
            # Só o tipo: a mensagem pode carregar conteúdo do extrato.
            logger.error("falha ao importar extrato lido por imagem: %s", type(erro).__name__)
            self._falhar_se_existir(extrato, AVISO_FALHA_NA_IMAGEM)

    def _importar(self, extrato: Extrato, leitura: LeituraExtrato) -> Extrato:
        novas, repetidas = self._sem_repetidas(extrato.usuario_id, leitura.transacoes)
        classificacoes = self._classificador.classificar(novas)
        transacoes = [_transacao(lida, c) for lida, c in zip(novas, classificacoes, strict=True)]
        self._transacoes.adicionar(extrato.usuario_id, transacoes)

        avisos = list(leitura.avisos)
        if repetidas:
            avisos.append(f"{repetidas} transação(ões) já estavam importadas e não entraram de novo.")
        extrato = extrato.concluir(len(transacoes), tuple(avisos))
        self._extratos.salvar(extrato)
        return extrato

    def _falhar(self, extrato: Extrato, motivo: str) -> Extrato:
        extrato = extrato.falhar((motivo,))
        self._extratos.salvar(extrato)
        return extrato

    def _falhar_se_existir(self, extrato: Extrato, motivo: str) -> None:
        """Não recria o registro de quem excluiu os dados no meio do caminho."""
        if self._extratos.por_id(extrato.usuario_id, extrato.id) is not None:
            self._falhar(extrato, motivo)

    def _sem_repetidas(self, usuario_id: UUID, lidas: tuple[TransacaoLida, ...]) -> tuple[list[TransacaoLida], int]:
        """Descarta o que já foi importado, contando repetições.

        Dois cafés iguais no mesmo dia são duas transações. Se o mesmo extrato
        vier de novo, as duas já existem e nenhuma entra outra vez.
        """
        meses = {mes_local(t.data_hora) for t in lidas}
        ja_importadas = Counter(_chave(t) for mes in meses for t in self._transacoes.do_mes(usuario_id, mes))
        novas: list[TransacaoLida] = []
        for lida in lidas:
            chave = _chave(lida)
            if ja_importadas[chave] > 0:
                ja_importadas[chave] -= 1
            else:
                novas.append(lida)
        return novas, len(lidas) - len(novas)


def _chave(t: Transacao | TransacaoLida) -> tuple:
    return (t.conta_id, t.data_hora, t.valor_centavos, t.descricao_mascarada)


def _transacao(lida: TransacaoLida, c: Classificacao) -> Transacao:
    return Transacao(
        id=uuid4(),
        conta_id=lida.conta_id,
        data_hora=lida.data_hora,
        valor_centavos=lida.valor_centavos,
        forma_pagamento=lida.forma_pagamento,
        descricao_mascarada=lida.descricao_mascarada,
        mcc=lida.mcc,
        categoria=c.categoria,
        origem_categoria=OrigemCategoria.MODELO,
        confianca_categoria=c.confianca,
        versao_modelo=c.versao_modelo,
        essencial=c.essencial,
        parcela=lida.parcela,
    )


class Transacoes:
    def __init__(self, repositorio: RepositorioTransacoes, classificador: ClassificadorTransacoes) -> None:
        self._repo = repositorio
        self._classificador = classificador

    def listar(
        self, usuario_id: UUID, mes: str | None, categoria: Categoria | None, pagina: int, por_pagina: int
    ) -> tuple[list[Transacao], int]:
        return self._repo.listar(usuario_id, mes, categoria, (pagina - 1) * por_pagina, por_pagina)

    def corrigir_categoria(self, usuario_id: UUID, transacao_id: UUID, categoria: Categoria) -> Transacao:
        transacao = self._repo.por_id(usuario_id, transacao_id)
        if transacao is None:
            raise TransacaoNaoEncontrada()
        corrigida = transacao.corrigida_pela_pessoa(categoria, self._classificador.essencial(transacao, categoria))
        self._repo.atualizar(usuario_id, corrigida)
        return corrigida

    def raio_x(self, usuario_id: UUID, mes: str) -> RaioX:
        return montar_raio_x(mes, self._repo.do_mes(usuario_id, mes))
