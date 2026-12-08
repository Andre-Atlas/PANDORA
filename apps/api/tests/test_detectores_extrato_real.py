"""Detectores de padrão sobre o extrato real anonimizado (#154): economia, impulso, anomalia, golpe e aposta.

Os lançamentos são montados com a categoria, a forma de pagamento e o essencial do gabarito, não com o que o
classificador devolve hoje: assim o teste mede os detectores, e não o modelo.
"""

from __future__ import annotations

import csv
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from itertools import count
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

import pytest

from pandora_api.adaptadores.deteccao.anomalias import AnomaliasIsolationForest
from pandora_api.adaptadores.deteccao.apostas import DetectorDeContrapartes, DetectorSpa
from pandora_api.adaptadores.ingestao.leitor import LeitorPandora
from pandora_api.dominio.anomalia import LIMIAR, VERSAO_DESVIO, desvios_do_mesmo_destino
from pandora_api.dominio.apostas import e_aposta
from pandora_api.dominio.cartao import assinaturas, pix_no_credito
from pandora_api.dominio.impulso import analisar
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
)

PASTA = Path(__file__).parent / "fixtures" / "extrato_real"
HOJE = date(2026, 12, 4)
_IDS = count()


def _id(chave: str = "") -> UUID:
    """Id fixo: a Isolation Forest ordena por id no mesmo dia, e um id aleatório mudaria o resultado."""
    return uuid5(NAMESPACE_URL, chave or f"injetado-{next(_IDS)}")


def _extrato() -> list[Transacao]:
    with (PASTA / "gabarito.csv").open(encoding="utf-8") as f:
        gabarito = list(csv.DictReader(f))
    # A descrição já mascarada pelo leitor, como fica guardada: nome, CPF e conta viram "***".
    descricoes: dict[tuple[str, int], str] = {}
    for arquivo in {g["arquivo"] for g in gabarito}:
        lidas = LeitorPandora().ler(arquivo, (PASTA / arquivo).read_bytes()).transacoes
        for numero, lida in enumerate(lidas, start=2):
            descricoes[(arquivo, numero)] = lida.descricao_mascarada
    transacoes = []
    for g in gabarito:
        dia, mes, ano = (int(p) for p in g["data"].split("/"))
        categoria = g["categoria_esperada"] or g["categorias_aceitas"].split("|")[0]
        transacoes.append(
            Transacao(
                id=_id(f"{g['arquivo']}:{g['linha']}"),
                conta_id="nubank",
                data_hora=datetime(ano, mes, dia, tzinfo=FUSO_DA_PESSOA),
                valor_centavos=int(Decimal(g["valor"]) * 100),
                forma_pagamento=FormaPagamento(g["forma_pagamento"]),
                descricao_mascarada=descricoes[(g["arquivo"], int(g["linha"]))],
                mcc=None,
                categoria=Categoria(categoria),
                origem_categoria=OrigemCategoria.MODELO,
                confianca_categoria=0.9,
                versao_modelo="lightgbm-0.3.0",
                essencial=g["essencial"] == "sim",
            )
        )
    return transacoes


def _saida(dia: date, centavos: int, descricao: str, forma=FormaPagamento.PIX, categoria=Categoria.COMPRAS_IMPULSO):
    return Transacao(
        id=_id(),
        conta_id="nubank",
        data_hora=datetime(dia.year, dia.month, dia.day, tzinfo=FUSO_DA_PESSOA),
        valor_centavos=-centavos,
        forma_pagamento=forma,
        descricao_mascarada=descricao,
        mcc=None,
        categoria=categoria,
        origem_categoria=OrigemCategoria.MODELO,
        confianca_categoria=0.9,
        versao_modelo="lightgbm-0.3.0",
        essencial=False,
    )


# --- 1. Pix no Crédito ------------------------------------------------------------------------------


def test_pix_no_credito_acha_os_sete_pares_do_extrato():
    achado = pix_no_credito(_extrato(), HOJE)
    assert achado is not None
    assert achado.quantidade == 7
    assert achado.total_centavos == 3000 + 3590 + 1200 + 1200 + 29850 + 400 + 400
    assert achado.meses == ("2026-08", "2026-09", "2026-10")
    assert achado.ultimo == date(2026, 10, 1)


