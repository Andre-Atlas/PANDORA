"""Integração com Postgres real. Roda quando PANDORA_TEST_DB_URL está definido:

docker compose up -d db
PANDORA_TEST_DB_URL=postgresql://pandora:pandora_local@localhost:5434/pandora uv run pytest tests/test_postgres.py
"""

import os
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from falsos import AgendadorNaMao, BancoFalso, ClassificadorFalso, ConsultaFalsa, TaxasFalsas, lancamento

from pandora_api.adaptadores.deteccao.anomalias import AnomaliasIsolationForest
from pandora_api.adaptadores.deteccao.apostas import DetectorSpa
from pandora_api.adaptadores.http.conteiner import Agregador, Apoio, Financeiro, Motores, montar
from pandora_api.adaptadores.ingestao.documento import LeitorDePdf
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.adaptadores.rag.acervo import AcervoPostgres, normalizar
from pandora_api.adaptadores.relatorios.dossie_pdf import DossiePdf
from pandora_api.adaptadores.seguranca.scrypt import HasherScrypt, RelogioDoSistema
from pandora_api.aplicacao.contas import hash_do_token
from pandora_api.dominio.consentimento import Finalidade
from pandora_api.dominio.divida import Modalidade, OrigemDivida
from pandora_api.dominio.espera import Decisao, TipoDeEspera
from pandora_api.dominio.extrato import Extrato, StatusExtrato
from pandora_api.dominio.humor import CausaDoHumor, OrigemDoRegistro
from pandora_api.dominio.open_finance import StatusConexao
from pandora_api.dominio.perfil import Envelope, Preocupacao, TipoRenda
from pandora_api.dominio.suitability import PERGUNTAS
from pandora_api.dominio.transacao import Categoria, OrigemCategoria
from pandora_api.dominio.travas import TipoTrava
from pandora_api.dominio.vinculo import TipoAviso
from pandora_api.portas.open_finance import DividaNoBanco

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


