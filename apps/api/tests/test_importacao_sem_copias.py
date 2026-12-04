"""A mesma entrada vinda de fontes ou formatos diferentes entra uma vez só.

Caso real: o Pix de R$ 700 de 03/11 e a bolsa de 27/11 apareciam quatro vezes cada (CSV, PDF, CSV reenviado
depois de mudar a máscara e Open Finance), e a renda do orçamento saía quase quatro vezes maior.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from falsos import ClassificadorFalso

from pandora_api.adaptadores.persistencia.memoria import TransacoesEmMemoria
from pandora_api.aplicacao.importacao import PREFIXO_OPEN_FINANCE, Importador
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, TransacaoLida

CSV = "Transferência recebida pelo Pix - *** - *** - BCO DO BRASIL S.A. (0001) *** ***"
PDF = "Transferência recebida pelo Pix *** - *** - BCO DO BRASIL S.A. (0001) *** ***"
CSV_COM_OUTRA_MASCARA = "Transferência recebida pelo Pix - *** - *** - BCO DO BRASIL S.A. (0001) Agência: 2727 ***"


def _lida(descricao: str, valor: int = 70_000, dia: int = 3, conta: str = "principal", id_externo=None):
    return TransacaoLida(
        conta_id=conta,
        data_hora=datetime(2026, 11, dia, 12, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=valor,
        forma_pagamento=FormaPagamento.PIX,
        descricao_mascarada=descricao,
        descricao_original=descricao,
        id_externo=id_externo,
    )


def _do_banco(descricao: str = "Transferência Recebida|***", valor: int = 70_000, dia: int = 3, id_="of-1"):
    return _lida(descricao, valor, dia, conta=f"{PREFIXO_OPEN_FINANCE}conta", id_externo=id_)


def _cenario():
    repositorio = TransacoesEmMemoria()
    return repositorio, Importador(repositorio, ClassificadorFalso()), uuid4()


def test_o_mesmo_mes_em_pdf_e_csv_entra_uma_vez():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV)])
    resultado = importador.de_arquivo(eu, [_lida(PDF)])
    assert resultado.novas == 0 and resultado.repetidas == 1
    assert [t.descricao_mascarada for t in repositorio.do_mes(eu, "2026-11")] == [CSV]


def test_arquivo_reenviado_depois_de_a_mascara_mudar_nao_duplica():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV)])
    assert importador.de_arquivo(eu, [_lida(CSV_COM_OUTRA_MASCARA)]).repetidas == 1
    assert len(repositorio.do_mes(eu, "2026-11")) == 1


def test_dois_cafes_iguais_no_mesmo_dia_continuam_dois():
    repositorio, importador, eu = _cenario()
    cafe = _lida("Compra no débito - CAFE", valor=-700)
    assert importador.de_arquivo(eu, [cafe, cafe]).novas == 2
    # Reenviado em outro formato, com um café a mais: só o terceiro entra.
    resultado = importador.de_arquivo(eu, [_lida("Compra no débito CAFE", valor=-700)] * 3)
    assert (resultado.novas, resultado.repetidas) == (1, 2)
    assert len(repositorio.do_mes(eu, "2026-11")) == 3


def test_mesmo_valor_em_dia_diferente_e_outro_lancamento():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV, dia=3)])
    assert importador.de_arquivo(eu, [_lida(PDF, dia=4)]).novas == 1


def test_entrada_e_saida_do_mesmo_valor_nao_se_anulam():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV, valor=70_000)])
    assert importador.de_arquivo(eu, [_lida(PDF, valor=-70_000)]).novas == 1


def test_o_banco_nao_traz_de_novo_o_que_o_arquivo_trouxe():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV)])
    resultado = importador.do_open_finance(eu, [_do_banco()])
    assert (resultado.novas, resultado.parecidas_com_arquivo) == (0, 1)
    assert [t.descricao_mascarada for t in repositorio.do_mes(eu, "2026-11")] == [CSV]
    # A cada atualização do banco, continua de fora.
    assert importador.do_open_finance(eu, [_do_banco()]).novas == 0


def test_o_banco_pode_datar_o_pix_no_dia_seguinte():
    """Caso real: o Pix de R$ 120 de 25/11 no extrato veio do banco com 26/11."""
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV, valor=12_000, dia=25)])
    assert importador.do_open_finance(eu, [_do_banco(valor=12_000, dia=26)]).novas == 0


def test_arquivo_enviado_depois_do_banco_nao_duplica():
    repositorio, importador, eu = _cenario()
    importador.do_open_finance(eu, [_do_banco()])
    resultado = importador.de_arquivo(eu, [_lida(CSV)])
    assert (resultado.novas, resultado.repetidas, resultado.parecidas_com_banco) == (0, 0, 1)
    assert len(repositorio.do_mes(eu, "2026-11")) == 1


def test_o_que_so_o_banco_tem_continua_entrando():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida(CSV)])
    assert importador.do_open_finance(eu, [_do_banco(), _do_banco(valor=15_000, id_="of-2")]).novas == 1
    assert len(repositorio.do_mes(eu, "2026-11")) == 2


def test_dois_lancamentos_do_banco_com_mesmo_dia_e_valor_continuam_dois():
    """O banco dá um id por lançamento: duas passagens de R$ 5,50 no mesmo dia são duas."""
    repositorio, importador, eu = _cenario()
    onibus = [_do_banco("Brb Mobilida*Bus", -550, id_="a"), _do_banco("Brb Mobilida*Bus", -550, id_="b")]
    assert importador.do_open_finance(eu, onibus).novas == 2


def test_compra_no_cartao_nao_e_o_mesmo_lancamento_da_conta():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida("Compra no débito - PROPARK ESTACIONAMEN", valor=-500, dia=10)])
    cartao = replace(_do_banco("Lev*Servico de Estacio", -500, dia=9), forma_pagamento=FormaPagamento.CARTAO_CREDITO)
    assert importador.do_open_finance(eu, [cartao]).novas == 1


def test_arquivos_de_bancos_diferentes_com_o_mesmo_valor_no_dia_continuam_dois():
    repositorio, importador, eu = _cenario()
    importador.de_arquivo(eu, [_lida("Compra no débito - MERCADO BOM", valor=-5_000)])
    assert importador.de_arquivo(eu, [_lida("COMPRA CARTAO FARMACIA X", valor=-5_000, conta="itau")]).novas == 1