def test_pix_no_credito_sem_a_saida_no_mesmo_dia_nao_conta():
    extrato = _extrato()
    pares = [t for t in extrato if t.descricao_mascarada.startswith("Valor adicionado na conta por cartão")]
    # Tira a saída do par de 22/08 (R$ 298,50): sobra a entrada sozinha, que pode ser estorno.
    sem_saida = [t for t in extrato if not (t.valor_centavos == -29850)]
    achado = pix_no_credito(sem_saida, HOJE)
    assert len(pares) == 7
    assert achado is not None and achado.quantidade == 6


def test_pix_no_credito_fora_da_janela_some():
    assert pix_no_credito(_extrato(), date(2027, 6, 1)) is None


# --- 2. Assinatura em "Débito em conta" ---------------------------------------------------------------


@pytest.mark.parametrize("categoria", [Categoria.DIVIDA_JUROS, Categoria.UTILIDADES, Categoria.LAZER])
def test_debito_em_conta_mensal_aparece_como_cobranca_recorrente(categoria):
    extrato = [
        replace(t, categoria=categoria) if t.descricao_mascarada == "Débito em conta" else t for t in _extrato()
    ]
    achadas = assinaturas(extrato, HOJE)
    assert [(a.descricao, a.valor_centavos, a.meses_vistos) for a in achadas] == [("Débito em conta", 795, 2)]


def test_debito_em_conta_sem_a_forma_certa_nao_vira_assinatura():
    """Antes do #164 o "Débito em conta" saía como OTHER: aí não há como saber que é cobrança automática."""
    extrato = [
        replace(t, forma_pagamento=FormaPagamento.OUTRA) if t.descricao_mascarada == "Débito em conta" else t
        for t in _extrato()
    ]
    assert assinaturas(extrato, HOJE) == ()


def test_debito_automatico_com_nome_continua_respeitando_a_categoria():
    """Só o débito sem nome escapa da categoria: conta de luz no débito automático não vira assinatura."""
    luz = [
        _saida(date(2026, m, 10), 18000, "DEBITO AUTOMATICO CEB ENERGIA", FormaPagamento.DEBITO_AUTOMATICO,
               Categoria.UTILIDADES)
        for m in (10, 11)
    ]  # fmt: skip
    assert all(a.descricao != luz[0].descricao_mascarada for a in assinaturas(_extrato() + luz, HOJE))


# --- 3. Anomalias com histórico curto ---------------------------------------------------------------


def _ultimos_30_dias(transacoes: list[Transacao]) -> frozenset:
    """Como em `Diagnostico.atipicas`: as saídas dos últimos 30 dias são as avaliadas; o resto é referência."""
    desde = date(2026, 11, 4)
    return frozenset(t.id for t in transacoes if t.valor_centavos < 0 and t.data_hora.date() >= desde)


def test_extrato_curto_nao_tem_atipica_falsa():
    extrato = _extrato()
    saidas = frozenset(t.id for t in extrato if t.valor_centavos < 0)
    detector = AnomaliasIsolationForest()
    # Sem referência nenhuma (todas avaliadas) e com a janela de 30 dias do app.
    for novas in (saidas, _ultimos_30_dias(extrato)):
        assert [a for a in detector.avaliar(extrato, novas) if a.pontuacao >= LIMIAR] == []


def test_pix_muito_acima_do_costume_para_a_mesma_pessoa_e_atipico():
    """A Isolation Forest sozinha dava 0,70 para este Pix: abaixo do limiar."""
    pessoa = next(t for t in _extrato() if "NU PAGAMENTOS" in t.descricao_mascarada and t.valor_centavos < 0)
    golpe = _saida(date(2026, 12, 2), 45000, pessoa.descricao_mascarada, categoria=Categoria.TRANSFERENCIA)
    extrato = [*_extrato(), golpe]
    avaliadas = AnomaliasIsolationForest().avaliar(extrato, _ultimos_30_dias(extrato))
    achadas = [a for a in avaliadas if a.pontuacao >= LIMIAR]
    assert [a.transacao_id for a in achadas] == [golpe.id]
    assert achadas[0].motivos


def test_desvio_do_mesmo_destino_explica_o_motivo():
    extrato = _extrato()
    referencia = [t for t in extrato if "CLOUDWALK" in t.descricao_mascarada and t.valor_centavos < 0]
    golpe = _saida(date(2026, 12, 2), 45000, referencia[0].descricao_mascarada)
    achadas = desvios_do_mesmo_destino([*referencia, golpe], frozenset({golpe.id}))
    assert [(a.transacao_id, a.versao_modelo) for a in achadas] == [(golpe.id, VERSAO_DESVIO)]
    assert achadas[0].pontuacao >= LIMIAR
    assert achadas[0].motivos == ("Cerca de 38 vezes o que você costuma mandar para este destino",)