def test_cartao_com_dia_fora_do_mes_e_recusado_pelo_banco(banco):
    with banco.conexao() as con:
        assert con.execute("SELECT to_regclass('cartoes') AS t").fetchone()["t"] is not None
        restricoes = con.execute(
            "SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint"
            " WHERE conrelid = 'cartoes'::regclass AND contype = 'c'"
        ).fetchall()
    definicoes = " ".join(r["d"] for r in restricoes)
    assert "dia_fechamento" in definicoes and "dia_vencimento" in definicoes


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
        AvisosPostgres,
        CartoesPostgres,
        CasaisPostgres,
        ConexoesPostgres,
        ConsentimentosPostgres,
        CustosDoCuidadoPostgres,
        DelegacoesPostgres,
        DiarioPostgres,
        DividasPostgres,
        EsperasPostgres,
        ExtratosPostgres,
        MetasPostgres,
        PerfisPostgres,
        SessoesPostgres,
        SuitabilityPostgres,
        TransacoesPostgres,
        TravasPostgres,
        UsuariosPostgres,
        VinculosPostgres,
    )

    usuarios, sessoes, consentimentos = UsuariosPostgres(banco), SessoesPostgres(banco), ConsentimentosPostgres(banco)
    extratos, transacoes = ExtratosPostgres(banco), TransacoesPostgres(banco)
    financeiro = Financeiro(extratos, transacoes, LeitorPandora(), ClassificadorFalso(), LeitorDePdf())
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
        Motores(
            DividasPostgres(banco),
            PerfisPostgres(banco),
            TravasPostgres(banco),
            MetasPostgres(banco),
            EsperasPostgres(banco),
            SuitabilityPostgres(banco),
            TaxasFalsas(),
            DetectorSpa(),
            AnomaliasIsolationForest(),
            DossiePdf(),
            ConsultaFalsa(),
            cartoes=CartoesPostgres(banco),
        ),
        Apoio(
            VinculosPostgres(banco),
            AvisosPostgres(banco),
            DiarioPostgres(banco),
            CasaisPostgres(banco),
            DelegacoesPostgres(banco),
            CustosDoCuidadoPostgres(banco),
        ),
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
    assert c.transacoes.listar(usuario.id, None, None, 1, 10, "pizza")[1] == 1
    assert c.transacoes.listar(usuario.id, None, None, 1, 10, "50%")[1] == 0, "% não vira curinga"
    corrigida = c.transacoes.corrigir_categoria(usuario.id, itens[1].id, Categoria.UTILIDADES)
    assert transacoes.por_id(usuario.id, corrigida.id).origem_categoria == OrigemCategoria.PESSOA
    assert [t.id for t in transacoes.corrigidas_pela_pessoa(usuario.id)] == [corrigida.id]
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
    agregador.dividas_no_banco = [
        DividaNoBanco(f"openfinance:{item}:emprestimo:1", "Banco · pessoal", Modalidade.CREDITO_PESSOAL, 500_000)
    ]
    conexao = c.open_finance.conectar(usuario.id, item)
    fila.rodar()
    lida = conexoes.por_id(usuario.id, conexao.id)
    assert (lida.status, lida.transacoes_importadas) == (StatusConexao.ATUALIZADA, 2)
    assert lida.sincronizada_em.utcoffset() == timedelta(0)
    assert lida in conexoes.todas(), "a sincronização periódica enxerga a conexão"
    assert conexoes.por_item(item).id == conexao.id
    do_banco = c.dividas.mapa(usuario.id)
    assert [(a.divida.saldo_centavos, a.divida.origem) for a in do_banco] == [(500_000, OrigemDivida.OPEN_FINANCE)]
    c.dividas.alterar(usuario.id, do_banco[0].divida.id, {"cet_anual": Decimal("99.9000")})
    agregador.lancamentos = [lancamento("a", -1300, "MERCADO ATUALIZADO", item=item)]
    c.open_finance.conectar(usuario.id, item)
    assert conexoes.interromper_pendentes("interrompida") >= 1
    c.open_finance.conectar(usuario.id, item)
    fila.rodar()
    _, depois = c.transacoes.listar(usuario.id, "2026-11", None, 1, 10)
    assert depois == 2
    valores = {t.valor_centavos for t in transacoes.do_mes(usuario.id, "2026-11")}
    assert valores == {-1300, -999}
    assert c.dividas.mapa(usuario.id)[0].divida.cet_anual == Decimal("99.9"), "a taxa completada fica"
    c.open_finance.desconectar(usuario.id, conexao.id)
    assert conexoes.do_usuario(usuario.id) == []
    assert c.dividas.mapa(usuario.id) == []
    assert transacoes.do_mes(usuario.id, "2026-11") == []
    assert transacoes.listar(usuario.id, "2026-10", None, 1, 10)[1] == 3, "o que veio de arquivo fica"
    c.open_finance.conectar(usuario.id, agregador.criar_item(str(usuario.id), item))
    fila.rodar()

    _motores(c, usuario.id)
    _contatos(c, usuario.id)
    _painel(c, usuario.id)
    _cuidado(c, usuario.id, CustosDoCuidadoPostgres(banco))
    c.consentimentos.registrar(usuario.id, Finalidade.DIARIO_DE_HUMOR, "2026-11")
    registro = c.diario.registrar(usuario.id, 2, CausaDoHumor.TRABALHO, OrigemDoRegistro.VOZ)
    assert c.diario.listar(usuario.id) == [registro]
    assert c.diario.comparacao(usuario.id) is not None

    assert c.consentimentos.revogar(usuario.id, consentimento.id).ativo is False
    assert consentimentos.por_id(consentimento.id).revogado_em is not None

    c.privacidade.apagar_tudo(usuario.id)
    assert usuarios.por_id(usuario.id) is None
    assert sessoes.por_token_hash(hash_do_token(sessao.token)) is None
    assert consentimentos.do_usuario(usuario.id) == []
    with banco.conexao() as con:
        tabelas = (
            "usuarios",
            "sessoes",
            "consentimentos",
            "extratos",
            "transacoes",
            "conexoes_open_finance",
            "dividas",
            "perfis",
            "travas",
            "metas",
            "cartoes",
            "compras_em_espera",
            "suitability",
            "diario_de_humor",
            "custos_do_cuidado",
        )
        pares = con.execute("SELECT count(*) AS n FROM paineis_do_casal").fetchone()
        assert pares["n"] == 0
        for tabela in tabelas:
            coluna = "id" if tabela == "usuarios" else "usuario_id"
            restantes = con.execute(f"SELECT count(*) AS n FROM {tabela} WHERE {coluna} = %s", (usuario.id,)).fetchone()
            assert restantes["n"] == 0, tabela
        for tabela in ("vinculos", "avisos_de_contato", "delegacoes_de_cuidado"):
            restantes = con.execute(
                f"SELECT count(*) AS n FROM {tabela} WHERE titular_id = %s", (usuario.id,)
            ).fetchone()
            assert restantes["n"] == 0, tabela


