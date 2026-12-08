"""Treina uma vez, com o dataset gerado na hora, e confere o que a API vai pedir ao modelo."""

import sys

import pytest

pytestmark = pytest.mark.modelo


@pytest.fixture(scope="module")
def dados(tmp_path_factory):
    import subprocess
    from pathlib import Path

    from pandora_ml.classificador.treino import carregar

    pasta = Path(__file__).resolve().parents[1] / "sintetico"
    destino = tmp_path_factory.mktemp("sintetico")
    for fonte in pasta.glob("*.py"):
        (destino / fonte.name).write_bytes(fonte.read_bytes())
    subprocess.run([sys.executable, "gerar_dataset.py"], cwd=destino, check=True, capture_output=True)
    return carregar(destino / "saida" / "transacoes.csv"), destino / "saida" / "transacoes.csv"


@pytest.fixture(scope="module")
def modelo(dados, tmp_path_factory):
    from pandora_ml.classificador.modelo import Classificador
    from pandora_ml.classificador.treino import treinar_arquivo

    destino = tmp_path_factory.mktemp("modelo") / "classificador.joblib"
    treinar_arquivo(dados[1], destino)
    return Classificador.carregar(destino)


def _tx(descricao, valor=-120.0, mcc=None, forma="DEBIT_CARD"):
    return {
        "description_masked": descricao,
        "mcc": mcc,
        "amount": valor,
        "payment_method": forma,
        "posted_at": "2026-10-10T12:00:00",
    }


def test_atinge_as_metas_do_escopo_nas_personas_nunca_vistas(dados):
    from pandora_ml.classificador.avaliacao import META_F1_CONSUMO, META_RECALL_ESSENCIAL, holdout
    from pandora_ml.classificador.treino import personas_de_treino

    treino, fora = personas_de_treino(dados[1].with_name("split.json"))
    medida = holdout(dados[0], treino, fora)["com_mcc"]
    assert medida["f1_macro_consumo"] >= META_F1_CONSUMO, medida
    assert medida["recall_essencial"] >= META_RECALL_ESSENCIAL, medida


def test_classifica_casos_do_dia_a_dia(modelo):
    mercado, farmacia, salario = modelo.classificar(
        [
            _tx("COMPRA DEBITO SUPERMERCADO BOM PRECO", mcc="5411"),
            _tx("PIX ENVIADO FARMACIA POPULAR", mcc="5912", forma="PIX"),
            _tx("CREDITO SALARIO", valor=2800.0, forma="OTHER"),
        ]
    )
    assert (mercado.categoria, mercado.essencial) == ("ALIMENTACAO", True)
    assert (farmacia.categoria, farmacia.essencial) == ("SAUDE", True)
    assert (salario.categoria, salario.essencial) == ("RENDA", False)
    assert 0 < mercado.confianca <= 1


def test_pix_no_texto_do_banco_vai_pelo_destinatario(modelo):
    """Extrato real (#154): Pix a pessoa saía como Saúde essencial, pelas palavras do banco (CONTA, PAGAMENTOS)."""
    pessoa, drogaria, mascarado = modelo.classificar(
        [
            _tx("Transferência enviada pelo Pix - Fulana Souza - •••.123.456-•• - NU PAGAMENTOS - IP (0260) "
                "Agência: 1 Conta: 1234-5", valor=-12.0, forma="PIX"),
            _tx("Transferência enviada pelo Pix - DROGARIA SAUDE TOTAL - 11.444.777/0001-61 - ITAÚ UNIBANCO S.A. "
                "(0341) Agência: 1011 Conta: 54-2", valor=-35.0, forma="PIX"),
            _tx("Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS - IP (0260) *** ***", valor=-4.0,
                forma="PIX"),
        ]
    )
    assert (pessoa.categoria, pessoa.essencial) == ("TRANSFERENCIA", False)
    assert (mascarado.categoria, mascarado.essencial) == ("TRANSFERENCIA", False)
    assert drogaria.categoria == "SAUDE"


