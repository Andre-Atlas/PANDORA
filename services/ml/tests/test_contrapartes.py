from datetime import datetime, timedelta

from pandora_ml.apostas.contrapartes import (
    _unificar_chaves,
    chave_da_contraparte,
    contrapartes_com_rajada_noturna,
    depositos_fracionados,
    e_retorno_de_pix,
)


def _envios(descricao, inicio, quantos, passo_min=20):
    return [(inicio + timedelta(minutes=passo_min * i), -5000, descricao) for i in range(quantos)]


def test_a_chave_junta_as_grafias_da_mesma_contraparte():
    chaves = {
        chave_da_contraparte(d)
        for d in [
            "PIX ENVIADO PAYFAST INTERMEDIACAO",
            "PAYFAST *REF2870",
            "PIX RECEBIDO PREMIO PAYFAST INTERMEDIACAO",
            "PAGBET*PAYFAST",
        ]
    }

    assert chaves == {"PAYFAST"}


def test_rajadas_de_madrugada_em_dois_dias_marcam_a_contraparte():
    lancamentos = _envios("PIX ENVIADO CARTEIRA DIGITAL XPAY", datetime(2026, 6, 24, 0, 30), 3) + _envios(
        "PIX ENVIADO CARTEIRA DIGITAL XPAY", datetime(2026, 7, 16, 23, 50), 3
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == {"CARTEIRA"}


def test_uma_rajada_de_tres_num_dia_so_nao_basta():
    envios = _envios("PIX ENVIADO CARTEIRA DIGITAL XPAY", datetime(2026, 6, 24, 0, 30), 3)
    assert contrapartes_com_rajada_noturna(envios) == frozenset()


def test_uma_rajada_longa_de_madrugada_basta():
    envios = _envios("PIX ENVIADO PAYFAST INTERMEDIACAO", datetime(2026, 7, 15, 23, 45), 4)
    assert contrapartes_com_rajada_noturna(envios) == {"PAYFAST"}


def test_rajada_de_dia_nao_marca():
    lancamentos = _envios("PIX ENVIADO RACHA DA CONTA", datetime(2026, 6, 24, 12, 0), 5) + _envios(
        "PIX ENVIADO RACHA DA CONTA", datetime(2026, 7, 24, 12, 0), 5
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()


# --- depósito fracionado em empresas de pagamento (extrato real de outubro/2026) ---


def _pix(dia, hora, minuto, centavos, nome):
    return (datetime(2026, 10, dia, hora, minuto), -centavos, f"Pix - Enviado {nome}")


def test_uma_rajada_forte_num_dia_so_marca_mesmo_de_dia():
    # 11/10, meio-dia: 6 envios de R$ 10 a 50 a 4 empresas que nenhuma lista conhece, em menos de 2 horas.
    lancamentos = [
        _pix(11, 12, 24, 1000, "TRON GESTAO DE SISTEMA LT"),
        _pix(11, 12, 27, 1000, "PAYSTRATA LTDA"),
        _pix(11, 12, 35, 2000, "TRON GESTAO DE SISTEMA LT"),
        _pix(11, 12, 39, 3000, "VITTA COMERCIO E SERVICOS"),
        _pix(11, 12, 45, 1000, "PAYSTRATA LTDA"),
        _pix(11, 13, 8, 5000, "WOLRDPAY PAGAMENTOS LTDA"),
    ]

    assert len(depositos_fracionados(lancamentos)) == 6


def test_um_dia_de_compras_pequenas_e_redondas_nao_marca():
    # Feira ou festa: 5 Pix de R$ 10 a 30 a 4 barracas, todos no mesmo dia. Sozinho, isso não acusa ninguém.
    lancamentos = [
        _pix(11, 12, 24, 1000, "BARRACA DO ZE LTDA"),
        _pix(11, 12, 27, 2000, "CHURRASCO DA MARIA LTDA"),
        _pix(11, 12, 35, 1000, "SORVETES ARTESANAIS LTDA"),
        _pix(11, 12, 39, 3000, "ARTESANATO LOCAL LTDA"),
        _pix(11, 12, 52, 2000, "BARRACA DO ZE LTDA"),
    ]

    assert depositos_fracionados(lancamentos) == frozenset()


def test_rajadas_pequenas_em_dois_dias_diferentes_marcam():
    primeiro = [_pix(6, 20, 30, 5000, "WOLRDPAY PAGAMENTOS LTDA"), _pix(6, 20, 34, 1000, "MOVIX GESTAO BR LTDA"),
                _pix(6, 20, 49, 1000, "ATLAS INTERACTIVE BRASIL")]
    segundo = [_pix(11, 12, 24, 1000, "TRON GESTAO DE SISTEMA LT"), _pix(11, 12, 27, 1000, "PAYSTRATA LTDA"),
               _pix(11, 12, 35, 2000, "TRON GESTAO DE SISTEMA LT")]

    assert depositos_fracionados(primeiro) == frozenset()
    assert depositos_fracionados(segundo) == frozenset()
    assert len(depositos_fracionados(primeiro + segundo)) == 6


def test_deposito_fracionado_a_noite_e_de_madrugada_tambem_marca():
    noite = [_pix(6, 20, 30, 5000, "WOLRDPAY PAGAMENTOS LTDA"), _pix(6, 20, 34, 1000, "MOVIX GESTAO BR LTDA"),
             _pix(6, 20, 49, 1000, "ATLAS INTERACTIVE BRASIL")]
    madrugada = [_pix(19, 2, 51, 2000, "ALM TECHNOLOGY LTDA"), _pix(19, 2, 57, 1000, "CAPITAL PARTICIPACOES LTD"),
                 _pix(19, 3, 2, 1000, "CAPITAL PARTICIPACOES LTD")]

    assert len(depositos_fracionados(noite + madrugada)) == 6


def test_a_contraparte_da_rajada_leva_junto_o_envio_pequeno_de_outro_dia():
    lancamentos = [
        _pix(6, 20, 30, 5000, "WOLRDPAY PAGAMENTOS LTDA"),
        _pix(6, 20, 34, 1000, "MOVIX GESTAO BR LTDA"),
        _pix(6, 20, 49, 1000, "ATLAS INTERACTIVE BRASIL"),
        _pix(9, 23, 35, 1000, "WLB INTERMEDIACAO DE NEGO"),  # sozinho, noutro dia
        _pix(11, 12, 24, 1000, "TRON GESTAO DE SISTEMA LT"),
        _pix(11, 12, 45, 3000, "WLB INTERMEDIACAO DE NEGO"),
        _pix(11, 12, 52, 2000, "PAYSTRATA LTDA"),
    ]

    assert depositos_fracionados(lancamentos) == {0, 1, 2, 3, 4, 5, 6}


def test_racha_de_conta_para_a_mesma_contraparte_nao_marca():
    racha = [_pix(11, 12 + i // 3, 20 * (i % 3), 5000, "RACHA DA CONTA") for i in range(5)]
    assert depositos_fracionados(racha) == frozenset()


def test_compras_de_valor_quebrado_na_mesma_hora_nao_marcam():
    lancamentos = [
        _pix(6, 7, 43, 2994, "UBER DO BRASIL TECNOLOGIA"),
        _pix(6, 8, 40, 705, "ISM ALIMENTACAO E SERVICO"),
        _pix(6, 11, 57, 2300, "CHURRASCO GREGO IN HOUSE"),
        _pix(6, 12, 10, 3517, "DONA DE CASA S A"),
    ]

    assert depositos_fracionados(lancamentos) == frozenset()


def test_envio_acima_de_cem_reais_e_pessoa_mascarada_ficam_de_fora():
    lancamentos = [
        _pix(6, 6, 36, 60000, "WOLRDPAY PAGAMENTOS LTDA"),
        _pix(6, 6, 40, 25000, "PAYSTRATA LTDA"),
        _pix(6, 6, 45, 5000, "***"),
        _pix(6, 6, 50, 5000, "***"),
        _pix(6, 6, 55, 5000, "***"),
    ]

    assert depositos_fracionados(lancamentos) == frozenset()


def test_compra_no_cartao_nao_e_deposito():
    lancamentos = [(datetime(2026, 10, 6, 12, i), -1000, f"COMPRA CARTAO LOJA {i}") for i in range(0, 40, 10)]

    assert depositos_fracionados(lancamentos) == frozenset()


def test_compra_no_cartao_na_mesma_loja_de_madrugada_nao_conta():
    lancamentos = _envios("COMPRA DEBITO POSTO CENTRAL", datetime(2026, 6, 24, 0, 0), 5) + _envios(
        "COMPRA DEBITO POSTO CENTRAL", datetime(2026, 7, 24, 0, 0), 5
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()


def test_pix_para_pessoas_diferentes_nao_vira_a_mesma_contraparte():
    pessoas = ("MARIA EDUARDA DOS ANJOS", "CARLOS SOUZA LIMA")
    nomes = {chave_da_contraparte(f"Transferência enviada pelo Pix|{n}") for n in pessoas}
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


def test_madrugada_de_pix_para_a_familia_nao_e_aposta():
    lancamentos = _envios("PIX ENVIADO CONTATO 03", datetime(2026, 6, 24, 23, 10), 4) + _envios(
        "PIX ENVIADO CONTATO 03", datetime(2026, 7, 2, 23, 30), 3
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()


def test_premio_da_mesma_contraparte_fecha_o_ciclo_a_qualquer_hora():
    lancamentos = _envios("PIX ENVIADO PAYFAST INTERMEDIACAO", datetime(2026, 3, 25, 10, 0), 2) + [
        (datetime(2026, 3, 25, 13, 0), 20_222, "PIX RECEBIDO PREMIO PAYFAST INTERMEDIACAO")
    ]

    assert contrapartes_com_rajada_noturna(lancamentos) == {"PAYFAST"}


def test_premio_sem_envio_antes_nao_marca():
    lancamentos = [(datetime(2026, 3, 25, 13, 0), 20_222, "PIX RECEBIDO PREMIO SORTEIO LOJA")] + _envios(
        "PIX ENVIADO SORTEIO LOJA", datetime(2026, 3, 27, 10, 0), 1
    )

    assert contrapartes_com_rajada_noturna(lancamentos) == frozenset()


def test_nome_que_comeca_por_uma_letra_ou_numero_nao_vira_chave_de_uma_letra():
    assert chave_da_contraparte("PIX ENVIADO Z-ARENAJOGOS BRASIL") == "Z ARENAJOGOS"
    assert chave_da_contraparte("PIX ENVIADO 77 SERVICOS LTDA") == "77 SERVICOS"
    moveis = chave_da_contraparte("PIX ENVIADO Z LAR DOS MOVEIS")
    assert moveis != chave_da_contraparte("PIX ENVIADO Z-ARENAJOGOS BRASIL")
    assert chave_da_contraparte("PIX ENVIADO PAYFAST INTERMEDIACAO") == "PAYFAST"


def test_nome_cortado_pelo_banco_e_a_mesma_contraparte_mas_palavra_parecida_nao():
    chaves = ["Z ARENAJOGOS", "Z ARENAJO", "PAGAMENTO", "PAGAMENTOS", "OMEGA GAMING", "OMEGA GAMI"]
    destino = _unificar_chaves(chaves)

    assert destino["Z ARENAJO"] == "Z ARENAJOGOS"
    assert destino["OMEGA GAMI"] == "OMEGA GAMING"
    assert destino["PAGAMENTO"] == "PAGAMENTO"  # uma palavra só: PAGAMENTO não é PAGAMENTOS cortado


def _retornos(descricao, momentos, valor=3000):
    return [(m, valor, descricao) for m in momentos]


def test_envios_pequenos_e_retornos_em_24h_marcam_a_empresa_mesmo_sem_a_palavra_premio():
    envios = _envios("PIX ENVIADO ZETA PAGAMENTOS", datetime(2026, 8, 3, 10, 0), 3, passo_min=40)
    retornos = _retornos("PIX RECEBIDO ZETA PAGAMENTOS", [datetime(2026, 8, 3, 14, 0), datetime(2026, 8, 4, 9, 0)])

    assert contrapartes_com_rajada_noturna(envios + retornos) == {"ZETA"}


def test_o_ciclo_de_retorno_funciona_com_o_nome_cortado_no_recebido():
    envios = _envios("PIX ENVIADO Z-ARENAJOGOS BRASIL", datetime(2026, 8, 3, 10, 0), 3, passo_min=40)
    retornos = _retornos("PIX RECEBIDO Z-ARENAJO", [datetime(2026, 8, 3, 14, 0), datetime(2026, 8, 4, 9, 0)])

    marcadas = contrapartes_com_rajada_noturna(envios + retornos)

    assert {"Z ARENAJOGOS", "Z ARENAJO"} <= marcadas  # a API consulta pela chave bruta de cada lançamento


def test_um_so_retorno_ou_retorno_fora_de_24h_nao_marca():
    envios = _envios("PIX ENVIADO ZETA PAGAMENTOS", datetime(2026, 8, 3, 10, 0), 3, passo_min=40)

    um_retorno = _retornos("PIX RECEBIDO ZETA PAGAMENTOS", [datetime(2026, 8, 3, 14, 0)])
    assert contrapartes_com_rajada_noturna(envios + um_retorno) == frozenset()
    tarde = _retornos("PIX RECEBIDO ZETA PAGAMENTOS", [datetime(2026, 8, 6, 14, 0), datetime(2026, 8, 7, 14, 0)])
    assert contrapartes_com_rajada_noturna(envios + tarde) == frozenset()


def test_poucos_envios_pequenos_ou_valores_quebrados_nao_formam_ciclo():
    retornos = _retornos("PIX RECEBIDO ZETA PAGAMENTOS", [datetime(2026, 8, 3, 14, 0), datetime(2026, 8, 4, 9, 0)])
    dois = _envios("PIX ENVIADO ZETA PAGAMENTOS", datetime(2026, 8, 3, 10, 0), 2, passo_min=40)
    inicio = datetime(2026, 8, 3, 10, 0)
    quebrados = [(inicio + timedelta(minutes=40 * i), -4783, "PIX ENVIADO ZETA PAGAMENTOS") for i in range(3)]

    assert contrapartes_com_rajada_noturna(dois + retornos) == frozenset()
    assert contrapartes_com_rajada_noturna(quebrados + retornos) == frozenset()


def test_ida_e_volta_com_contato_da_agenda_nao_e_aposta():
    envios = _envios("PIX ENVIADO CONTATO 07", datetime(2026, 8, 3, 10, 0), 3, passo_min=40)
    retornos = _retornos("PIX RECEBIDO CONTATO 07", [datetime(2026, 8, 3, 14, 0), datetime(2026, 8, 4, 9, 0)])

    assert contrapartes_com_rajada_noturna(envios + retornos) == frozenset()


def test_devolucao_e_estorno_nao_sao_retorno_de_aposta():
    assert e_retorno_de_pix(3000, "PIX RECEBIDO ZETA PAGAMENTOS")
    assert not e_retorno_de_pix(3000, "Pix-Envio devolvido ZETA PAGAMENTOS")
    assert not e_retorno_de_pix(3000, "PIX ESTORNO ZETA PAGAMENTOS")
    assert not e_retorno_de_pix(-3000, "PIX ENVIADO ZETA PAGAMENTOS")
    assert not e_retorno_de_pix(3000, "COMPRA CARTAO ZETA PAGAMENTOS")



def test_pix_pequeno_e_redondo_a_contato_da_familia_nao_e_deposito_fracionado():
    def envio(dia, hora, minuto, quem):
        return (datetime(2026, 10, dia, hora, minuto), -2000, f"PIX ENVIADO {quem}")

    familia = [envio(dia, 12, 20 * i, f"CONTATO 0{i + 1}") for dia in (11, 12) for i in range(3)]
    empresas = [envio(dia, 12, 50, "LOJA A") for dia in (11, 12)]

    assert depositos_fracionados(familia + empresas) == frozenset()