def test_desvio_pequeno_ou_destino_novo_nao_e_atipico():
    extrato = _extrato()
    pessoa = next(t for t in extrato if "NU PAGAMENTOS" in t.descricao_mascarada and t.valor_centavos < 0)
    # R$ 20 para quem costuma receber R$ 4: cinco vezes, mas só R$ 16 acima. Não vale o alarme.
    pouco = replace(pessoa, id=_id(), valor_centavos=-2000, data_hora=datetime(2026, 12, 2, tzinfo=FUSO_DA_PESSOA))
    novo = _saida(date(2026, 12, 2), 90000, "Transferência enviada pelo Pix - LOJA NOVA LTDA")
    assert desvios_do_mesmo_destino([*extrato, pouco, novo], frozenset({pouco.id, novo.id})) == []


# --- 4. Impulso sem hora ----------------------------------------------------------------------------


def test_extrato_sem_hora_nao_tem_noite_nem_rajada_falsa():
    impulso = analisar(_extrato(), HOJE)
    assert impulso.noite is None
    assert impulso.rajadas == ()


def test_rajada_de_pix_a_mesma_pessoa_nao_e_impulso_mesmo_mal_classificada():
    """#158: os Pix pequenos de outubro à mesma pessoa são transferência. Nem como compra viram rajada."""
    extrato = [
        replace(t, categoria=Categoria.LAZER) if t.forma_pagamento == FormaPagamento.PIX and t.valor_centavos < 0
        else t
        for t in _extrato()
    ]  # fmt: skip
    dia = date(2026, 10, 22)
    extra = [
        _saida(dia, 300, "Transferência enviada pelo Pix - *** - *** - NU PAGAMENTOS - IP (0260) *** ***",
               categoria=Categoria.LAZER)
        for _ in range(3)
    ]  # fmt: skip
    assert analisar([*extrato, *extra], HOJE).rajadas == ()


def test_rajada_de_compras_pequenas_em_lugares_diferentes_no_mesmo_dia():
    dia = date(2026, 11, 20)
    compras = [
        _saida(dia, 1890, "Compra no débito - LOJA DE DOCES", FormaPagamento.CARTAO_DEBITO, Categoria.LAZER),
        _saida(dia, 4500, "Compra no débito - LIVRARIA CENTRAL", FormaPagamento.CARTAO_DEBITO, Categoria.LAZER),
        _saida(dia, 2990, "Compra no débito - GAMES ONLINE", FormaPagamento.CARTAO_DEBITO, Categoria.LAZER),
    ]
    impulso = analisar([*_extrato(), *compras], HOJE)
    assert [(r.dia, r.quantidade, r.lugares, r.total_centavos) for r in impulso.rajadas] == [(dia, 3, 3, 9380)]


# --- 5. Golpes e apostas ----------------------------------------------------------------------------

APOSTAS_INJETADAS = (
    ("Compra no débito - BETANO", FormaPagamento.CARTAO_DEBITO),
    ("Transferência enviada pelo Pix - KAIZEN GAMING BRASIL LTDA - BCO BRADESCO", FormaPagamento.PIX),
    ("Transferência enviada pelo Pix - PAGBET INTERMEDIACAO LTDA - BCO DO BRASIL", FormaPagamento.PIX),
)  # fmt: skip


def test_extrato_nao_tem_aposta_nem_golpe_falso():
    extrato = _extrato()
    spa = DetectorSpa()
    assert [t.descricao_mascarada for t in extrato if e_aposta(t, spa)] == []
    assert DetectorDeContrapartes()(extrato) == frozenset()
    assert all(t.categoria not in {Categoria.APOSTAS_BETS, Categoria.FRAUDE_SUSPEITA} for t in extrato)


@pytest.mark.parametrize(("descricao", "forma"), APOSTAS_INJETADAS)
def test_apostas_injetadas_continuam_pegas(descricao, forma):
    aposta = _saida(date(2026, 11, 15), 5000, descricao, forma)
    assert e_aposta(aposta, DetectorSpa()) is not None