def _contatos(c, usuario_id):
    """Vínculo e aviso gravam, voltam iguais e somem quando um dos dois apaga a conta."""
    outra = c.contas.cadastrar(f"contato-{uuid4().hex[:8]}@exemplo.com", "senha-forte-1")
    c.consentimentos.registrar(usuario_id, Finalidade.CONTATO_DE_CONFIANCA, "2026-11")
    convite, codigo = c.contatos.convidar(usuario_id, "Diego", "Ana", [TipoAviso.GOLPE])
    assert c.contatos.meus_contatos(usuario_id) == [convite]
    vinculo = c.contatos.aceitar(outra.id, codigo)
    assert c.contatos.sou_contato_de(outra.id) == [vinculo]
    assert c.contatos.avisar(usuario_id, TipoAviso.GOLPE).novos == 1
    (aviso,) = c.contatos.avisos_recebidos(outra.id)
    assert c.contatos.avisos_enviados(vinculo) == [aviso]
    lido = c.contatos.marcar_lido(outra.id, aviso.id)
    assert c.contatos.avisos_recebidos(outra.id) == [lido]

    c.privacidade.apagar_tudo(outra.id)
    (encerrado,) = c.contatos.meus_contatos(usuario_id)
    assert encerrado.contato_id is None and encerrado.encerrado_em is not None
    assert c.contatos.avisos_enviados(encerrado) == []

    # Um vínculo ativo com aviso fica para a exclusão da própria pessoa, conferida no fim do fluxo.
    terceira = c.contas.cadastrar(f"contato-{uuid4().hex[:8]}@exemplo.com", "senha-forte-1")
    _, codigo = c.contatos.convidar(usuario_id, "Diego", "Bia", [])
    c.contatos.aceitar(terceira.id, codigo)
    assert c.contatos.pedir_ajuda(usuario_id).novos == 1


