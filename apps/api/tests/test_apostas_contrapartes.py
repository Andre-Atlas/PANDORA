from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pandora_api.adaptadores.deteccao.apostas import DetectorDeContrapartes
from pandora_api.dominio.apostas import marcar_contrapartes_de_aposta
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, FormaPagamento, OrigemCategoria, Transacao


def _pix(descricao, quando, valor=-5000, categoria=Categoria.TRANSFERENCIA, origem=OrigemCategoria.MODELO):
    return Transacao(
        id=uuid4(),
        conta_id="CC",
        data_hora=quando.replace(tzinfo=FUSO_DA_PESSOA).astimezone(UTC),
        valor_centavos=valor,
        forma_pagamento=FormaPagamento.PIX,
        descricao_mascarada=descricao,
        mcc=None,
        categoria=categoria,
        origem_categoria=origem,
        confianca_categoria=0.9,
        versao_modelo="m",
        essencial=False,
    )


def _rajada(descricao, inicio, quantos=4, **kw):
    return [_pix(descricao, inicio + timedelta(minutes=20 * i), **kw) for i in range(quantos)]


def test_pix_fracionado_de_madrugada_a_uma_intermediadora_vira_aposta():
    lancamentos = _rajada("PIX ENVIADO PAYFAST INTERMEDIACAO", datetime(2026, 7, 15, 23, 45))
    comum = _pix("PIX ENVIADO PADARIA", datetime(2026, 7, 16, 9, 0))

    marcadas = marcar_contrapartes_de_aposta([*lancamentos, comum], DetectorDeContrapartes())

    assert [t.categoria for t in marcadas[:4]] == [Categoria.APOSTAS_BETS] * 4
    assert [t.versao_modelo for t in marcadas[:4]] == [DetectorDeContrapartes.versao_modelo] * 4
    assert marcadas[4].categoria == Categoria.TRANSFERENCIA


def test_a_correcao_da_pessoa_vence():
    nome = "PIX ENVIADO PAYFAST INTERMEDIACAO"
    lancamentos = _rajada(nome, datetime(2026, 7, 15, 23, 45))
    ajustada = _pix(nome, datetime(2026, 7, 16, 0, 20), origem=OrigemCategoria.PESSOA)
    corrigida = [*lancamentos[:3], ajustada]

    marcadas = marcar_contrapartes_de_aposta(corrigida, DetectorDeContrapartes())

    assert marcadas[3].categoria == Categoria.TRANSFERENCIA


def test_extrato_sem_hora_nao_forma_rajada_de_madrugada():
    dia = datetime(2026, 7, 15, 0, 0)
    sem_hora = [_pix("PIX ENVIADO RACHA", dia + timedelta(days=i // 4)) for i in range(8)]

    marcadas = marcar_contrapartes_de_aposta(sem_hora, DetectorDeContrapartes())

    assert all(t.categoria == Categoria.TRANSFERENCIA for t in marcadas)


def test_entrada_nao_vira_aposta_pelo_nome_da_contraparte():
    lancamentos = _rajada("PIX ENVIADO PAYFAST INTERMEDIACAO", datetime(2026, 7, 15, 23, 45))
    entrada = _pix("PIX RECEBIDO PAYFAST INTERMEDIACAO", datetime(2026, 7, 16, 8, 0), valor=9000)

    marcadas = marcar_contrapartes_de_aposta([*lancamentos, entrada], DetectorDeContrapartes())

    assert marcadas[4].categoria == Categoria.TRANSFERENCIA


def test_deposito_fracionado_de_dia_em_empresas_diferentes_vira_aposta():
    inicio = datetime(2026, 10, 11, 12, 24)
    empresas = [
        "TRON GESTAO DE SISTEMA LT",
        "PAYSTRATA LTDA",
        "WLB INTERMEDIACAO DE NEGO",
        "WOLRDPAY PAGAMENTOS LTDA",
    ] * 2
    depositos = [
        _pix(f"Pix - Enviado {empresa}", inicio + timedelta(minutes=12 * i), valor=-1000 * (i % 5 + 1))
        for i, empresa in enumerate(empresas)
    ]
    uber = _pix("Pix - Enviado UBER DO BRASIL TECNOLOGIA", inicio + timedelta(minutes=100), valor=-898)
    entrada = _pix("Pix - Recebido PAYSTRATA LTDA", inicio + timedelta(minutes=110), valor=5000)

    marcadas = marcar_contrapartes_de_aposta([*depositos, uber, entrada], DetectorDeContrapartes())

    assert [t.categoria for t in marcadas[:8]] == [Categoria.APOSTAS_BETS] * 8
    assert [t.categoria for t in marcadas[8:]] == [Categoria.TRANSFERENCIA] * 2


def test_racha_de_conta_de_dia_nao_vira_aposta():
    racha = _rajada("Pix - Enviado RACHA DA CONTA", datetime(2026, 10, 11, 12, 0), quantos=6)

    marcadas = marcar_contrapartes_de_aposta(racha, DetectorDeContrapartes())

    assert all(t.categoria == Categoria.TRANSFERENCIA for t in marcadas)


def test_o_premio_devolvido_pela_mesma_contraparte_entra_como_aposta():
    lancamentos = _rajada("PIX ENVIADO PAYFAST INTERMEDIACAO", datetime(2026, 7, 15, 23, 45))
    premio = _pix("PIX RECEBIDO PREMIO PAYFAST INTERMEDIACAO", datetime(2026, 7, 16, 8, 0), valor=9000)

    marcadas = marcar_contrapartes_de_aposta([*lancamentos, premio], DetectorDeContrapartes())

    assert marcadas[4].categoria == Categoria.APOSTAS_BETS