def test_lazer_e_entrada_de_dinheiro_nunca_sao_essenciais(modelo):
    assert modelo.essencial(_tx("CINEMA", mcc="7832"), "LAZER") is False
    assert modelo.essencial(_tx("ESTORNO SUPERMERCADO", valor=50.0), "ALIMENTACAO") is False


def test_texto_desconhecido_nao_vira_aposta_nem_fraude_so_pelo_modelo(modelo):
    previsoes = modelo.classificar(
        [_tx(d, forma="PIX") for d in ("AQUISICAO DE ITEM DECORATIVO", "SESSAO DE FISIOTERAPIA INTEGRADA")]
    )
    assert not {p.categoria for p in previsoes} & {"APOSTAS_BETS", "FRAUDE_SUSPEITA"}


def test_mcc_de_aposta_continua_marcando_aposta(modelo):
    [previsao] = modelo.classificar([_tx("PIX ENVIADO SORTEBET", mcc="7995", forma="PIX")])
    assert previsao.categoria == "APOSTAS_BETS"


def test_marca_conhecida_sem_indicio_nao_vira_aposta(modelo):
    # O modelo do teste de uso dava 0,99 de aposta para a Netflix: a trava não pode depender do palpite.
    palpite = {"APOSTAS_BETS": 0.99, "COMPRAS_IMPULSO": 0.006, "LAZER": 0.004}
    for descricao in ("COMPRA DEBITO NETFLIX COM", "COMPRA DEBITO APPLE COM BILL"):
        assert modelo._decidir(descricao, "", palpite)[0] != "APOSTAS_BETS"
    netflix, apple = modelo.classificar(
        [_tx("COMPRA DEBITO NETFLIX.COM", valor=-44.9), _tx("COMPRA DEBITO APPLE.COM/BILL", valor=-14.9)]
    )
    assert (netflix.categoria, apple.categoria) == ("LAZER", "LAZER")
    assert modelo._decidir("PIX ENVIADO SORTEBET NETFLIX", "7995", palpite)[0] == "APOSTAS_BETS"


def test_aluguel_e_condominio_sao_essenciais_em_qualquer_valor(modelo):
    for valor in (-500.0, -880.0, -2400.0):
        for descricao in ("PIX ENVIADO ALUGUEL APTO 12 IMOBILIARIA CENTRO", "BOLETO CONDOMINIO EDIFICIO SOL"):
            [previsao] = modelo.classificar([_tx(descricao, valor=valor, forma="PIX")])
            assert (previsao.categoria, previsao.essencial) == ("MORADIA", True), (descricao, valor)
    assert modelo.essencial(_tx("PIX ENVIADO ALUGUEL APTO 12", valor=-880.0), "MORADIA") is True
    assert modelo.essencial(_tx("PIX ENVIADO ALUGUEL APTO 12", valor=-880.0), "LAZER") is False


def test_nome_com_pedaco_de_bet_nao_vira_aposta_pela_regra_de_base(modelo):
    previsoes = modelo.classificar(
        [
            _tx(d, forma="PIX", mcc=m)
            for d, m in (("SESSENTA MINUTOS BETA", "7991"), ("PIX ENVIADO ELISABETE SILVA", None))
        ]
    )
    assert "APOSTAS_BETS" not in {p.categoria for p in previsoes}


def test_lista_vazia(modelo):
    assert modelo.classificar([]) == []


def test_modelo_ausente_explica_como_gerar(tmp_path):
    from pandora_ml.classificador.modelo import Classificador

    with pytest.raises(FileNotFoundError, match="pandora-ml treinar"):
        Classificador.carregar(tmp_path / "nao-existe.joblib")


