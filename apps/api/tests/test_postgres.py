"""Integração com Postgres real. Roda quando PANDORA_TEST_DB_URL está definido:

docker compose up -d db
PANDORA_TEST_DB_URL=postgresql://pandora:pandora_local@localhost:5434/pandora uv run pytest tests/test_postgres.py
"""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from falsos import AgendadorNaMao, BancoFalso, ClassificadorFalso, lancamento

from pandora_api.adaptadores.http.conteiner import Agregador, Financeiro, montar
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.adaptadores.seguranca.scrypt import HasherScrypt, RelogioDoSistema
from pandora_api.aplicacao.contas import hash_do_token
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.extrato import Extrato, StatusExtrato
from pandora_api.dominio.open_finance import StatusConexao
from pandora_api.dominio.transacao import Categoria, OrigemCategoria

URL = os.environ.get("PANDORA_TEST_DB_URL")
pytestmark = pytest.mark.skipif(not URL, reason="PANDORA_TEST_DB_URL não definido")


class _SemTrilha:
    def etapas(self):
        return []


def test_migracoes_sao_aplicadas_uma_vez_e_em_ordem(banco):
    from pandora_api.adaptadores.persistencia.migracoes import MIGRACOES, Migracao

    assert banco.migrar() == []  # a fixture já migrou
    tabela = f"teste_{uuid4().hex[:12]}"
    versao = 900_000 + uuid4().int % 90_000
    extras = (
        *MIGRACOES,
        Migracao(versao + 1, "segunda", (f"ALTER TABLE {tabela} ADD COLUMN b INTEGER",)),
        Migracao(versao, "primeira", (f"CREATE TABLE {tabela} (a INTEGER)",)),
    )
    try:
        assert banco.migrar(extras) == [versao, versao + 1]
        assert banco.migrar(extras) == []
    finally:
        with banco.conexao() as con:
            con.execute(f"DROP TABLE IF EXISTS {tabela}")
            con.execute("DELETE FROM schema_migrations WHERE versao >= %s", (versao,))


def test_migracao_com_erro_nao_deixa_nada_pela_metade(banco):
    from pandora_api.adaptadores.persistencia.migracoes import Migracao

    tabela = f"teste_{uuid4().hex[:12]}"
    quebrada = Migracao(999_999, "quebrada", (f"CREATE TABLE {tabela} (a INTEGER)", "SELECT coluna_que_nao_existe"))
    with pytest.raises(psycopg.errors.UndefinedColumn):
        banco.migrar((quebrada,))
    with banco.conexao() as con:
        assert con.execute("SELECT to_regclass(%s) AS t", (tabela,)).fetchone()["t"] is None
        assert con.execute("SELECT count(*) AS n FROM schema_migrations WHERE versao = 999999").fetchone()["n"] == 0


@pytest.fixture
def banco():
    from pandora_api.adaptadores.persistencia.postgres import BancoPostgres

    b = BancoPostgres(URL)
    b.migrar()
    yield b
    b.fechar()


