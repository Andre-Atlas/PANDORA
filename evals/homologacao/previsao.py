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
from typing import Any
from uuid import NAMESPACE_URL, uuid5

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
HORIZONTES = (30, 60, 90)
FIM_DOS_DADOS = date(2026, 11, 1)
PISO_MAPE_SALDO_CENTAVOS = 10_000
ANTECEDENCIA_DIAS = 15


def centavos(texto: str) -> int:
    return round(float(texto) * 100)


def carregar(persona: str) -> tuple[list[Transacao], list[dict[str, str]]]:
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


def saldo_em(linhas: list[dict[str, str]], dia: date) -> int:
    """Último saldo consolidado da persona (cartão não é caixa) antes de `dia`."""
    ultimo: tuple[str, int] | None = None
    for linha in linhas:
        if linha["payment_method"] == "CREDIT_CARD" or not linha["saldo_pos_transacao"]:
            continue
        if linha["posted_at"][:10] >= dia.isoformat():
            continue
        if ultimo is None or linha["posted_at"] >= ultimo[0]:
            ultimo = (linha["posted_at"], centavos(linha["saldo_pos_transacao"]))
    return ultimo[1] if ultimo is not None else 0


def _pct(numerador: int | float, denominador: int | float) -> float | None:
    return round(numerador * 100 / denominador, 2) if denominador else None


def erro_percentual(previsto: int, real: int) -> float | None:
    return _pct(abs(previsto - real), abs(real))


def avaliar(persona: str, origem: date, horizonte: int = HORIZONTE) -> dict[str, Any]:
    transacoes, linhas = carregar(persona)
    saldo = saldo_em(linhas, origem)
    previsao = prever(transacoes, origem, horizonte, saldo)
    if previsao is None:
        raise SystemExit(f"Histórico curto demais para {persona} em {origem}.")
    fim = origem + timedelta(days=horizonte)
    janela = sorted(
        (t.data_hora.astimezone(FUSO_DA_PESSOA).date(), t.valor_centavos)
        for t in movimentos_de_caixa(transacoes)
        if origem <= t.data_hora.astimezone(FUSO_DA_PESSOA).date() < fim
    )
    entradas = sum(v for _, v in janela if v > 0)
    saidas = -sum(v for _, v in janela if v < 0)
    corrente, furo_real = saldo, None
    movimentos_por_dia: dict[date, int] = {}
    for dia, valor in janela:
        movimentos_por_dia[dia] = movimentos_por_dia.get(dia, 0) + valor
        corrente += valor
        if corrente < 0 and furo_real is None:
            furo_real = dia

    saldo_dia = saldo
    dias_na_faixa_80 = 0
    soma_erro_abs_saldo = 0
    soma_abs_saldo_real = 0
    erros_mape_saldo: list[float] = []
    for d in previsao.dias:
        saldo_dia += movimentos_por_dia.get(d.data, 0)
        if d.inferior_centavos <= saldo_dia <= d.superior_centavos:
            dias_na_faixa_80 += 1
        erro_abs = abs(saldo_dia - d.saldo_centavos)
        soma_erro_abs_saldo += erro_abs
        soma_abs_saldo_real += abs(saldo_dia)
        if abs(saldo_dia) >= PISO_MAPE_SALDO_CENTAVOS:
            erros_mape_saldo.append(erro_abs * 100 / abs(saldo_dia))

    dias_avaliados = len(previsao.dias)
    alertou = previsao.dia_do_furo is not None or previsao.probabilidade_de_furo >= LIMIAR_DE_ALERTA
    return {
        "persona": persona,
        "origem": origem.isoformat(),
        "horizonte": horizonte,
        "saidas_reais_centavos": saidas,
        "saidas_previstas_centavos": previsao.total_saidas_centavos,
        "erro_saidas_pct": erro_percentual(previsao.total_saidas_centavos, saidas),
        "entradas_reais_centavos": entradas,
        "entradas_previstas_centavos": previsao.total_entradas_centavos,
        "erro_entradas_pct": erro_percentual(previsao.total_entradas_centavos, entradas),
        "dias_avaliados": dias_avaliados,
        "dias_na_faixa_80": dias_na_faixa_80,
        "cobertura_80_pct": _pct(dias_na_faixa_80, dias_avaliados),
        "wape_saldo_pct": _pct(soma_erro_abs_saldo, soma_abs_saldo_real),
        "mape_saldo_pct": round(sum(erros_mape_saldo) / len(erros_mape_saldo), 2) if erros_mape_saldo else None,
        "_soma_erro_abs_saldo": soma_erro_abs_saldo,
        "_soma_abs_saldo_real": soma_abs_saldo_real,
        "_soma_mape_saldo": sum(erros_mape_saldo),
        "_dias_mape_saldo": len(erros_mape_saldo),
        "saldo_na_origem_centavos": saldo,
        "furo_real": furo_real.isoformat() if furo_real else None,
        "furo_ja_na_origem": saldo < 0,
        "alertou": alertou,
        "antecedencia_dias": (furo_real - origem).days if furo_real and alertou else None,
    }


