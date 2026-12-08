"""Open Finance (RF01): conectar um banco, importar os lançamentos e desconectar.

O PANDORA nunca vê a senha do banco: ela é digitada na tela do agregador, aberta pelo front com uma
chave de curta duração. Aqui chega só o identificador da conexão, que é conferido no agregador.
"""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from functools import partial
from threading import Lock
from typing import Protocol
from uuid import UUID, uuid4

from pandora_api.aplicacao.importacao import Importador, Resultado
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.erros import (
    ConexaoNaoEncontrada,
    ConexaoPrecisaDaPessoa,
    ConsentimentoNecessario,
    OpenFinanceIndisponivel,
    RespostaInvalida,
)
from pandora_api.dominio.open_finance import (
    ConexaoOpenFinance,
    CredencialOpenFinance,
    ResumoCredencialOpenFinance,
    StatusConexao,
)
from pandora_api.dominio.transacao import FUSO_DA_PESSOA
from pandora_api.portas.open_finance import (
    BancoAberto,
    Cifrador,
    DividaNoBanco,
    FabricaBancoAberto,
    ItemNoAgregador,
    SituacaoNoBanco,
)
from pandora_api.portas.repositorios import RepositorioConexoes, RepositorioCredenciaisOpenFinance
from pandora_api.portas.servicos import Agendador, Relogio

logger = logging.getLogger("pandora.open_finance")

PERIODO_IMPORTADO = timedelta(days=365)
CONSULTAS_ATE_DESISTIR = 60
INTERVALO_ENTRE_CONSULTAS_S = 3.0

AVISO_AINDA_ATUALIZANDO = "O banco ainda está respondendo. Atualize a conexão de novo em alguns minutos."
AVISO_AGUARDANDO_PESSOA = "O banco pediu mais um passo. Abra a conexão de novo para concluir."
AVISO_RECUSADA = "O banco não liberou o acesso. Conecte de novo."
AVISO_REMOVIDA = "A conexão não existe mais no agregador. Desconecte e conecte de novo."
AVISO_INCOMPLETO = "Parte dos dados não veio do banco desta vez."
AVISO_DESATUALIZADA = "A última busca no banco falhou: os dados podem estar atrasados."
AVISO_CONSENTIMENTO_REVOGADO = "O consentimento foi revogado. Nada novo foi importado."
AVISO_INDISPONIVEL = "Não conseguimos falar com o Open Finance agora. Tente atualizar mais tarde."
AVISO_INTERROMPIDA = "A importação foi interrompida. Atualize a conexão."
AVISO_SEM_DIVIDAS = "Não conseguimos ler os empréstimos e cartões desta vez."


class SincronizaDividas(Protocol):
    def sincronizar_do_banco(self, usuario_id: UUID, prefixo: str, lidas: Sequence[DividaNoBanco]) -> None: ...
    def esquecer_do_banco(self, usuario_id: UUID, prefixo: str) -> None: ...