def _cuidado(c, usuario_id, marcas):
    """A delegação grava e volta igual; a marca do custo some com o dono; a cuidadora que sai leva o acesso."""
    from pandora_api.dominio.cuidado import Item, SituacaoDoAcesso

    cuidadora = c.contas.cadastrar(f"cuida-{uuid4().hex[:8]}@exemplo.com", "senha-forte-1")
    for pessoa in (usuario_id, cuidadora.id):
        c.consentimentos.registrar(pessoa, Finalidade.CUIDADO_DELEGADO, "2026-11")
    convite, codigo = c.cuidadora.convidar(usuario_id, "Lurdes", "Patrícia", [Item.RENDA, Item.PIX])
    assert c.cuidadora.meus(usuario_id).como_titular == (convite,)
    aceita = c.cuidadora.aceitar(cuidadora.id, codigo)
    assert c.cuidadora.meus(cuidadora.id).como_cuidadora == (aceita,)
    assert aceita.itens == (Item.RENDA, Item.PIX) and aceita.aceito_em.utcoffset() == timedelta(0)
    c.cuidadora.combinar_palavra(usuario_id, True, "o cachorro da vovó")
    assert c.cuidadora.palavra_da_familia(usuario_id).dica == "o cachorro da vovó"
    assert c.cuidadora.painel(cuidadora.id, aceita.id).situacao == SituacaoDoAcesso.ATIVO

    do_mes = c.transacoes.listar(usuario_id, "2026-10", None, 1, 10)[0]
    c.custos_do_cuidado.marcar(usuario_id, do_mes[0].id, True)
    c.custos_do_cuidado.marcar(usuario_id, do_mes[0].id, True)
    assert marcas.marcadas(usuario_id) == {do_mes[0].id}
    c.custos_do_cuidado.marcar(usuario_id, do_mes[0].id, False)
    assert marcas.marcadas(usuario_id) == set()
    c.custos_do_cuidado.marcar(usuario_id, do_mes[1].id, True)

    c.privacidade.apagar_tudo(cuidadora.id)
    assert c.cuidadora.meus(usuario_id).como_titular == ()


def _painel(c, usuario_id):
    """O painel grava, volta igual e some quando uma das duas pessoas apaga a conta."""
    outra = c.contas.cadastrar(f"par-{uuid4().hex[:8]}@exemplo.com", "senha-forte-1")
    for pessoa in (usuario_id, outra.id):
        c.consentimentos.registrar(pessoa, Finalidade.PAINEL_DO_CASAL, "2026-11")
    convite, codigo = c.casal.convidar(usuario_id, "Rafael", "Camila")
    assert c.casal.painel(usuario_id).casal == convite
    c.casal.aceitar(outra.id, codigo)
    meta = c.metas.listar(usuario_id)[0]
    c.casal.mostrar_metas(usuario_id, [meta.id])
    assert c.casal.painel(outra.id).casal.metas == (meta.id,)
    c.privacidade.apagar_tudo(outra.id)
    assert c.casal.painel(usuario_id).casal is None


