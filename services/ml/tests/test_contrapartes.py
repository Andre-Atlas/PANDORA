from datetime import datetime, timedelta

from pandora_ml.apostas.contrapartes import chave_da_contraparte, contrapartes_com_rajada_noturna


def _envios(descricao, inicio, quantos, passo_min=20):
    return [(inicio + timedelta(minutes=passo_min * i), -5000, descricao) for i in range(quantos)]


def test_a_chave_junta_as_grafias_da_mesma_contraparte():
    chaves = {
        chave_da_contraparte(d)
        for d in ["PIX ENVIADO PAYFAST INTERMEDIACAO", "PAYFAST *REF2870", "PIX RECEBIDO PREMIO PAYFAST INTERMEDIACAO", "PAGBET*PAYFAST"]
    }

    assert chaves == {"PAYFAST"}


def test_rajadas_de_madrugada_em_dois_dias_marcam_a_contraparte():
    lancamentos = _envios("PIX ENVIADO CARTEIRA DIGITAL XPAY", datetime(2026, 6, 24, 0, 30), 3) + _envios(
        "PIX ENVIADO CARTEIRA DIGITAL XPAY", datetime(2026, 7, 16, 23, 50), 3
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == {"CARTEIRA"}


def test_uma_rajada_de_tres_num_dia_so_nao_basta():
    assert contrapartes_com_rajada_noturna(_envios("PIX ENVIADO CARTEIRA DIGITAL XPAY", datetime(2026, 6, 24, 0, 30), 3)) == frozenset()


def test_uma_rajada_longa_de_madrugada_basta():
    assert contrapartes_com_rajada_noturna(_envios("PIX ENVIADO PAYFAST INTERMEDIACAO", datetime(2026, 7, 15, 23, 45), 4)) == {"PAYFAST"}


def test_rajada_de_dia_nao_marca():
    lancamentos = _envios("PIX ENVIADO RACHA DA CONTA", datetime(2026, 6, 24, 12, 0), 5) + _envios(
        "PIX ENVIADO RACHA DA CONTA", datetime(2026, 7, 24, 12, 0), 5
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()


def test_compra_no_cartao_na_mesma_loja_de_madrugada_nao_conta():
    lancamentos = _envios("COMPRA DEBITO POSTO CENTRAL", datetime(2026, 6, 24, 0, 0), 5) + _envios(
        "COMPRA DEBITO POSTO CENTRAL", datetime(2026, 7, 24, 0, 0), 5
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()


def test_pix_para_pessoas_diferentes_nao_vira_a_mesma_contraparte():
    nomes = {chave_da_contraparte(f"Transferência enviada pelo Pix|{n}") for n in ("MARIA EDUARDA DOS ANJOS", "CARLOS SOUZA LIMA")}
    assert len(nomes) == 2 and "TRANSFERENCIA" not in nomes
    assert chave_da_contraparte("Transferência enviada pelo Pix|MARIA EDUARDA DOS ANJOS") == "MARIA EDUARDA"


def test_destinatario_mascarado_nao_agrupa():
    assert chave_da_contraparte("Transferência enviada pelo Pix *** - *** - NU PAGAMENTOS - IP (0260) *** ***") == ""


def test_pix_noturnos_para_pessoas_diferentes_nao_acusam_ninguem():
    madrugada = datetime(2026, 6, 24, 23, 50)
    lancamentos = [
        (madrugada + timedelta(minutes=20 * i), -2000, f"Transferência enviada pelo Pix|{nome}")
        for i, nome in enumerate(["ANA PAULA REIS", "BRUNO LIMA COSTA", "CARLA MENDES", "DIEGO ROCHA ALVES"])
    ]
    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()