class OpenFinance:
    def __init__(
        self,
        conexoes: RepositorioConexoes,
        banco: BancoAberto | None,
        importador: Importador,
        consentimentos,
        relogio: Relogio,
        agendador: Agendador | None,
        dividas: SincronizaDividas,
        esperar: Callable[[float], None] = time.sleep,
        credenciais: RepositorioCredenciaisOpenFinance | None = None,
        cifrador: Cifrador | None = None,
        fabrica_banco: FabricaBancoAberto | None = None,
    ) -> None:
        """`consentimentos` é o `ExigeConsentimento` de `raio_x`. `banco` é None sem as chaves do agregador."""
        self._conexoes = conexoes
        self._banco = banco
        self._importador = importador
        self._consentimentos = consentimentos
        self._relogio = relogio
        self._agendador = agendador
        self._dividas = dividas
        self._esperar = esperar
        self._credenciais = credenciais
        self._cifrador = cifrador
        self._fabrica_banco = fabrica_banco
        self._trava = Lock()  # dois pedidos juntos para o mesmo item não podem criar duas conexões
        self._trava_clientes = Lock()
        self._clientes_pessoais: OrderedDict[UUID, tuple[datetime, BancoAberto]] = OrderedDict()
        self._maximo_clientes = 128
        self._tentativas: dict[UUID, datetime] = {}
        """Última tentativa da sincronização periódica: sem isto, uma que falha voltaria a cada verificação."""

    def fechar(self) -> None:
        with self._trava_clientes:
            clientes = list(self._clientes_pessoais.values())
            self._clientes_pessoais.clear()
        for _, cliente in clientes:
            cliente.fechar()

    def _credenciais_pessoais_ativas(self) -> bool:
        return self._credenciais is not None and self._cifrador is not None and self._fabrica_banco is not None

    def status_credenciais(self, usuario_id: UUID) -> ResumoCredencialOpenFinance:
        if self._credenciais_pessoais_ativas():
            assert self._credenciais is not None
            pessoal = self._credenciais.do_usuario(usuario_id)
            if pessoal is not None:
                return ResumoCredencialOpenFinance(
                    configurada=True,
                    origem="pessoal",
                    client_id_dica=pessoal.client_id_dica,
                    atualizada_em=pessoal.atualizada_em,
                )
        if self._banco is not None:
            return ResumoCredencialOpenFinance(configurada=True, origem="servidor")
        return ResumoCredencialOpenFinance(configurada=False, origem="nenhuma")

    def salvar_credenciais(
        self, usuario_id: UUID, client_id: str, client_secret: str
    ) -> ResumoCredencialOpenFinance:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        if not self._credenciais_pessoais_ativas():
            raise OpenFinanceIndisponivel("armazenamento de credenciais pessoais não está configurado no servidor")
        assert self._credenciais is not None and self._cifrador is not None and self._fabrica_banco is not None
        cid = client_id.strip()
        csec = client_secret.strip()
        if not cid or not csec:
            raise RespostaInvalida("informe Client ID e Client Secret válidos")
        cliente = self._fabrica_banco(cid, csec)
        try:
            cliente.validar()
        except Exception:
            cliente.fechar()
            raise
        agora = self._relogio.agora()
        registro = CredencialOpenFinance(
            usuario_id=usuario_id,
            client_id_cifrado=self._cifrador.cifrar(cid, f"{usuario_id}:client_id"),
            client_secret_cifrado=self._cifrador.cifrar(csec, f"{usuario_id}:client_secret"),
            client_id_dica=_mascarar_dica(cid),
            atualizada_em=agora,
        )
        with self._trava_clientes:
            self._credenciais.salvar(registro)
            antigo = self._clientes_pessoais.pop(usuario_id, None)
            self._clientes_pessoais[usuario_id] = (agora, cliente)
            evictado = self._evictar_excedente()
        if antigo is not None:
            antigo[1].fechar()
        if evictado is not None:
            evictado.fechar()
        return ResumoCredencialOpenFinance(
            configurada=True,
            origem="pessoal",
            client_id_dica=registro.client_id_dica,
            atualizada_em=agora,
        )

    def remover_credenciais(self, usuario_id: UUID) -> None:
        with self._trava_clientes:
            if self._credenciais is not None:
                self._credenciais.remover(usuario_id)
            antigo = self._clientes_pessoais.pop(usuario_id, None)
        if antigo is not None:
            antigo[1].fechar()

    def token(self, usuario_id: UUID, conexao_id: UUID | None = None) -> str:
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        item_id = self._da_pessoa(usuario_id, conexao_id).item_id if conexao_id else None
        return self._agregador_do_usuario(usuario_id).token_de_conexao(str(usuario_id), item_id)

    def conectar(self, usuario_id: UUID, item_id: UUID) -> ConexaoOpenFinance:
        """Registra a conexão feita na tela do agregador e agenda a importação.

        Chamar de novo com o mesmo item atualiza os dados.
        """
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        item = self._agregador_do_usuario(usuario_id).item(item_id)
        # Item de outra pessoa responde igual a item que não existe.
        if item is None or item.dono != str(usuario_id):
            raise ConexaoNaoEncontrada()
        with self._trava:
            conexao = self._conexoes.por_item(item_id)
            if conexao is not None and conexao.usuario_id != usuario_id:
                raise ConexaoNaoEncontrada()
            if conexao is None:
                conexao = ConexaoOpenFinance(
                    id=uuid4(),
                    usuario_id=usuario_id,
                    item_id=item_id,
                    instituicao=item.instituicao,
                    ambiente_de_testes=item.ambiente_de_testes,
                    status=StatusConexao.SINCRONIZANDO,
                    criada_em=self._relogio.agora(),
                )
                self._conexoes.salvar(conexao)
            elif conexao.status != StatusConexao.SINCRONIZANDO:
                conexao = conexao.sincronizando()
                self._conexoes.salvar(conexao)
            else:
                return conexao  # já há uma importação na fila
            self._agendar(conexao)
            return conexao

    def atualizar(self, usuario_id: UUID, conexao_id: UUID) -> ConexaoOpenFinance:
        """Pede ao agregador uma busca nova e agenda a importação, sem abrir a tela de conexão.

        `ConexaoPrecisaDaPessoa` quando o banco exige senha, código ou nova autorização.
        """
        self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        self._da_pessoa(usuario_id, conexao_id)  # 404 antes de qualquer chamada ao agregador
        banco = self._agregador_do_usuario(usuario_id)
        with self._trava:
            conexao = self._da_pessoa(usuario_id, conexao_id)
            if conexao.status == StatusConexao.SINCRONIZANDO:
                return conexao  # já há uma importação na fila
            if not banco.atualizar_item(conexao.item_id):
                raise ConexaoPrecisaDaPessoa()
            conexao = conexao.sincronizando()
            self._conexoes.salvar(conexao)
            self._agendar(conexao)
            return conexao

    def listar(self, usuario_id: UUID) -> list[ConexaoOpenFinance]:
        return sorted(self._conexoes.do_usuario(usuario_id), key=lambda c: c.criada_em, reverse=True)

    def desconectar(self, usuario_id: UUID, conexao_id: UUID) -> None:
        """Encerra o compartilhamento no agregador e apaga o que veio por esta conexão."""
        conexao = self._da_pessoa(usuario_id, conexao_id)
        self._agregador_do_usuario(usuario_id).apagar_item(conexao.item_id)
        self._conexoes.remover(usuario_id, conexao.id)
        self._esquecer(conexao)

    def avisado(self, item_id: UUID) -> None:
        """Aviso do agregador (webhook). Só um sinal: os dados são sempre relidos no agregador."""
        with self._trava:
            conexao = self._conexoes.por_item(item_id)
            if conexao is None or conexao.status == StatusConexao.SINCRONIZANDO:
                return
            conexao = conexao.sincronizando()
            self._conexoes.salvar(conexao)
            self._agendar(conexao)

    def sincronizar_vencidas(self, intervalo: timedelta) -> int:
        """Sincronização periódica: põe na fila as conexões paradas há mais que `intervalo`. Devolve quantas.

        Fica de fora a que espera um passo da pessoa: insistir não resolve.
        """
        if self._agendador is None:
            return 0
        agora = self._relogio.agora()
        enfileiradas = 0
        for conexao in self._conexoes.todas():
            if conexao.status in (StatusConexao.SINCRONIZANDO, StatusConexao.AGUARDANDO_PESSOA):
                continue
            marcos = (conexao.sincronizada_em, self._tentativas.get(conexao.id))
            ultima = max((m for m in marcos if m is not None), default=None)
            if ultima is not None and agora - ultima < intervalo:
                continue
            self._tentativas[conexao.id] = agora
            self._agendador.agendar(partial(self._sincronizar_sozinha, conexao.usuario_id, conexao.id))
            enfileiradas += 1
        return enfileiradas

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        """Exclusão total (RNF01): encerra o compartilhamento no agregador e apaga tudo da pessoa.

        Se o usuário já tiver removido/perdido as chaves pessoais ou a chave de cifragem tiver mudado,
        prossegue com a remoção local (best-effort) para não bloquear a exclusão LGPD.
        """
        conexoes = self._conexoes.do_usuario(usuario_id)
        if conexoes:
            try:
                banco = self._resolver_banco(usuario_id)
            except OpenFinanceIndisponivel:
                banco = None
            if banco is not None:
                for conexao in conexoes:
                    banco.apagar_item(conexao.item_id)
            elif self._banco is None and self._credenciais is None:
                raise OpenFinanceIndisponivel("sem as chaves do agregador para encerrar as conexões")
            else:
                logger.warning("exclusão local de conexões sem credenciais ativas para usuario_id=%s", usuario_id)
        self._conexoes.apagar_do_usuario(usuario_id)
        self.remover_credenciais(usuario_id)

    def _evictar_excedente(self) -> BancoAberto | None:
        if len(self._clientes_pessoais) > self._maximo_clientes:
            _, (_, antigo) = self._clientes_pessoais.popitem(last=False)
            return antigo
        return None

    def _resolver_banco(self, usuario_id: UUID) -> BancoAberto | None:
        if self._credenciais is not None:
            pessoal = self._credenciais.do_usuario(usuario_id)
            if pessoal is not None:
                if self._cifrador is None or self._fabrica_banco is None:
                    raise OpenFinanceIndisponivel("chave de cifragem de credenciais não configurada")
                with self._trava_clientes:
                    em_cache = self._clientes_pessoais.get(usuario_id)
                    if em_cache is not None and em_cache[0] == pessoal.atualizada_em:
                        self._clientes_pessoais.move_to_end(usuario_id)
                        return em_cache[1]
                try:
                    cid = self._cifrador.decifrar(pessoal.client_id_cifrado, f"{usuario_id}:client_id")
                    csec = self._cifrador.decifrar(pessoal.client_secret_cifrado, f"{usuario_id}:client_secret")
                except ValueError as exc:
                    raise OpenFinanceIndisponivel("não foi possível ler as credenciais salvas") from exc
                cliente = self._fabrica_banco(cid, csec)
                atual = self._credenciais.do_usuario(usuario_id)
                if atual is None or atual.atualizada_em != pessoal.atualizada_em:
                    cliente.fechar()
                    return self._resolver_banco(usuario_id) if atual is not None else self._banco
                with self._trava_clientes:
                    antigo = self._clientes_pessoais.pop(usuario_id, None)
                    self._clientes_pessoais[usuario_id] = (pessoal.atualizada_em, cliente)
                    evictado = self._evictar_excedente()
                if antigo is not None:
                    antigo[1].fechar()
                if evictado is not None:
                    evictado.fechar()
                return cliente
        return self._banco

    def _agregador_do_usuario(self, usuario_id: UUID) -> BancoAberto:
        if self._agendador is None:
            raise OpenFinanceIndisponivel("o Open Finance não está configurado")
        banco = self._resolver_banco(usuario_id)
        if banco is None:
            raise OpenFinanceIndisponivel("o Open Finance não está configurado")
        return banco

    def _da_pessoa(self, usuario_id: UUID, conexao_id: UUID) -> ConexaoOpenFinance:
        conexao = self._conexoes.por_id(usuario_id, conexao_id)
        if conexao is None:
            raise ConexaoNaoEncontrada()
        return conexao

    def _agendar(self, conexao: ConexaoOpenFinance) -> None:
        assert self._agendador is not None
        self._agendador.agendar(partial(self._sincronizar, conexao.usuario_id, conexao.id))

    def _sincronizar_sozinha(self, usuario_id: UUID, conexao_id: UUID) -> None:
        """Sem a pessoa por perto: confere consentimento e situação antes de pedir uma busca nova.

        Uma falha passageira não mexe na conexão: a próxima rodada tenta de novo.
        """
        try:
            self._consentimentos.exigir(usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
            banco = self._resolver_banco(usuario_id)
            if banco is None:
                return
            with self._trava:
                conexao = self._conexoes.por_id(usuario_id, conexao_id)
                if conexao is None or conexao.status in (StatusConexao.SINCRONIZANDO, StatusConexao.AGUARDANDO_PESSOA):
                    return
                item = banco.item(conexao.item_id)
                if item is None:
                    self._conexoes.salvar(conexao.falhou(AVISO_REMOVIDA))
                    return
                if item.situacao == SituacaoNoBanco.RECUSADA:  # insistir com senha recusada pode bloquear a conta
                    self._conexoes.salvar(conexao.falhou(AVISO_RECUSADA))
                    return
                if item.situacao == SituacaoNoBanco.AGUARDANDO_PESSOA or (
                    item.situacao != SituacaoNoBanco.ATUALIZANDO and not banco.atualizar_item(conexao.item_id)
                ):
                    self._conexoes.salvar(conexao.aguardando_pessoa(AVISO_AGUARDANDO_PESSOA))
                    return
                self._conexoes.salvar(conexao.sincronizando())
        except ConsentimentoNecessario:
            return  # sem consentimento, nada é buscado
        except OpenFinanceIndisponivel as erro:
            logger.warning("sincronização periódica adiada: %s", erro)
            return
        except Exception as erro:  # só o tipo: a mensagem pode carregar dados da pessoa
            logger.error("falha na sincronização periódica: %s", type(erro).__name__)
            return
        self._sincronizar(usuario_id, conexao_id)

    def _sincronizar(self, usuario_id: UUID, conexao_id: UUID) -> None:
        conexao = self._conexoes.por_id(usuario_id, conexao_id)
        if conexao is None:
            return
        try:
            banco = self._resolver_banco(usuario_id)
            if banco is None:
                self._salvar_se_existir(conexao.falhou(AVISO_INDISPONIVEL))
                return
            self._importar(conexao, banco)
        except ConsentimentoNecessario:
            self._salvar_se_existir(conexao.falhou(AVISO_CONSENTIMENTO_REVOGADO))
        except OpenFinanceIndisponivel as erro:
            logger.warning("agregador indisponível: %s", erro)
            self._salvar_se_existir(conexao.falhou(AVISO_INDISPONIVEL))
        except Exception as erro:  # sem isto a conexão ficaria "sincronizando" para sempre
            # Só o tipo: a mensagem pode carregar dados do extrato.
            logger.error("falha ao importar do Open Finance: %s", type(erro).__name__)
            self._salvar_se_existir(conexao.falhou(AVISO_INDISPONIVEL))

    def _importar(self, conexao: ConexaoOpenFinance, banco: BancoAberto) -> None:
        item = self._aguardar(banco, conexao.item_id)
        if item is None:
            self._salvar_se_existir(conexao.falhou(AVISO_REMOVIDA))
            return
        if item.situacao == SituacaoNoBanco.AGUARDANDO_PESSOA:
            self._salvar_se_existir(conexao.aguardando_pessoa(AVISO_AGUARDANDO_PESSOA))
            return
        if item.situacao == SituacaoNoBanco.RECUSADA:
            self._salvar_se_existir(conexao.falhou(AVISO_RECUSADA))
            return
        if item.situacao == SituacaoNoBanco.ATUALIZANDO:
            self._salvar_se_existir(conexao.falhou(AVISO_AINDA_ATUALIZANDO))
            return

        self._consentimentos.exigir(conexao.usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        hoje = self._relogio.agora().astimezone(FUSO_DA_PESSOA).date()
        leitura = banco.transacoes(conexao.item_id, hoje - PERIODO_IMPORTADO)
        # A busca demora: a pessoa pode ter desconectado ou revogado o consentimento no meio.
        if not self._existe(conexao):
            return
        self._consentimentos.exigir(conexao.usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        resultado = self._importador.do_open_finance(conexao.usuario_id, leitura.transacoes)
        avisos_das_dividas = self._importar_dividas(conexao, banco)
        if not self._existe(conexao):
            self._esquecer(conexao)
            return
        avisos = [*leitura.avisos, *_avisos(item, resultado), *avisos_das_dividas]
        self._conexoes.salvar(conexao.atualizada(self._relogio.agora(), resultado.novas, tuple(avisos)))

    def _importar_dividas(self, conexao: ConexaoOpenFinance, banco: BancoAberto) -> tuple[str, ...]:
        """Os lançamentos já entraram: uma falha aqui vira aviso, e as dívidas anteriores ficam."""
        try:
            leitura = banco.dividas(conexao.item_id)
        except OpenFinanceIndisponivel as erro:
            logger.warning("dívidas indisponíveis no agregador: %s", erro)
            return (AVISO_SEM_DIVIDAS,)
        self._consentimentos.exigir(conexao.usuario_id, Finalidade.DIAGNOSTICO_FINANCEIRO)
        self._dividas.sincronizar_do_banco(conexao.usuario_id, conexao.prefixo_das_contas, leitura.dividas)
        return leitura.avisos

    def _esquecer(self, conexao: ConexaoOpenFinance) -> None:
        self._importador.esquecer_contas(conexao.usuario_id, conexao.prefixo_das_contas)
        self._dividas.esquecer_do_banco(conexao.usuario_id, conexao.prefixo_das_contas)

    def _aguardar(self, banco: BancoAberto, item_id: UUID) -> ItemNoAgregador | None:
        """O agregador leva alguns segundos para buscar os dados: consulta até terminar."""
        item = banco.item(item_id)
        for _ in range(CONSULTAS_ATE_DESISTIR - 1):
            if item is None or item.situacao != SituacaoNoBanco.ATUALIZANDO:
                break
            self._esperar(INTERVALO_ENTRE_CONSULTAS_S)
            item = banco.item(item_id)
        return item

    def _existe(self, conexao: ConexaoOpenFinance) -> bool:
        return self._conexoes.por_id(conexao.usuario_id, conexao.id) is not None

    def _salvar_se_existir(self, conexao: ConexaoOpenFinance) -> None:
        """Não recria o registro de quem desconectou ou excluiu os dados no meio do caminho."""
        if self._existe(conexao):
            self._conexoes.salvar(conexao)


def _avisos(item: ItemNoAgregador, resultado: Resultado) -> list[str]:
    avisos = []
    if item.situacao == SituacaoNoBanco.DESATUALIZADA:
        avisos.append(AVISO_DESATUALIZADA)
    if item.incompleto:
        avisos.append(AVISO_INCOMPLETO)
    if resultado.atualizadas:
        avisos.append(f"{resultado.atualizadas} lançamento(s) foram atualizados pelo banco.")
    if resultado.parecidas_com_arquivo:
        avisos.append(
            f"{resultado.parecidas_com_arquivo} lançamento(s) já estavam num arquivo enviado, com o mesmo dia e "
            "valor, e não entraram de novo."
        )
    return avisos


def _mascarar_dica(client_id: str) -> str:
    if len(client_id) <= 12:
        return "***"
    return f"{client_id[:4]}…{client_id[-4:]}"