def mape(casos: list[dict[str, Any]], campo: str) -> float | None:
    erros = [c[campo] for c in casos if c[campo] is not None]
    return round(sum(erros) / len(erros), 2) if erros else None


def resumo(casos: list[dict[str, Any]]) -> dict[str, Any]:
    # Só conta como furo novo o que aparece num período que começou no azul.
    furos = [c for c in casos if c["furo_real"] and not c["furo_ja_na_origem"]]
    calmos = [c for c in casos if not c["furo_real"] and not c["furo_ja_na_origem"]]
    dias_avaliados = sum(c["dias_avaliados"] for c in casos)
    dias_na_faixa = sum(c["dias_na_faixa_80"] for c in casos)
    soma_erro_abs = sum(c["_soma_erro_abs_saldo"] for c in casos)
    soma_abs_real = sum(c["_soma_abs_saldo_real"] for c in casos)
    soma_mape_saldo = sum(c["_soma_mape_saldo"] for c in casos)
    dias_mape_saldo = sum(c["_dias_mape_saldo"] for c in casos)
    return {
        "janelas": len(casos),
        "mape_saidas_30d_pct": mape(casos, "erro_saidas_pct"),
        "mape_entradas_30d_pct": mape(casos, "erro_entradas_pct"),
        "cobertura_80_pct": _pct(dias_na_faixa, dias_avaliados),
        "wape_saldo_pct": _pct(soma_erro_abs, soma_abs_real),
        "mape_saldo_pct": round(soma_mape_saldo / dias_mape_saldo, 2) if dias_mape_saldo else None,
        "furos_novos": len(furos),
        "furos_novos_alertados": sum(c["alertou"] for c in furos),
        "furos_alertados_com_antecedencia": sum(
            1 for c in furos if c["antecedencia_dias"] is not None and c["antecedencia_dias"] >= ANTECEDENCIA_DIAS
        ),
        "janelas_sem_furo": len(calmos),
        "alarmes_falsos": sum(c["alertou"] for c in calmos),
        "janelas_ja_negativas": sum(c["furo_ja_na_origem"] for c in casos),
    }


def piso_de_ruido(casos: list[dict[str, Any]]) -> dict[str, Any]:
    """Erro de um previsor que já conhece o futuro: a média das saídas reais da própria persona nas 6 janelas.

    Nenhum método que só vê o passado faz melhor do que isso de forma sustentada. Se o piso passa de 15%,
    a meta não se atinge nestes dados por causa da variação do gerador, não do modelo.
    """
    erros: list[float] = []
    for persona in PERSONAS:
        reais = [c["saidas_reais_centavos"] for c in casos if c["persona"] == persona]
        if not reais:
            continue
        media = sum(reais) / len(reais)
        erros += [abs(media - r) * 100 / r for r in reais if r]
    return {
        "mape_saidas_30d_pct": round(sum(erros) / len(erros), 2) if erros else None,
        "janelas": len(erros),
    }


def _limpar_caso(caso: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in caso.items() if not k.startswith("_")}


def main() -> None:
    casos = [avaliar(persona, origem) for persona in PERSONAS for origem in ORIGENS]
    por_horizonte: dict[str, dict[str, Any]] = {}
    por_persona_e_horizonte: dict[str, dict[str, dict[str, Any]]] = {p: {} for p in PERSONAS}
    for horizonte in HORIZONTES:
        origens_validas = [o for o in ORIGENS if o + timedelta(days=horizonte) <= FIM_DOS_DADOS]
        casos_h = [avaliar(persona, origem, horizonte) for persona in PERSONAS for origem in origens_validas]
        por_horizonte[str(horizonte)] = resumo(casos_h)
        for persona in PERSONAS:
            por_persona_e_horizonte[persona][str(horizonte)] = resumo(
                [c for c in casos_h if c["persona"] == persona]
            )
    saida = {
        "piso_de_ruido_com_a_media_futura": piso_de_ruido(casos),
        "dados": str(DADOS.relative_to(RAIZ)),
        "recorte_do_escopo": resumo([c for c in casos if c["origem"] == ORIGEM_DO_ESCOPO.isoformat()]),
        "janela_deslizante": resumo(casos),
        "por_horizonte": por_horizonte,
        "por_persona_e_horizonte": por_persona_e_horizonte,
        "casos": [_limpar_caso(c) for c in casos],
    }
    SAIDA.write_text(json.dumps(saida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    resumos = {k: saida[k] for k in ("recorte_do_escopo", "janela_deslizante", "por_horizonte")}
    print(json.dumps(resumos, indent=2, ensure_ascii=False))
    for c in casos:
        print(c["persona"], c["origem"], "saídas", c["erro_saidas_pct"], "entradas", c["erro_entradas_pct"],
              "cobertura_80", c["cobertura_80_pct"], "wape_saldo", c["wape_saldo_pct"],
              "furo", c["furo_real"], "alertou", c["alertou"])


if __name__ == "__main__":
    main()