def _motores(c, usuario_id):
    """Cada repositório dos motores grava, lê de volta igual e apaga."""
    divida = c.dividas.criar(
        usuario_id,
        {
            "credor": "Banco Alfa",
            "modalidade": Modalidade.ROTATIVO_CARTAO,
            "saldo_centavos": 420_000,
            "cet_anual": Decimal("448.0000"),
            "parcela_mensal_centavos": None,
            "parcelas_restantes": None,
            "saldo_original_centavos": 200_000,
            "dias_atraso": 12,
        },
    )
    assert divida.divida in [x.divida for x in c.dividas.mapa(usuario_id)]

    perfil = c.perfis.atualizar(
        usuario_id, {"preocupacao": Preocupacao.DIVIDAS, "reserva_centavos": 10_000, "sentimento": 2}
    )
    assert c.perfis.obter(usuario_id) == perfil
    perfil = c.perfis.atualizar(usuario_id, {"preocupacao": None, "tipo_renda": TipoRenda.VARIAVEL})
    assert c.perfis.obter(usuario_id) == perfil and perfil.reserva_centavos == 10_000
    perfil = c.perfis.atualizar(usuario_id, {"envelopes": {Envelope.GAS: 12_000, Envelope.ESCOLA: 0}})
    assert c.perfis.obter(usuario_id) == perfil and perfil.envelopes[Envelope.GAS] == 12_000
    perfil = c.perfis.atualizar(usuario_id, {"envelopes": None})
    assert c.perfis.obter(usuario_id) == perfil and perfil.envelopes is None

    compra = c.esperas.anotar(usuario_id, "Fone de ouvido", 30_000)
    assert c.esperas.listar(usuario_id) == [compra]
    desistida = c.esperas.decidir(usuario_id, compra.id, Decisao.DESISTIU)
    assert c.esperas.listar(usuario_id) == [desistida]
    quitavel = c.dividas.mapa(usuario_id)[0].divida
    oferta = c.esperas.anotar(
        usuario_id, "Empréstimo", 900_000, TipoDeEspera.CREDITO, 98_000, 12, (quitavel.id,)
    )
    assert oferta in c.esperas.listar(usuario_id)

    meta = c.metas.criar(
        usuario_id, {"nome": "Moto", "alvo_centavos": 900_000, "guardado_centavos": 0, "prazo": date(2027, 6, 1)}
    )
    assert c.metas.listar(usuario_id) == [meta]

    cartao = c.cartoes.criar(usuario_id, "Nubank", "cartao-1", 5, 12)
    assert c.cartoes.listar(usuario_id) == [cartao]

    trava = c.travas.ligar(usuario_id, TipoTrava.PAUSA_NOTURNA, 48)
    assert c.travas.listar(usuario_id) == [trava]
    pedida, _ = c.travas.pedir_desligamento(usuario_id, trava.id)
    assert c.travas.listar(usuario_id) == [pedida]

    respostas = {p.id: p.opcoes[-1].id for p in PERGUNTAS}
    primeiro = c.suitability.responder(usuario_id, respostas)
    assert c.suitability.ultimo(usuario_id) == primeiro
    respostas["prazo"] = "menos_1_ano"
    segundo = c.suitability.responder(usuario_id, respostas)
    assert c.suitability.ultimo(usuario_id) == segundo and segundo.motivos

    inteiro = c.diagnostico.dossie(usuario_id)
    assert inteiro.startswith(b"%PDF")


def test_credenciais_open_finance_postgres(banco):
    from datetime import UTC, datetime

    from pandora_api.adaptadores.persistencia.postgres import CredenciaisOpenFinancePostgres, UsuariosPostgres
    from pandora_api.dominio.open_finance import CredencialOpenFinance
    from pandora_api.dominio.usuario import Usuario

    usuarios = UsuariosPostgres(banco)
    creds = CredenciaisOpenFinancePostgres(banco)
    uid = uuid4()
    usuarios.adicionar(Usuario(id=uid, email="pg-pluggy@p.local", senha_hash="hash", criado_em=datetime.now(UTC)))
    agora = datetime.now(UTC)

    creds.salvar(CredencialOpenFinance(uid, "cid-cifrado", "csec-cifrado", "1234…7890", agora))
    creds.salvar(CredencialOpenFinance(uid, "cid-cifrado-2", "csec-cifrado-2", "abcd…efgh", agora))
    lida = creds.do_usuario(uid)
    assert lida is not None
    assert lida.client_id_cifrado == "cid-cifrado-2"
    assert lida.client_id_dica == "abcd…efgh"

    creds.remover(uid)
    assert creds.do_usuario(uid) is None


