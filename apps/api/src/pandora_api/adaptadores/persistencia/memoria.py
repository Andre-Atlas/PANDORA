"""Repositórios em memória. Usados nos testes; não guardam nada entre execuções."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pandora_api.dominio.busca import normalizar_para_busca
from pandora_api.dominio.consentimento import Consentimento
from pandora_api.dominio.extrato import Extrato, StatusExtrato
from pandora_api.dominio.open_finance import ConexaoOpenFinance, CredencialOpenFinance, StatusConexao
from pandora_api.dominio.transacao import Categoria, OrigemCategoria, Transacao
from pandora_api.dominio.usuario import Sessao, Usuario


class UsuariosEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, Usuario] = {}

    def adicionar(self, usuario: Usuario) -> None:
        self.dados[usuario.id] = usuario

    def por_email(self, email: str) -> Usuario | None:
        return next((u for u in self.dados.values() if u.email == email), None)

    def por_id(self, usuario_id: UUID) -> Usuario | None:
        return self.dados.get(usuario_id)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        self.dados.pop(usuario_id, None)


class SessoesEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[str, Sessao] = {}

    def adicionar(self, sessao: Sessao) -> None:
        self.dados[sessao.token_hash] = sessao

    def por_token_hash(self, token_hash: str) -> Sessao | None:
        return self.dados.get(token_hash)

    def remover(self, token_hash: str) -> None:
        self.dados.pop(token_hash, None)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, s in self.dados.items() if s.usuario_id == usuario_id]:
            del self.dados[chave]


class ConsentimentosEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, Consentimento] = {}

    def adicionar(self, consentimento: Consentimento) -> None:
        self.dados[consentimento.id] = consentimento

    def atualizar(self, consentimento: Consentimento) -> None:
        self.dados[consentimento.id] = consentimento

    def por_id(self, consentimento_id: UUID) -> Consentimento | None:
        return self.dados.get(consentimento_id)

    def do_usuario(self, usuario_id: UUID) -> list[Consentimento]:
        return [c for c in self.dados.values() if c.usuario_id == usuario_id]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, c in self.dados.items() if c.usuario_id == usuario_id]:
            del self.dados[chave]


class ExtratosEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, Extrato] = {}

    def salvar(self, extrato: Extrato) -> None:
        self.dados[extrato.id] = extrato

    def por_id(self, usuario_id: UUID, extrato_id: UUID) -> Extrato | None:
        extrato = self.dados.get(extrato_id)
        return extrato if extrato and extrato.usuario_id == usuario_id else None

    def interromper_pendentes(self, aviso: str) -> int:
        pendentes = [e for e in self.dados.values() if e.status == StatusExtrato.PROCESSANDO]
        for extrato in pendentes:
            self.dados[extrato.id] = extrato.falhar((aviso,))
        return len(pendentes)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, e in self.dados.items() if e.usuario_id == usuario_id]:
            del self.dados[chave]


class TransacoesEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, tuple[UUID, Transacao]] = {}

    def adicionar(self, usuario_id: UUID, transacoes: list[Transacao]) -> None:
        for t in transacoes:
            self.dados[t.id] = (usuario_id, t)

    def atualizar(self, usuario_id: UUID, transacao: Transacao) -> None:
        self.dados[transacao.id] = (usuario_id, transacao)

    def atualizar_em_lote(self, usuario_id: UUID, transacoes: Sequence[Transacao]) -> None:
        for t in transacoes:
            dono, _ = self.dados.get(t.id, (None, None))
            if dono == usuario_id:
                self.dados[t.id] = (usuario_id, t)

    def por_ids(self, usuario_id: UUID, ids: Sequence[UUID]) -> list[Transacao]:
        return [t for i in ids if (t := self.por_id(usuario_id, i)) is not None]

    def corrigidas_pela_pessoa(self, usuario_id: UUID) -> list[Transacao]:
        return sorted(
            (t for t in self._do_usuario(usuario_id) if t.origem_categoria == OrigemCategoria.PESSOA),
            key=lambda t: (t.data_hora, str(t.id)),
        )

    def de_origem_modelo(self, usuario_id: UUID) -> list[Transacao]:
        return [t for t in self._do_usuario(usuario_id) if t.origem_categoria == OrigemCategoria.MODELO]

    def remover_das_contas(self, usuario_id: UUID, prefixo: str) -> int:
        chaves = [
            k for k, (dono, t) in self.dados.items() if dono == usuario_id and t.conta_id.startswith(prefixo)
        ]
        for chave in chaves:
            del self.dados[chave]
        return len(chaves)

    def por_id(self, usuario_id: UUID, transacao_id: UUID) -> Transacao | None:
        dono, t = self.dados.get(transacao_id, (None, None))
        return t if dono == usuario_id else None

    def _do_usuario(self, usuario_id: UUID) -> list[Transacao]:
        return [t for dono, t in self.dados.values() if dono == usuario_id]

    def listar(
        self,
        usuario_id: UUID,
        mes: str | None,
        categoria: Categoria | None,
        deslocamento: int,
        limite: int,
        busca: str | None = None,
        confianca_abaixo_de: float | None = None,
    ) -> tuple[list[Transacao], int]:
        filtradas = [
            t
            for t in self._do_usuario(usuario_id)
            if (mes is None or t.mes == mes)
            and (categoria is None or t.categoria == categoria)
            and (busca is None or busca in (normalizar_para_busca(t.descricao_mascarada) or ""))
            and (
                confianca_abaixo_de is None
                or (
                    t.origem_categoria == OrigemCategoria.MODELO
                    and t.confianca_categoria is not None
                    and t.confianca_categoria < confianca_abaixo_de
                )
            )
        ]
        filtradas.sort(key=lambda t: (t.data_hora, str(t.id)), reverse=True)
        return filtradas[deslocamento : deslocamento + limite], len(filtradas)

    def do_mes(self, usuario_id: UUID, mes: str) -> list[Transacao]:
        return [t for t in self._do_usuario(usuario_id) if t.mes == mes]

    def dos_meses(self, usuario_id: UUID, meses: Sequence[str]) -> list[Transacao]:
        quais = set(meses)
        return sorted(
            (t for t in self._do_usuario(usuario_id) if t.mes in quais), key=lambda t: (t.data_hora, str(t.id))
        )

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, (dono, _) in self.dados.items() if dono == usuario_id]:
            del self.dados[chave]


class ConexoesEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, ConexaoOpenFinance] = {}

    def salvar(self, conexao: ConexaoOpenFinance) -> None:
        self.dados[conexao.id] = conexao

    def por_id(self, usuario_id: UUID, conexao_id: UUID) -> ConexaoOpenFinance | None:
        conexao = self.dados.get(conexao_id)
        return conexao if conexao and conexao.usuario_id == usuario_id else None

    def por_item(self, item_id: UUID) -> ConexaoOpenFinance | None:
        return next((c for c in self.dados.values() if c.item_id == item_id), None)

    def do_usuario(self, usuario_id: UUID) -> list[ConexaoOpenFinance]:
        return [c for c in self.dados.values() if c.usuario_id == usuario_id]

    def todas(self) -> list[ConexaoOpenFinance]:
        return list(self.dados.values())

    def remover(self, usuario_id: UUID, conexao_id: UUID) -> None:
        if self.por_id(usuario_id, conexao_id):
            del self.dados[conexao_id]

    def interromper_pendentes(self, aviso: str) -> int:
        pendentes = [c for c in self.dados.values() if c.status == StatusConexao.SINCRONIZANDO]
        for conexao in pendentes:
            self.dados[conexao.id] = conexao.falhou(aviso)
        return len(pendentes)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, c in self.dados.items() if c.usuario_id == usuario_id]:
            del self.dados[chave]


class CredenciaisOpenFinanceEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, CredencialOpenFinance] = {}

    def salvar(self, credencial: CredencialOpenFinance) -> None:
        self.dados[credencial.usuario_id] = credencial

    def do_usuario(self, usuario_id: UUID) -> CredencialOpenFinance | None:
        return self.dados.get(usuario_id)

    def remover(self, usuario_id: UUID) -> None:
        self.dados.pop(usuario_id, None)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        self.remover(usuario_id)


class _PorId:
    """Registros com `id` e `usuario_id`."""

    def __init__(self) -> None:
        self.dados: dict = {}

    def salvar(self, item) -> None:
        self.dados[item.id] = item

    def por_id(self, usuario_id: UUID, item_id: UUID):
        item = self.dados.get(item_id)
        return item if item and item.usuario_id == usuario_id else None

    def do_usuario(self, usuario_id: UUID) -> list:
        return [i for i in self.dados.values() if i.usuario_id == usuario_id]

    def remover(self, usuario_id: UUID, item_id: UUID) -> None:
        if self.por_id(usuario_id, item_id):
            del self.dados[item_id]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, i in self.dados.items() if i.usuario_id == usuario_id]:
            del self.dados[chave]


class DividasEmMemoria(_PorId):
    pass


class TravasEmMemoria(_PorId):
    pass


class MetasEmMemoria(_PorId):
    pass


class CartoesEmMemoria(_PorId):
    pass


class EsperasEmMemoria(_PorId):
    pass


class DiarioEmMemoria(_PorId):
    pass


class _UmPorPessoa:
    def __init__(self) -> None:
        self.dados: dict = {}

    def salvar(self, item) -> None:
        self.dados[item.usuario_id] = item

    def do_usuario(self, usuario_id: UUID):
        return self.dados.get(usuario_id)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        self.dados.pop(usuario_id, None)


class PerfisEmMemoria(_UmPorPessoa):
    pass


class SuitabilityEmMemoria(_UmPorPessoa):
    pass


class CasaisEmMemoria:
    def __init__(self) -> None:
        self.dados: dict = {}

    def salvar(self, casal) -> None:
        self.dados[casal.id] = casal

    def por_codigo(self, codigo_hash: str):
        return next((c for c in self.dados.values() if c.codigo_hash == codigo_hash), None)

    def da_pessoa(self, usuario_id: UUID) -> list:
        return [c for c in self.dados.values() if usuario_id in c.pessoas()]

    def remover(self, casal_id: UUID) -> None:
        self.dados.pop(casal_id, None)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for casal in self.da_pessoa(usuario_id):
            self.remover(casal.id)


class DelegacoesEmMemoria:
    def __init__(self) -> None:
        self.dados: dict = {}

    def salvar(self, delegacao) -> None:
        self.dados[delegacao.id] = delegacao

    def por_id(self, delegacao_id: UUID):
        return self.dados.get(delegacao_id)

    def por_codigo(self, codigo_hash: str):
        return next((d for d in self.dados.values() if d.codigo_hash == codigo_hash), None)

    def da_titular(self, usuario_id: UUID) -> list:
        return [d for d in self.dados.values() if d.titular_id == usuario_id]

    def da_cuidadora(self, usuario_id: UUID) -> list:
        return [d for d in self.dados.values() if d.cuidadora_id == usuario_id]

    def remover(self, delegacao_id: UUID) -> None:
        self.dados.pop(delegacao_id, None)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for d in [*self.da_titular(usuario_id), *self.da_cuidadora(usuario_id)]:
            self.remover(d.id)


class CustosDoCuidadoEmMemoria:
    def __init__(self) -> None:
        self.dados: dict[UUID, set[UUID]] = {}

    def marcar(self, usuario_id: UUID, transacao_id: UUID) -> None:
        self.dados.setdefault(usuario_id, set()).add(transacao_id)

    def desmarcar(self, usuario_id: UUID, transacao_id: UUID) -> None:
        self.dados.get(usuario_id, set()).discard(transacao_id)

    def marcadas(self, usuario_id: UUID) -> set[UUID]:
        return set(self.dados.get(usuario_id, set()))

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        self.dados.pop(usuario_id, None)


class VinculosEmMemoria:
    def __init__(self) -> None:
        self.dados: dict = {}

    def salvar(self, vinculo) -> None:
        self.dados[vinculo.id] = vinculo

    def por_id(self, vinculo_id: UUID):
        return self.dados.get(vinculo_id)

    def por_codigo(self, codigo_hash: str):
        return next((v for v in self.dados.values() if v.codigo_hash == codigo_hash), None)

    def do_titular(self, titular_id: UUID) -> list:
        return [v for v in self.dados.values() if v.titular_id == titular_id]

    def do_contato(self, contato_id: UUID) -> list:
        return [v for v in self.dados.values() if v.contato_id == contato_id]

    def remover(self, vinculo_id: UUID) -> None:
        self.dados.pop(vinculo_id, None)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [k for k, v in self.dados.items() if v.titular_id == usuario_id]:
            del self.dados[chave]


class AvisosEmMemoria:
    def __init__(self) -> None:
        self.dados: dict = {}

    def salvar(self, aviso) -> None:
        self.dados[aviso.id] = aviso

    def por_id(self, destinatario_id: UUID, aviso_id: UUID):
        aviso = self.dados.get(aviso_id)
        return aviso if aviso and aviso.destinatario_id == destinatario_id else None

    def recebidos(self, destinatario_id: UUID) -> list:
        return [a for a in self.dados.values() if a.destinatario_id == destinatario_id]

    def do_vinculo(self, vinculo_id: UUID) -> list:
        return [a for a in self.dados.values() if a.vinculo_id == vinculo_id]

    def remover_do_vinculo(self, vinculo_id: UUID) -> None:
        for chave in [k for k, a in self.dados.items() if a.vinculo_id == vinculo_id]:
            del self.dados[chave]

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [
            k for k, a in self.dados.items() if usuario_id in (a.titular_id, a.destinatario_id)
        ]:
            del self.dados[chave]


class CiclosDeTrilhaEmMemoria:
    def __init__(self) -> None:
        self.dados: list = []

    def acrescentar(self, ciclo) -> None:
        self.dados.append(ciclo)

    def do_usuario(self, usuario_id: UUID) -> list:
        return sorted((c for c in self.dados if c.usuario_id == usuario_id), key=lambda c: c.numero)

    def apagar_do_usuario(self, usuario_id: UUID) -> None:
        self.dados = [c for c in self.dados if c.usuario_id != usuario_id]
