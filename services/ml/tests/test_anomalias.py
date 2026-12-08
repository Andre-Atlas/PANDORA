from datetime import datetime, timedelta

from pandora_ml.anomalias import LIMIAR, Lancamento, avaliar

INICIO = datetime(2026, 8, 1, 12, 0)


def _historico(quantos=90):
    """Compras comuns de dia, valores parecidos, nos mesmos lugares."""
    lugares = ("PADARIA CENTRAL", "MERCADO BOM", "FARMACIA SAUDE")
    return [
        Lancamento(
            f"h{i}",
            INICIO + timedelta(days=i, minutes=i * 7 % 180),
            -(1500 + i % 9 * 100),
            "DEBIT_CARD",
            f"COMPRA {lugares[i % 3]} {i}",
        )
        for i in range(quantos)
    ]


def _avaliar(*novas):
    resultados = avaliar(_historico() + list(novas), frozenset(x.id for x in novas))
    return {r.id: r for r in resultados}


def _quando(dias, hora, minuto=0):
    return (INICIO + timedelta(days=dias)).replace(hour=hora, minute=minuto)


def test_pix_alto_de_madrugada_para_destino_novo_e_atipico():
    golpe = Lancamento("g", _quando(95, 2, 13), -90_000, "PIX", "PIX ENVIADO CONTA NOVA")

    resultado = _avaliar(golpe)["g"]

    assert resultado.pontuacao >= LIMIAR
    assert any("madrugada" in m for m in resultado.motivos)


def test_transferencias_altas_em_sequencia_sao_atipicas():
    a = Lancamento("a", _quando(95, 12, 0), -9_000, "PIX", "PIX ENVIADO CONTA X")
    b = Lancamento("b", _quando(95, 12, 25), -11_000, "PIX", "PIX ENVIADO CONTA X")

    resultados = _avaliar(a, b)

    assert all(resultados[i].pontuacao >= LIMIAR for i in ("a", "b"))
    assert any("seguidas" in m for m in resultados["b"].motivos)


def test_compra_de_sempre_nao_e_atipica():
    comum = Lancamento("c", _quando(95, 12, 30), -1_800, "DEBIT_CARD", "COMPRA PADARIA CENTRAL 1")

    assert _avaliar(comum)["c"].pontuacao < LIMIAR


def test_pouco_historico_nao_avalia_nada():
    novo = Lancamento("n", _quando(1, 2), -90_000, "PIX", "PIX ENVIADO CONTA NOVA")

    assert avaliar(_historico(10) + [novo], frozenset({"n"})) == []


def test_entradas_nao_sao_avaliadas():
    renda = Lancamento("r", _quando(95, 9), 300_000, "PIX", "SALARIO", renda=True)

    assert _avaliar(renda) == {}


def test_resultado_e_reprodutivel():
    golpe = Lancamento("g", _quando(95, 3), -50_000, "BOLETO", "PAGTO BOLETO NOVO")

    assert _avaliar(golpe) == _avaliar(golpe)


def test_conta_fixa_de_todo_mes_nao_e_atipica():
    parcelas = [
        Lancamento(f"p{m}", datetime(2026, m, 5, 6, 10), -45_000, "BOLETO", "PARCELA FINANCIAMENTO MOTO")
        for m in (8, 9, 10, 11)
    ]
    historico = _historico() + parcelas[:-1]

    (resultado,) = avaliar(historico + parcelas[-1:], frozenset({"p11"}))

    assert resultado.pontuacao < LIMIAR and resultado.motivos == ()


def test_valor_bem_diferente_no_mesmo_destino_volta_a_ser_avaliado():
    parcelas = [
        Lancamento(f"p{m}", datetime(2026, m, 5, 2, 10), -45_000, "BOLETO", "PARCELA FINANCIAMENTO MOTO")
        for m in (8, 9, 10)
    ]
    maior = Lancamento("m", datetime(2026, 11, 5, 2, 10), -90_000, "BOLETO", "PARCELA FINANCIAMENTO MOTO")

    (resultado,) = avaliar(_historico() + parcelas + [maior], frozenset({"m"}))

    assert resultado.pontuacao >= LIMIAR


def test_hora_da_cobranca_lancada_pelo_banco_nao_conta():
    encargo = Lancamento("e", _quando(95, 23, 55), -20_000, "CREDIT_CARD", "ENCARGOS ROTATIVO + IOF CARTAO")

    assert not any("madrugada" in m for m in _avaliar(encargo)["e"].motivos)


def test_aposta_ja_tem_alerta_proprio_e_nao_vira_atipica():
    deposito = Lancamento("b", _quando(95, 2, 13), -90_000, "PIX", "PIX ENVIADO OPERADORA BETZOLA", aposta=True)

    assert _avaliar(deposito)["b"].pontuacao < LIMIAR


def test_golpes_conhecidos_aparecem_mesmo_com_valor_baixo_e_de_dia():
    associacao = Lancamento("a", _quando(95, 7, 30), -4_500, "DIRECT_DEBIT", "MENSALIDADE ASSOCIAÇÃO APOSENTADOS")
    taxa = Lancamento("t", _quando(96, 14, 0), -11_000, "PIX", "PIX ENVIADO TAXA LIBERACAO CREDITO")
    plataforma = Lancamento("p", _quando(97, 15, 0), -9_000, "PIX", "PIX ENVIADO PLATAFORMA RENTABILIDADE")

    beneficio = Lancamento("b", _quando(98, 11, 0), -7_000, "PIX", "PIX ENVIADO TAXA CADASTRO BENEFÍCIO")

    resultados = _avaliar(associacao, taxa, plataforma, beneficio)

    assert all(resultados[i].pontuacao >= LIMIAR for i in "atpb")
    assert "de graça" in resultados["b"].motivos[0]
    assert "aposentados" in resultados["a"].motivos[0]
    assert "adiantado" in resultados["t"].motivos[0]
    assert "CVM" in resultados["p"].motivos[0]


def test_desconto_de_associacao_todo_mes_continua_suspeito():
    mensal = [
        Lancamento(f"m{i}", _quando(30 * i + 5, 7, 30), -4_500, "DIRECT_DEBIT", "DESCONTO ASSOCIACAO X")
        for i in range(4)
    ]

    resultados = avaliar(_historico() + mensal, frozenset({"m3"}))

    assert {r.id: r for r in resultados}["m3"].pontuacao >= LIMIAR