def test_ciclos_de_trilha_se_acumulam_e_saem_com_a_conta(banco):
    from pandora_api.adaptadores.dados.trilha_json import CAMINHO_PADRAO, TrilhaEmArquivo
    from pandora_api.adaptadores.persistencia.postgres import CiclosDeTrilhaPostgres, UsuariosPostgres
    from pandora_api.dominio.trilha import CicloDeTrilha
    from pandora_api.dominio.usuario import Usuario

    usuarios, ciclos = UsuariosPostgres(banco), CiclosDeTrilhaPostgres(banco)
    uid = uuid4()
    email = f"pg-trilha-{uid.hex[:8]}@p.local"
    usuarios.adicionar(Usuario(id=uid, email=email, senha_hash="h", criado_em=datetime.now(UTC)))
    etapas = tuple(TrilhaEmArquivo(CAMINHO_PADRAO).etapas()[:3])
    primeiro = CicloDeTrilha(uuid4(), uid, 2, datetime.now(UTC), etapas)
    segundo = CicloDeTrilha(uuid4(), uid, 3, datetime.now(UTC), etapas[:1])
    ciclos.acrescentar(segundo)
    ciclos.acrescentar(primeiro)
    lidos = ciclos.do_usuario(uid)
    assert [c.numero for c in lidos] == [2, 3]
    assert lidos[0].etapas == etapas  # opções e explicações voltam iguais
    with pytest.raises(psycopg.errors.UniqueViolation):
        ciclos.acrescentar(CicloDeTrilha(uuid4(), uid, 2, datetime.now(UTC), etapas))
    ciclos.apagar_do_usuario(uid)
    assert ciclos.do_usuario(uid) == []
    usuarios.apagar_do_usuario(uid)


def test_revisao_e_propagacao_atomica_postgres(banco):
    from pandora_api.adaptadores.persistencia.postgres import TransacoesPostgres, UsuariosPostgres
    from pandora_api.aplicacao.raio_x import Transacoes as CasoTransacoes
    from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Transacao
    from pandora_api.dominio.usuario import Usuario

    usuarios, transacoes = UsuariosPostgres(banco), TransacoesPostgres(banco)
    caso = CasoTransacoes(transacoes, ClassificadorFalso())
    ana, diego = uuid4(), uuid4()
    usuarios.adicionar(
        Usuario(id=ana, email=f"pg-rev-a-{ana.hex[:8]}@p.local", senha_hash="h", criado_em=datetime.now(UTC))
    )
    usuarios.adicionar(
        Usuario(id=diego, email=f"pg-rev-d-{diego.hex[:8]}@p.local", senha_hash="h", criado_em=datetime.now(UTC))
    )
    try:
        def _t(desc: str, valor: int, cat: Categoria, conf: float | None, orig: OrigemCategoria, dia: int) -> Transacao:
            return Transacao(
                uuid4(),
                "conta",
                datetime(2026, 10, dia, 9, tzinfo=FUSO_DA_PESSOA),
                valor,
                FormaPagamento.PIX,
                desc,
                None,
                cat,
                orig,
                conf,
                "lightgbm-teste",
                False,
            )

        alta = _t("MERCADO", -12000, Categoria.ALIMENTACAO, 0.90, OrigemCategoria.MODELO, 5)
        aposta = _t("PIX BET", -5000, Categoria.APOSTAS_BETS, None, OrigemCategoria.MODELO, 6)
        pessoa = _t("PADARIA", -1500, Categoria.ALIMENTACAO, None, OrigemCategoria.PESSOA, 7)
        media = _t("LOJA PARC 1/2", -8000, Categoria.LAZER, 0.89, OrigemCategoria.MODELO, 8)
        baixa = _t("LOJA PARC 2/2", -8000, Categoria.LAZER, 0.40, OrigemCategoria.MODELO, 9)
        mascarada_1 = _t(
            "Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS",
            -3000,
            Categoria.TRANSFERENCIA,
            0.45,
            OrigemCategoria.MODELO,
            10,
        )
        mascarada_2 = _t(
            "Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS",
            -4000,
            Categoria.TRANSFERENCIA,
            0.50,
            OrigemCategoria.MODELO,
            11,
        )
        outro_user = _t("LOJA PARC 1/2", -8000, Categoria.LAZER, 0.30, OrigemCategoria.MODELO, 12)
        transacoes.adicionar(ana, [alta, aposta, pessoa, media, baixa, mascarada_1, mascarada_2])
        transacoes.adicionar(diego, [outro_user])

        itens_rev, total_rev = caso.listar(ana, None, None, 1, 50, para_revisar=True)
        assert total_rev == 4
        assert [t.id for t in itens_rev] == [mascarada_2.id, mascarada_1.id, baixa.id, media.id]

        itens_05, total_05 = caso.listar(ana, None, None, 1, 50, confianca_abaixo_de=0.5)
        assert total_05 == 2
        assert [t.id for t in itens_05] == [mascarada_1.id, baixa.id]

        corrigida = caso.corrigir_categoria(ana, media.id, Categoria.MORADIA)
        assert (
            corrigida.categoria,
            corrigida.origem_categoria,
            corrigida.confianca_categoria,
            corrigida.essencial,
        ) == (
            Categoria.MORADIA,
            OrigemCategoria.PESSOA,
            None,
            True,
        )
        baixa_atual = transacoes.por_id(ana, baixa.id)
        assert (baixa_atual.categoria, baixa_atual.origem_categoria, baixa_atual.confianca_categoria) == (
            Categoria.MORADIA,
            OrigemCategoria.PESSOA,
            None,
        )
        assert transacoes.por_id(diego, outro_user.id).categoria == Categoria.LAZER

        caso.corrigir_categoria(ana, mascarada_1.id, Categoria.ALIMENTACAO)
        assert transacoes.por_id(ana, mascarada_2.id).categoria == Categoria.TRANSFERENCIA
        assert transacoes.por_id(ana, mascarada_2.id).origem_categoria == OrigemCategoria.MODELO
    finally:
        transacoes.apagar_do_usuario(ana)
        transacoes.apagar_do_usuario(diego)
        usuarios.apagar_do_usuario(ana)
        usuarios.apagar_do_usuario(diego)


