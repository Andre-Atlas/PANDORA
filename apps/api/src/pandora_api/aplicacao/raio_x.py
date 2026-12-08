"""Casos de uso da #72: envio de extrato, transações, correção de categoria e Raio-X."""

from __future__ import annotations

import logging
from dataclasses import replace
from functools import partial
from typing import Protocol
from uuid import UUID, uuid4

from pandora_api.aplicacao.importacao import Importador
from pandora_api.dominio.apostas import Detector
from pandora_api.dominio.busca import normalizar_para_busca
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import (
    ArquivoGrandeDemais,
    ArquivoIlegivel,
    ConsentimentoNecessario,
    ExtratoNaoEncontrado,
    FormatoNaoSuportado,
    LayoutDePdfDesconhecido,
    OcrIndisponivel,
    PrecisaDeOcr,
    TransacaoNaoEncontrada,
)
from pandora_api.dominio.extrato import TAMANHO_MAXIMO_BYTES, Extrato, StatusExtrato
from pandora_api.dominio.raio_x import RaioX, montar_raio_x
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    LIMIAR_CONFIANCA_REVISAO_PADRAO,
    NUNCA_APRENDIDAS,
    Categoria,
    Transacao,
    pode_propagar,
    validar_limiar_confianca,
)
from pandora_api.portas.ingestao import ClassificadorTransacoes, LeitorExtrato, LeitorOcr, LeituraExtrato
from pandora_api.portas.repositorios import RepositorioExtratos, RepositorioTransacoes
from pandora_api.portas.servicos import Agendador, Relogio

logger = logging.getLogger("pandora.extratos")

AVISO_LENDO_IMAGEM = "Estamos lendo a imagem. Pode levar alguns minutos."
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
        detector: Detector | None = None,
    ) -> None:
        self._extratos = extratos
        self._importador = Importador(transacoes, classificador, detector)
        self._leitor = leitor
        self._consentimentos = consentimentos
        self._relogio = relogio
        self._ocr = ocr
        self._agendador = agendador

    def enviar(self, usuario_id: UUID, nome_arquivo: str, conteudo: bytes) -> Extrato:
        """Lê, classifica e guarda. PDF escaneado, print e foto ficam `processando` e terminam depois."""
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
        except LayoutDePdfDesconhecido as erro:
            # O texto do PDF não bateu com nenhum layout: a leitura por imagem é a segunda tentativa.
            if self._ocr is None or self._agendador is None:
                return self._falhar(extrato, str(erro))
            extrato = replace(extrato, avisos=(AVISO_LENDO_IMAGEM,))
            self._extratos.salvar(extrato)
            self._agendador.agendar(partial(self._ler_imagem, extrato, conteudo, str(erro)))
            return extrato
        except (FormatoNaoSuportado, ArquivoIlegivel) as erro:
            return self._falhar(extrato, str(erro))
        return self._importar(extrato, leitura)

    def situacao(self, usuario_id: UUID, extrato_id: UUID) -> Extrato:
        extrato = self._extratos.por_id(usuario_id, extrato_id)
        if extrato is None:
            raise ExtratoNaoEncontrado()
        return extrato

    def _ler_imagem(self, extrato: Extrato, conteudo: bytes, motivo_anterior: str = "") -> None:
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
            self._falhar_se_existir(extrato, f"{motivo_anterior} {erro}".strip())
        except OcrIndisponivel as erro:
            logger.warning("leitura de imagem indisponível: %s", erro)
            self._falhar_se_existir(extrato, AVISO_FALHA_NA_IMAGEM)
        except Exception as erro:  # sem isto o extrato ficaria "processando" para sempre
            # Só o tipo: a mensagem pode carregar conteúdo do extrato.
            logger.error("falha ao importar extrato lido por imagem: %s", type(erro).__name__)
            self._falhar_se_existir(extrato, AVISO_FALHA_NA_IMAGEM)

    def _importar(self, extrato: Extrato, leitura: LeituraExtrato) -> Extrato:
        resultado = self._importador.de_arquivo(extrato.usuario_id, leitura.transacoes)
        avisos = list(leitura.avisos)
        if resultado.repetidas:
            avisos.append(f"{resultado.repetidas} transação(ões) já estavam importadas e não entraram de novo.")
        if resultado.parecidas_com_banco:
            avisos.append(
                f"{resultado.parecidas_com_banco} lançamento(s) já tinham vindo do banco (Open Finance), com o "
                "mesmo dia e valor, e não entraram de novo."
            )
        extrato = extrato.concluir(resultado.novas, tuple(avisos))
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


class Transacoes:
    def __init__(
        self,
        repositorio: RepositorioTransacoes,
        classificador: ClassificadorTransacoes,
        limiar_confianca_revisao: float = LIMIAR_CONFIANCA_REVISAO_PADRAO,
        relogio: Relogio | None = None,
    ) -> None:
        self._repo = repositorio
        self._classificador = classificador
        self._limiar_confianca_revisao = validar_limiar_confianca(limiar_confianca_revisao)
        self._relogio = relogio

    def listar(
        self,
        usuario_id: UUID,
        mes: str | None,
        categoria: Categoria | None,
        pagina: int,
        por_pagina: int,
        busca: str | None = None,
        para_revisar: bool = False,
        confianca_abaixo_de: float | None = None,
    ) -> tuple[list[Transacao], int]:
        limiar = validar_limiar_confianca(confianca_abaixo_de) if confianca_abaixo_de is not None else None
        if limiar is None and para_revisar:
            limiar = self._limiar_confianca_revisao
        return self._repo.listar(
            usuario_id,
            mes,
            categoria,
            (pagina - 1) * por_pagina,
            por_pagina,
            normalizar_para_busca(busca),
            confianca_abaixo_de=limiar,
        )

    def corrigir_categoria(self, usuario_id: UUID, transacao_id: UUID, categoria: Categoria) -> Transacao:
        transacao = self._repo.por_id(usuario_id, transacao_id)
        if transacao is None:
            raise TransacaoNaoEncontrada()
        corrigida = transacao.corrigida_pela_pessoa(categoria, self._classificador.essencial(transacao, categoria))
        lote = [corrigida]
        if categoria not in NUNCA_APRENDIDAS:
            for outra in self._repo.de_origem_modelo(usuario_id):
                if (
                    outra.id != transacao.id
                    and outra.categoria not in NUNCA_APRENDIDAS
                    and pode_propagar(transacao, outra)
                ):
                    lote.append(
                        outra.corrigida_pela_pessoa(categoria, self._classificador.essencial(outra, categoria))
                    )
        self._repo.atualizar_em_lote(usuario_id, lote)
        return corrigida

    def raio_x(self, usuario_id: UUID, mes: str) -> RaioX:
        """Os meses em volta entram só para reconhecer o salário, que se repete de um mês para o outro."""
        em_andamento = bool(self._relogio) and mes == f"{self._relogio.agora().astimezone(FUSO_DA_PESSOA):%Y-%m}"
        return montar_raio_x(mes, self._repo.dos_meses(usuario_id, _meses_em_volta(mes)), em_andamento)


MESES_ANTES_PARA_O_SALARIO = 3


def _meses_em_volta(mes: str) -> list[str]:
    """Três meses antes, o próprio mês e o seguinte, que ajuda a reconhecer o primeiro salário de um emprego."""
    ano, numero = (int(p) for p in mes.split("-"))
    indice = ano * 12 + numero - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(indice - MESES_ANTES_PARA_O_SALARIO, indice + 2)]