def test_fluxo_completo_e_exclusao(banco):
    from pandora_api.adaptadores.persistencia.postgres import (
        ConexoesPostgres,
        ConsentimentosPostgres,
        ExtratosPostgres,
        SessoesPostgres,
        TransacoesPostgres,
        UsuariosPostgres,
    )

    usuarios, sessoes, consentimentos = UsuariosPostgres(banco), SessoesPostgres(banco), ConsentimentosPostgres(banco)
    extratos, transacoes = ExtratosPostgres(banco), TransacoesPostgres(banco)
    financeiro = Financeiro(extratos, transacoes, LeitorPandora(), ClassificadorFalso())
    conexoes = ConexoesPostgres(banco)
    agregador = BancoFalso()
    fila = AgendadorNaMao()
    c = montar(
        usuarios,
        sessoes,
        consentimentos,
        HasherScrypt(),
        RelogioDoSistema(),
        timedelta(hours=1),
        None,
        _SemTrilha(),
        financeiro,
        Agregador(conexoes, agregador, fila, esperar=agregador.esperar),
    )

    email = f"teste-{uuid4().hex[:8]}@exemplo.com"
    usuario = c.contas.cadastrar(email, "senha-forte-1")
    sessao = c.contas.entrar(email, "senha-forte-1")
    assert c.contas.usuario_da_sessao(sessao.token).id == usuario.id
    assert sessao.expira_em > datetime.now(UTC)

    lido = usuarios.por_id(usuario.id)
    assert lido.criado_em == usuario.criado_em
    assert lido.criado_em.utcoffset() == timedelta(0), "o banco deve devolver datas em UTC"

    consentimento = c.consentimentos.registrar(usuario.id, Finalidade.DIAGNOSTICO_FINANCEIRO, "2026-11")
    c.consentimentos.exigir(usuario.id, Finalidade.DIAGNOSTICO_FINANCEIRO)

    csv = (
        b"posted_at,amount,payment_method,description_masked,mcc,category\n"
        b"2026-10-05T08:15:00,2850.00,PIX,CREDITO SALARIO,0000,RENDA\n"
        b"2026-10-06T10:22:00,-950.00,PIX,ALUGUEL,6513,MORADIA\n"
        b"2026-10-31T23:30:00,-40.00,CREDIT_CARD,PIZZA PARC 01/02,5814,LAZER\n"
    )
    extrato = c.extratos.enviar(usuario.id, "out.csv", csv)
    assert extrato.transacoes_importadas == 3
    assert extratos.por_id(usuario.id, extrato.id).status == extrato.status
    assert c.extratos.enviar(usuario.id, "out.csv", csv).transacoes_importadas == 0, "não importa de novo"
    itens, total = c.transacoes.listar(usuario.id, "2026-10", None, 1, 2)
    assert total == 3 and len(itens) == 2
    assert itens[0].descricao_mascarada == "PIZZA PARC 01/02", "23h30 de Brasília ainda é outubro"
    assert itens[0].parcela is not None and itens[0].parcela.total == 2
    corrigida = c.transacoes.corrigir_categoria(usuario.id, itens[1].id, Categoria.UTILIDADES)
    assert transacoes.por_id(usuario.id, corrigida.id).origem_categoria == OrigemCategoria.PESSOA
    raio_x = c.transacoes.raio_x(usuario.id, "2026-10")
    assert (raio_x.renda_centavos, raio_x.minimo_existencial_centavos) == (285000, 95000)

    pendente = Extrato(uuid4(), usuario.id, "foto.pdf", StatusExtrato.PROCESSANDO, datetime.now(UTC))
    extratos.salvar(pendente)
    assert extratos.interromper_pendentes("interrompido") >= 1
    interrompido = extratos.por_id(usuario.id, pendente.id)
    assert (interrompido.status, interrompido.avisos) == (StatusExtrato.FALHOU, ("interrompido",))

    # Open Finance: importa, atualiza no lugar e desconecta levando só o que veio do banco.
    item = agregador.criar_item(str(usuario.id), uuid4())
    agregador.lancamentos = [lancamento("a", -1234, item=item), lancamento("b", -999, dia=6, item=item)]
    conexao = c.open_finance.conectar(usuario.id, item)
    fila.rodar()
    lida = conexoes.por_id(usuario.id, conexao.id)
    assert (lida.status, lida.transacoes_importadas) == (StatusConexao.ATUALIZADA, 2)
    assert lida.sincronizada_em.utcoffset() == timedelta(0)
    assert conexoes.por_item(item).id == conexao.id
    agregador.lancamentos = [lancamento("a", -1300, "MERCADO ATUALIZADO", item=item)]
    c.open_finance.conectar(usuario.id, item)
    assert conexoes.interromper_pendentes("interrompida") >= 1
    c.open_finance.conectar(usuario.id, item)
    fila.rodar()
    _, depois = c.transacoes.listar(usuario.id, "2026-11", None, 1, 10)
    assert depois == 2
    valores = {t.valor_centavos for t in transacoes.do_mes(usuario.id, "2026-11")}
    assert valores == {-1300, -999}
    c.open_finance.desconectar(usuario.id, conexao.id)
    assert conexoes.do_usuario(usuario.id) == []
    assert transacoes.do_mes(usuario.id, "2026-11") == []
    assert transacoes.listar(usuario.id, "2026-10", None, 1, 10)[1] == 3, "o que veio de arquivo fica"
    c.open_finance.conectar(usuario.id, agregador.criar_item(str(usuario.id), item))
    fila.rodar()

    assert c.consentimentos.revogar(usuario.id, consentimento.id).ativo is False
    assert consentimentos.por_id(consentimento.id).revogado_em is not None

    c.privacidade.apagar_tudo(usuario.id)
    assert usuarios.por_id(usuario.id) is None
    assert sessoes.por_token_hash(hash_do_token(sessao.token)) is None
    assert consentimentos.do_usuario(usuario.id) == []
    with banco.conexao() as con:
        tabelas = ("usuarios", "sessoes", "consentimentos", "extratos", "transacoes", "conexoes_open_finance")
        for tabela in tabelas:
            coluna = "id" if tabela == "usuarios" else "usuario_id"
            restantes = con.execute(f"SELECT count(*) AS n FROM {tabela} WHERE {coluna} = %s", (usuario.id,)).fetchone()
            assert restantes["n"] == 0, tabela