def test_conjunto_de_ouro_mede_sem_expor_descricoes(modelo, tmp_path):
    from pandora_ml.classificador.ouro import avaliar_ouro

    ouro = tmp_path / "ouro.csv"
    ouro.write_text(
        "description_masked,mcc,payment_method,amount,posted_at,category,is_essential,origem\n"
        "SUPERMERCADO BOM PRECO,5411,DEBIT_CARD,-180.5,2026-10-03T10:00:00,ALIMENTACAO,True,modelo\n"
        "CONTA DE LUZ ENEL,4900,PIX,-210.0,2026-10-10T09:00:00,UTILIDADES,True,pessoa\n"
        "Cobasi,,CREDIT_CARD,-90.0,2026-10-12T09:00:00,PET,False,pessoa\n",
        encoding="utf-8",
    )
    relatorio = avaliar_ouro(modelo, ouro)
    assert relatorio["todos"]["linhas"] == 2
    assert relatorio["corrigidos_pela_pessoa"]["linhas"] == 1
    assert relatorio["fora_do_modelo"] == 1
    assert "SUPERMERCADO" not in str(relatorio) and "ENEL" not in str(relatorio)


def test_lojas_e_mcc_conhecidos_valem_mais_que_o_modelo(modelo):
    ifood, anker, prime, iof, sem_nome, pix_pessoa = modelo.classificar(
        [
            _tx("Ifd*Ifood Club", forma="CREDIT_CARD"),
            _tx("Amazonmktplc*Ankerinno 1/4", forma="CREDIT_CARD"),
            _tx("Amazonprimebr", valor=-19.9, forma="CREDIT_CARD"),
            _tx("IOF de compra internacional - Netflix", valor=-2.3, forma="CREDIT_CARD"),
            _tx("Lanchonete Tuikao", mcc="5814", forma="CREDIT_CARD"),
            _tx("Transferência enviada pelo Pix - Clara Vivo - •••.123.456-•• - NU PAGAMENTOS", forma="PIX"),
        ]
    )
    assert ifood.categoria == "ALIMENTACAO"
    assert (anker.categoria, anker.essencial) == ("COMPRAS_IMPULSO", False)
    assert (prime.categoria, prime.essencial) == ("LAZER", False)
    assert iof.categoria == "DIVIDA_JUROS"
    assert sem_nome.categoria == "ALIMENTACAO"
    assert pix_pessoa.categoria == "TRANSFERENCIA"


@pytest.mark.parametrize(
    ("descricao", "mcc", "palpite", "confianca", "esperada"),
    [
        ("LOJA OBOTICARIO", "5977", "DIVIDA_JUROS", 0.78, "COMPRAS_IMPULSO"),
        ("PAES DE EXEMPLO", "5462", "DIVIDA_JUROS", 0.4, "ALIMENTACAO"),
        ("PAES DE EXEMPLO", "5462", "INSUMO_MEI", 0.97, "ALIMENTACAO"),
        ("PAGAMENTO FATURA CARTAO RENNER", "", "DIVIDA_JUROS", 0.5, "DIVIDA_JUROS"),
        ("LOJA OBOTICARIO", "5977", "DIVIDA_JUROS", 0.95, "DIVIDA_JUROS"),
        ("ATACADO DE PAPEIS", "5111", "INSUMO_MEI", 0.8, "INSUMO_MEI"),
    ],
)
def test_o_que_se_sabe_da_loja_vence_palpite_fraco(descricao, mcc, palpite, confianca, esperada):
    from pandora_ml.classificador.modelo import _o_que_se_sabe

    assert _o_que_se_sabe((palpite, confianca, "v"), descricao, mcc, 1.0, 0.0)[0] == esperada


def test_ajuste_com_optuna_comeca_pelo_modelo_de_hoje(dados, tmp_path):
    pytest.importorskip("optuna")  # extra `rastreio`
    from pandora_ml.classificador.ajuste import ajustar
    from pandora_ml.classificador.treino import PARAMETROS_PADRAO

    busca = ajustar(dados[1], 1, f"sqlite:///{tmp_path / 'optuna.db'}", "teste")

    assert busca.trials[0].params == PARAMETROS_PADRAO
    assert 0.0 < busca.trials[0].value <= 1.0
