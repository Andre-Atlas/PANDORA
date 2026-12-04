from __future__ import annotations

from datetime import timedelta
from uuid import UUID, uuid4

from pandora_api.aplicacao.consentimentos import Consentimentos
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.divida import Modalidade
from pandora_api.dominio.erros import (
    AssistenteIndisponivel,
    CicloNaoEncontrado,
    LicaoNaoEncontrada,
    LicoesNaoGeradas,
    PerguntaInvalida,
)
from pandora_api.dominio.transacao import Categoria
from pandora_api.dominio.trilha import LICOES_POR_CICLO, POSICOES, CicloDeTrilha, Etapa, Licao, escolher_temas
from pandora_api.portas.assistente import AssistenteElpis, RespostaElpis
from pandora_api.portas.repositorios import RepositorioDividas, RepositorioTransacoes
from pandora_api.portas.servicos import Relogio
from pandora_api.portas.trilha import GeradorDeLicoes, RepositorioCiclosDeTrilha, RepositorioTrilha

_SINAL_DA_MODALIDADE = {
    Modalidade.ROTATIVO_CARTAO: "rotativo",
    Modalidade.CHEQUE_ESPECIAL: "cheque_especial",
    Modalidade.CONSIGNADO: "consignado",
    Modalidade.CONSIGNADO_INSS: "consignado",
    Modalidade.CREDITO_PESSOAL: "credito_pessoal",
    Modalidade.FINANCIAMENTO: "financiamento",
    Modalidade.FINANCIAMENTO_IMOVEL: "financiamento",
    Modalidade.INFORMAL: "credito_informal",
}
_SINAL_DA_CATEGORIA = {
    Categoria.APOSTAS_BETS: "apostas",
    Categoria.FRAUDE_SUSPEITA: "golpe",
    Categoria.COMPRAS_IMPULSO: "compras_impulso",
    Categoria.DIVIDA_JUROS: "juros_pagos",
}
MESES_OLHADOS = 3
# Temas a mais que valem tentar quando o RAG não acha fonte para algum dos escolhidos.
TEMAS_DE_RESERVA = 3


class Trilha:
    def __init__(
        self,
        repositorio: RepositorioTrilha,
        assistente: AssistenteElpis,
        ciclos: RepositorioCiclosDeTrilha | None = None,
        gerador: GeradorDeLicoes | None = None,
        dividas: RepositorioDividas | None = None,
        transacoes: RepositorioTransacoes | None = None,
        consentimentos: Consentimentos | None = None,
        relogio: Relogio | None = None,
    ) -> None:
        self._etapas = repositorio.etapas()
        self._assistente = assistente
        self._ciclos = ciclos
        self._gerador = gerador
        self._dividas = dividas
        self._transacoes = transacoes
        self._consentimentos = consentimentos
        self._relogio = relogio

    def etapas(self) -> list[Etapa]:
        return list(self._etapas)

    def licao(self, licao_id: str) -> Licao:
        for e in self._etapas:
            if e.licao.id == licao_id:
                return e.licao
        raise LicaoNaoEncontrada(licao_id)

    def porque(self, licao_id: str, pergunta_idx: int, opcao: int) -> RespostaElpis:
        """Explica a resposta de uma questão. A pergunta vai completa, para a busca achar as fontes certas."""
        licao = self.licao(licao_id)
        if not 0 <= pergunta_idx < len(licao.perguntas):
            raise PerguntaInvalida(f"pergunta {pergunta_idx}")
        p = licao.perguntas[pergunta_idx]
        if not 0 <= opcao < len(p.opcoes):
            raise PerguntaInvalida(f"opção {opcao}")
        certa, escolhida = p.opcoes[p.certa].texto, p.opcoes[opcao].texto
        pergunta = f'{p.enunciado} Por que a resposta correta é "{certa}"?'
        if opcao != p.certa:
            pergunta += f' E por que não "{escolhida}"?'
        contexto = (
            f'Questão de múltipla escolha da lição "{licao.titulo}". '
            f"Resposta certa: {certa}. Resposta escolhida pela pessoa: {escolhida}."
        )
        return self._assistente.responder(pergunta, contexto)

    # --- Aprender mais: ciclos gerados a partir dos dados da pessoa ----------------

    def ciclos(self, usuario_id: UUID) -> list[CicloDeTrilha]:
        return self._ciclos.do_usuario(usuario_id) if self._ciclos else []

    def licao_do_ciclo(self, usuario_id: UUID, ciclo_id: UUID, licao_id: str) -> Licao:
        ciclo = next((c for c in self.ciclos(usuario_id) if c.id == ciclo_id), None)
        if ciclo is None:
            raise CicloNaoEncontrado(str(ciclo_id))
        for e in ciclo.etapas:
            if e.licao.id == licao_id:
                return e.licao
        raise LicaoNaoEncontrada(licao_id)

    def aprender_mais(self, usuario_id: UUID) -> CicloDeTrilha:
        """Gera um ciclo novo e o acrescenta aos anteriores. Ao RAG vai só o tema, nunca dado da pessoa."""
        if self._ciclos is None or self._gerador is None or self._relogio is None:
            raise AssistenteIndisponivel("geração de lições desligada")
        anteriores = self._ciclos.do_usuario(usuario_id)
        numero = 2 + len(anteriores)
        vistos = [e.id for c in anteriores for e in c.etapas]
        candidatos = escolher_temas(self.sinais(usuario_id), vistos, LICOES_POR_CICLO + TEMAS_DE_RESERVA)
        etapas: list[Etapa] = []
        for tema in candidatos:
            if len(etapas) == LICOES_POR_CICLO:
                break
            licao = self._gerador.gerar(tema, f"{tema.id}-c{numero}")
            if licao is None or not licao.perguntas:
                continue
            x, lado = POSICOES[len(etapas) % len(POSICOES)]
            n = len(etapas) + 1
            etapas.append(Etapa(tema.id, n, tema.titulo, x, lado, None, tema.emblema, licao))
        if not etapas:
            raise LicoesNaoGeradas()
        ciclo = CicloDeTrilha(uuid4(), usuario_id, numero, self._relogio.agora(), tuple(etapas))
        self._ciclos.acrescentar(ciclo)
        return ciclo

    def sinais(self, usuario_id: UUID) -> set[str]:
        """O que os dados da pessoa dizem sobre os temas úteis. Sem o consentimento do diagnóstico, nada é lido."""
        if self._consentimentos is None or not self._consentimentos.ativo(
            usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO
        ):
            return set()
        sinais: set[str] = set()
        for d in self._dividas.do_usuario(usuario_id) if self._dividas else []:
            if d.ignorada:
                continue
            if sinal := _SINAL_DA_MODALIDADE.get(d.modalidade):
                sinais.add(sinal)
            if d.servico_essencial and d.dias_atraso > 0:
                sinais.add("conta_atrasada")
        if self._transacoes is not None and self._relogio is not None:
            hoje = self._relogio.agora()
            meses = sorted({f"{hoje - timedelta(days=30 * i):%Y-%m}" for i in range(MESES_OLHADOS)})
            for t in self._transacoes.dos_meses(usuario_id, meses):
                if sinal := _SINAL_DA_CATEGORIA.get(t.categoria):
                    sinais.add(sinal)
        return sinais