def test_contraparte_vai_e_volta_do_postgres(banco):
    from pandora_api.adaptadores.persistencia.postgres import TransacoesPostgres, UsuariosPostgres
    from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Transacao
    from pandora_api.dominio.usuario import Usuario

    usuarios, transacoes = UsuariosPostgres(banco), TransacoesPostgres(banco)
    eu = uuid4()
    usuarios.adicionar(Usuario(id=eu, email=f"pg-cp-{eu.hex[:8]}@p.local", senha_hash="h", criado_em=datetime.now(UTC)))
    try:
        salva = Transacao(
            uuid4(),
            "conta",
            datetime(2026, 10, 5, 9, tzinfo=FUSO_DA_PESSOA),
            -1000,
            FormaPagamento.PIX,
            "Pix ***",
            None,
            Categoria.TRANSFERENCIA,
            OrigemCategoria.MODELO,
            0.5,
            "teste",
            False,
            contraparte="a" * 64,
        )
        transacoes.adicionar(eu, [salva])
        assert transacoes.por_id(eu, salva.id).contraparte == "a" * 64

        transacoes.atualizar(eu, replace(salva, contraparte="b" * 64))
        assert transacoes.por_id(eu, salva.id).contraparte == "b" * 64
    finally:
        transacoes.apagar_do_usuario(eu)
        usuarios.apagar_do_usuario(eu)


def test_busca_no_acervo(banco):
    acervo = AcervoPostgres(banco)
    with banco.conexao() as con:
        con.execute("DELETE FROM acervo_trecho")
        for ident, texto in (
            ("a", "O superendividamento é a impossibilidade de pagar as dívidas de consumo."),
            ("b", "O cheque especial tem limite de juros ao mês."),
        ):
            con.execute(
                "INSERT INTO acervo_trecho (id, norma, link, texto, busca) VALUES (%s, %s, %s, %s, %s)",
                (ident, "Norma", "https://exemplo.gov.br", texto, normalizar(texto)),
            )
    try:
        assert [t.texto[:19] for t in acervo.buscar("Estou com dívidas, o que é superendividamento?", 3)] == [
            "O superendividament"
        ]
        assert acervo.buscar("qual a receita de bolo?", 3) == []
        assert acervo.buscar("de a o", 3) == []
    finally:
        with banco.conexao() as con:
            con.execute("DELETE FROM acervo_trecho")
