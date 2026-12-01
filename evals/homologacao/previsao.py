"""Erro da previsão de caixa (RF13) no dataset sintético, por janela deslizante.

Metas (docs/escopo/06): MAPE ≤ 15% na janela de 30 dias e alerta de furo com ≥ 15 dias de antecedência.
A massa é a do escopo (`carla_34`, `julia_31`, `mariana_28`). Cada origem usa só o que veio antes dela.

    cd apps/api && uv run python ../../evals/homologacao/previsao.py
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

from pandora_api.dominio.previsao import LIMIAR_DE_ALERTA, movimentos_de_caixa, prever
from pandora_api.dominio.transacao import (
    FUSO_DA_PESSOA,
    Categoria,
    FormaPagamento,
    OrigemCategoria,
    Transacao,
)

RAIZ = Path(__file__).resolve().parents[2]
DADOS = RAIZ / "services/ml/sintetico/saida/transacoes.csv"
SAIDA = Path(__file__).with_name("resultado_previsao.json")
PERSONAS = ("carla_34", "julia_31", "mariana_28")
# O histórico começa em 11/2025: o mês 10 do escopo é 08/2026.
ORIGENS = tuple(date(2026, m, 1) for m in range(5, 11))
ORIGEM_DO_ESCOPO = date(2026, 8, 1)
HORIZONTE = 30
ANTECEDENCIA_DIAS = 15


def centavos(texto: str) -> int:
    return round(float(texto) * 100)


def carregar(persona: str) -> tuple[list[Transacao], list[dict]]:
    with DADOS.open(encoding="utf-8") as arquivo:
        linhas = [linha for linha in csv.DictReader(arquivo) if linha["persona_id"] == persona]
    transacoes = [
        Transacao(
            id=uuid5(NAMESPACE_URL, linha["transaction_id"]),
            conta_id=linha["cartao_ou_conta_id"],
            data_hora=datetime.fromisoformat(linha["posted_at"]).replace(tzinfo=FUSO_DA_PESSOA),
            valor_centavos=centavos(linha["amount"]),
            forma_pagamento=FormaPagamento(linha["payment_method"]),
            descricao_mascarada=linha["description_masked"],
            mcc=linha["mcc"] or None,
            categoria=Categoria(linha["category"]),
            origem_categoria=OrigemCategoria.MODELO,
            confianca_categoria=1.0,
            versao_modelo="sintetico",
            essencial=linha["is_essential"] == "True",
        )
        for linha in linhas
    ]
    return transacoes, linhas


def saldo_em(linhas: list[dict], dia: date) -> int:
    """Soma do último saldo de cada conta (cartão não é caixa) antes de `dia`."""
    ultimo: dict[str, tuple[str, int]] = {}
    for linha in linhas:
        if linha["payment_method"] == "CREDIT_CARD" or not linha["saldo_pos_transacao"]:
            continue
        if linha["posted_at"][:10] >= dia.isoformat():
            continue
        conta = linha["cartao_ou_conta_id"]
        if conta not in ultimo or linha["posted_at"] >= ultimo[conta][0]:
            ultimo[conta] = (linha["posted_at"], centavos(linha["saldo_pos_transacao"]))
    return sum(saldo for _, saldo in ultimo.values())


def erro_percentual(previsto: int, real: int) -> float | None:
    return round(abs(previsto - real) * 100 / abs(real), 2) if real else None


def avaliar(persona: str, origem: date) -> dict:
    transacoes, linhas = carregar(persona)
    saldo = saldo_em(linhas, origem)
    previsao = prever(transacoes, origem, HORIZONTE, saldo)
    if previsao is None:
        raise SystemExit(f"Histórico curto demais para {persona} em {origem}.")
    fim = origem + timedelta(days=HORIZONTE)
    janela = sorted(
        (
            (t.data_hora.astimezone(FUSO_DA_PESSOA).date(), t.valor_centavos)
            for t in movimentos_de_caixa(transacoes)
            if origem <= t.data_hora.astimezone(FUSO_DA_PESSOA).date() < fim
        )
    )
    entradas = sum(v for _, v in janela if v > 0)
    saidas = -sum(v for _, v in janela if v < 0)
    corrente, furo_real = saldo, None
    for dia, valor in janela:
        corrente += valor
        if corrente < 0 and furo_real is None:
            furo_real = dia
    alertou = previsao.dia_do_furo is not None or previsao.probabilidade_de_furo >= LIMIAR_DE_ALERTA
    return {
        "persona": persona,
        "origem": origem.isoformat(),
        "saidas_reais_centavos": saidas,
        "saidas_previstas_centavos": previsao.total_saidas_centavos,
        "erro_saidas_pct": erro_percentual(previsao.total_saidas_centavos, saidas),
        "entradas_reais_centavos": entradas,
        "entradas_previstas_centavos": previsao.total_entradas_centavos,
        "erro_entradas_pct": erro_percentual(previsao.total_entradas_centavos, entradas),
        "saldo_na_origem_centavos": saldo,
        "furo_real": furo_real.isoformat() if furo_real else None,
        "furo_ja_na_origem": saldo < 0,
        "alertou": alertou,
        "antecedencia_dias": (furo_real - origem).days if furo_real and alertou else None,
    }


def mape(casos: list[dict], campo: str) -> float | None:
    erros = [c[campo] for c in casos if c[campo] is not None]
    return round(sum(erros) / len(erros), 2) if erros else None


def resumo(casos: list[dict]) -> dict:
    # Só conta como furo novo o que aparece num período que começou no azul.
    furos = [c for c in casos if c["furo_real"] and not c["furo_ja_na_origem"]]
    calmos = [c for c in casos if not c["furo_real"] and not c["furo_ja_na_origem"]]
    return {
        "janelas": len(casos),
        "mape_saidas_30d_pct": mape(casos, "erro_saidas_pct"),
        "mape_entradas_30d_pct": mape(casos, "erro_entradas_pct"),
        "furos_novos": len(furos),
        "furos_novos_alertados": sum(c["alertou"] for c in furos),
        "furos_alertados_com_antecedencia": sum(
            1 for c in furos if c["antecedencia_dias"] is not None and c["antecedencia_dias"] >= ANTECEDENCIA_DIAS
        ),
        "janelas_sem_furo": len(calmos),
        "alarmes_falsos": sum(c["alertou"] for c in calmos),
        "janelas_ja_negativas": sum(c["furo_ja_na_origem"] for c in casos),
    }


def piso_de_ruido(casos: list[dict]) -> dict:
    """Erro de um previsor que já conhece o futuro: a média das saídas reais da própria persona nas 6 janelas.

    Nenhum método que só vê o passado faz melhor do que isso de forma sustentada. Se o piso passa de 15%,
    a meta não se atinge nestes dados por causa da variação do gerador, não do modelo.
    """
    erros = []
    for persona in PERSONAS:
        reais = [c["saidas_reais_centavos"] for c in casos if c["persona"] == persona]
        media = sum(reais) / len(reais)
        erros += [abs(media - r) * 100 / r for r in reais]
    return {"mape_saidas_30d_pct": round(sum(erros) / len(erros), 2), "janelas": len(erros)}


def main() -> None:
    casos = [avaliar(persona, origem) for persona in PERSONAS for origem in ORIGENS]
    saida = {
        "piso_de_ruido_com_a_media_futura": piso_de_ruido(casos),
        "dados": str(DADOS.relative_to(RAIZ)),
        "recorte_do_escopo": resumo([c for c in casos if c["origem"] == ORIGEM_DO_ESCOPO.isoformat()]),
        "janela_deslizante": resumo(casos),
        "casos": casos,
    }
    SAIDA.write_text(json.dumps(saida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: saida[k] for k in ("recorte_do_escopo", "janela_deslizante")}, indent=2, ensure_ascii=False))
    for c in casos:
        print(c["persona"], c["origem"], "saídas", c["erro_saidas_pct"], "entradas", c["erro_entradas_pct"],
              "furo", c["furo_real"], "alertou", c["alertou"])


if __name__ == "__main__":
    main()
