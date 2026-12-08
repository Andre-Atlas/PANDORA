"""No mês que ainda corre, o Raio-X mostra o salário que o histórico diz que vai entrar."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from falsos import ClassificadorFalso, lancamento

from pandora_api.adaptadores.persistencia.memoria import TransacoesEmMemoria
from pandora_api.aplicacao.importacao import Importador
from pandora_api.aplicacao.raio_x import Transacoes
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria

SALARIO = "Transferência Recebida - EMPRESA EXEMPLO"


class _Hoje:
    def agora(self) -> datetime:
        return datetime(2026, 12, 6, 12, tzinfo=FUSO_DA_PESSOA)


def _entrada(mes: int, valor: int, descricao: str = SALARIO):
    lida = lancamento(f"{mes}-{valor}", valor, descricao=descricao, mcc=None, categoria=Categoria.RENDA)
    return replace(lida, data_hora=datetime(2026, mes, 3, tzinfo=FUSO_DA_PESSOA))


def _mercado(mes: int = 12, valor: int = -7_000):
    lida = lancamento(f"m{mes}{valor}", valor, categoria=Categoria.ALIMENTACAO)
    return replace(lida, data_hora=datetime(2026, mes, 4, tzinfo=FUSO_DA_PESSOA))


def _roupa(valor: int = -12_000):
    lida = lancamento(f"r{valor}", valor, descricao="LOJA DE ROUPAS", mcc="5651", categoria=Categoria.COMPRAS_IMPULSO)
    return replace(lida, data_hora=datetime(2026, 12, 5, tzinfo=FUSO_DA_PESSOA))


def _raio_x(*lidas, mes: str = "2026-12"):
    repo, classificador, usuario = TransacoesEmMemoria(), ClassificadorFalso(), uuid4()
    Importador(repo, classificador).de_arquivo(usuario, list(lidas))
    return Transacoes(repo, classificador, relogio=_Hoje()).raio_x(usuario, mes)


def _historico(*meses: int):
    return [_entrada(m, 150_000) for m in meses]


def test_sem_salario_no_mes_espera_o_dos_meses_anteriores():
    r = _raio_x(*_historico(9, 10, 11), _entrada(11, 70_000, "Pix recebido - ***"), _mercado())
    assert r.salario_esperado_centavos == 150_000
    assert r.meses_do_salario_esperado == ("2026-09", "2026-10", "2026-11")
    assert (r.renda_centavos, r.folga_centavos) == (0, -7_000)  # o que já entrou não muda


def test_salario_que_ja_entrou_nao_e_esperado():
    r = _raio_x(*_historico(10, 11), _entrada(12, 148_000), _mercado())
    assert r.salario_esperado_centavos is None


def test_adiantamento_ainda_deixa_o_salario_a_esperar():
    r = _raio_x(*_historico(10, 11), _entrada(12, 60_000, "ADIANTAMENTO SALARIAL"), _mercado())
    assert r.salario_esperado_centavos == 150_000


def test_sem_salario_no_mes_passado_nada_e_esperado():
    assert _raio_x(*_historico(9, 10), _mercado()).salario_esperado_centavos is None


def test_um_mes_so_de_salario_nao_basta():
    assert _raio_x(_entrada(11, 150_000, "SALARIO"), _mercado()).salario_esperado_centavos is None


def test_mes_fechado_nao_espera_nada():
    r = _raio_x(*_historico(8, 9, 10), _mercado(11), mes="2026-11")
    assert r.salario_esperado_centavos is None


def test_guarda_o_essencial_que_falta_e_desconta_todos_os_gastos():
    r = _raio_x(*_historico(9, 10, 11), _mercado(9, -60_000), _mercado(10, -40_000), _mercado(11, -50_000),
                _mercado(), _roupa())
    assert (r.essencial_esperado_centavos, r.meses_do_essencial_esperado) == (50_000, ("2026-09", "2026-10", "2026-11"))
    assert r.a_guardar_centavos == 43_000  # 500 esperados − 70 já pagos
    assert r.margem_folga_centavos == 150_000 - 19_000 - 43_000


def test_essencial_ja_pago_acima_do_esperado_nao_guarda_nada():
    r = _raio_x(*_historico(10, 11), _mercado(10, -5_000), _mercado(11, -5_000), _mercado())
    assert r.a_guardar_centavos == 0
    assert r.margem_folga_centavos == 150_000 - 7_000


def test_margem_pode_ficar_negativa():
    r = _raio_x(*_historico(10, 11), _mercado(10, -100_000), _mercado(11, -100_000), _roupa(-120_000))
    assert r.margem_folga_centavos == 150_000 - 120_000 - 100_000


def test_mes_fechado_nao_tem_a_guardar_nem_margem():
    r = _raio_x(*_historico(8, 9, 10), _mercado(11), mes="2026-11")
    assert (r.a_guardar_centavos, r.margem_folga_centavos) == (None, None)
