"""CSV de banco com coluna `Detalhes` (exportação em Windows-1252): quem recebeu, a hora do Pix e as linhas que não são movimentação.

O trecho abaixo segue o formato de um extrato real de conta corrente; os nomes de pessoa são fictícios.
"""
from datetime import datetime

import pytest

from pandora_ingestion.csv_ import ler_csv
from pandora_ingestion.esquema import FUSO_DA_PESSOA, FormaPagamento

EXTRATO = '''"Data","Lançamento","Detalhes","Nº documento","Valor","Tipo Lançamento"
"29/09/2026","Saldo Anterior","","","0,00",""
"01/10/2026","Pix - Recebido","01/10 11:08 46786961000174 KAIZEN GAMI","11108525323242","0,16","Entrada"
"01/10/2026","Saldo do dia","","","0,16",""
"05/10/2026","Pix - Recebido","03/10 14:13 50836897587 Maria Souza de Lima","31413335660641","624,00","Entrada"
"05/10/2026","Aplicação Poupança","03/10 15:31 JOANA P SOUZA LIMA","600826510066154","-16,07","Saída"
"05/10/2026","Pix - Enviado","05/10 20:30 ATLAS INTERACTIVE BRASIL","100514","-10,00","Saída"
"05/10/2026","Pix - Enviado","05/10 20:35 WOLRDPAY PAGAMENTOS LTDA","100515","-50,00","Saída"
"05/10/2026","Pix - Enviado","05/10 22:20 ECC intermediação de negó","100510","-13,00","Saída"
"06/10/2026","Pix - Rejeitado","06/10 20:31 Erro. Tempo excedido","62030317948871","50,00","Entrada"
"06/10/2026","Pix - Enviado","06/10 07:45 MAISI DE JESUS DE ALMEIDA","100604","-50,00","Saída"
"06/10/2026","Recebimentos Diversos","37.116.704/0001-34 FUNDACAO DE EMPREEN","186871","1.500,00","Entrada"
"11/01/2027","Pix - Enviado","30/12 23:50 PAYSTRATA LTDA","110101","-10,00","Saída"
"31/01/2027","S A L D O","","","0,00",""
'''.encode("cp1252")


@pytest.fixture(scope="module")
def leitura():
    return ler_csv(EXTRATO)


def _por(leitura, trecho):
    achadas = [t for t in leitura.transacoes if trecho in t.descricao_mascarada]
    assert len(achadas) == 1, (trecho, [t.descricao_mascarada for t in leitura.transacoes])
    return achadas[0]


def test_saldo_e_pix_rejeitado_nao_viram_transacao(leitura):
    assert len(leitura.transacoes) == 9
    assert not leitura.avisos
    descricoes = " ".join(t.descricao_mascarada.lower() for t in leitura.transacoes)
    assert "saldo" not in descricoes and "rejeitado" not in descricoes
    assert sum(t.valor_centavos for t in leitura.transacoes if t.valor_centavos > 0) == 16 + 62400 + 150000


def test_o_horario_do_pix_vem_do_detalhe_e_nao_da_meia_noite(leitura):
    envio = _por(leitura, "ECC")
    assert envio.data_hora == datetime(2026, 10, 5, 22, 20, tzinfo=FUSO_DA_PESSOA)
    assert all(t.data_hora.time().isoformat() != "00:00:00" for t in leitura.transacoes if "Pix" in t.descricao_mascarada)


def test_o_dia_do_pix_pode_ser_anterior_ao_dia_do_lancamento(leitura):
    recebido = next(t for t in leitura.transacoes if t.valor_centavos == 62400)
    assert recebido.data_hora == datetime(2026, 10, 3, 14, 13, tzinfo=FUSO_DA_PESSOA)


def test_pix_de_dezembro_lancado_em_janeiro_fica_no_ano_anterior(leitura):
    envio = _por(leitura, "PAYSTRATA")
    assert envio.data_hora == datetime(2026, 12, 30, 23, 50, tzinfo=FUSO_DA_PESSOA)


def test_a_empresa_que_recebeu_chega_ao_detector(leitura):
    for nome in ["ATLAS INTERACTIVE BRASIL", "WOLRDPAY PAGAMENTOS LTDA", "KAIZEN GAMI", "FUNDACAO DE EMPREEN"]:
        assert nome in _por(leitura, nome).descricao_mascarada
    assert "intermedia" in _por(leitura, "ECC").descricao_mascarada


def test_nome_de_pessoa_continua_mascarado(leitura):
    todas = " ".join(t.descricao_mascarada for t in leitura.transacoes)
    for pii in ["Maria", "Souza", "JOANA", "MAISI", "ALMEIDA", "46786961000174", "50836897587", "37.116.704"]:
        assert pii not in todas, pii


def test_o_texto_original_com_o_destinatario_fica_so_em_memoria(leitura):
    envio = next(t for t in leitura.transacoes if "MAISI" in t.descricao_original)
    assert "MAISI" not in envio.descricao_mascarada
    assert "descricao_original" not in envio.como_dict()


def test_forma_de_pagamento_vem_do_lancamento(leitura):
    assert _por(leitura, "WOLRDPAY").forma_pagamento == FormaPagamento.PIX


def test_coluna_tipo_lancamento_da_o_sinal():
    csv = '"Data","Lançamento","Detalhes","Valor","Tipo Lançamento"\n"05/10/2026","Pix - Enviado","05/10 20:30 LOJA X LTDA","10,00","Saída"\n'
    assert ler_csv(csv.encode("cp1252")).transacoes[0].valor_centavos == -1000


def test_csv_sem_detalhes_continua_como_antes():
    csv = '"Data","Descrição","Valor"\n"05/10/2026","PIX ENVIADO LOJA X LTDA","-10,00"\n'
    t = ler_csv(csv.encode("utf-8")).transacoes[0]
    assert t.data_hora == datetime(2026, 10, 5, tzinfo=FUSO_DA_PESSOA)
    assert t.descricao_mascarada == "PIX ENVIADO LOJA X LTDA"


@pytest.mark.parametrize(
    ("descricao", "forma"),
    [
        ("Compra no débito - PADARIA", FormaPagamento.CARTAO_DEBITO),
        ("COMPRA NO DEBITO - PADARIA", FormaPagamento.CARTAO_DEBITO),
        ("Compra no crédito - LOJA", FormaPagamento.CARTAO_CREDITO),
        ("Débito em conta", FormaPagamento.DEBITO_AUTOMATICO),
        ("Débito automático - ENERGIA", FormaPagamento.DEBITO_AUTOMATICO),
        ("Pagamento de título - CONDOMINIO", FormaPagamento.BOLETO),
        ("Transferência enviada pelo Pix - LOJA X LTDA", FormaPagamento.PIX),
    ],
)
def test_forma_de_pagamento_com_e_sem_acento(descricao, forma):
    csv = f"Data,Valor,Identificador,Descrição\n03/08/2026,-7.00,abc,{descricao}\n"
    assert ler_csv(csv.encode()).transacoes[0].forma_pagamento == forma
