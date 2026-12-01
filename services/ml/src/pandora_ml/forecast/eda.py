"""Análise exploratória da série de saldo (#60, passo 2).

Olha só os meses de treino (antes do corte do split), para que o que se aprende aqui
não venha dos meses de teste.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pandora_ml.forecast.dados import Base, coeficiente_de_variacao_da_renda, tipo_de_renda
from pandora_ml.forecast.metricas import PISO_MAPE


def resumo_por_persona(base: Base, piso: float = PISO_MAPE) -> pd.DataFrame:
    saldo = base.saldo.loc[: base.ultimo_dia_de_treino]
    tx = base.transacoes.loc[base.transacoes["posted_at"] < base.corte_teste]
    tipos = tipo_de_renda(base.mensal, base.corte_teste)
    cv = coeficiente_de_variacao_da_renda(base.mensal, base.corte_teste)

    linhas = []
    for persona in saldo.columns:
        s = saldo[persona]
        variacao = s.diff().dropna()
        dias = np.arange(len(s))
        inclinacao_dia = np.polyfit(dias, s.to_numpy(), 1)[0]
        caixa = tx.loc[(tx["persona_id"] == persona) & tx["afeta_caixa"]]
        linhas.append(
            {
                "persona": persona,
                "grupo": base.grupos.get(persona, "?"),
                "tipo_renda": tipos.get(persona, "?"),
                "cv_renda": round(float(cv.get(persona, np.nan)), 3),
                "saldo_medio": round(float(s.mean()), 2),
                "saldo_dp": round(float(s.std()), 2),
                "saldo_min": round(float(s.min()), 2),
                "saldo_max": round(float(s.max()), 2),
                "tendencia_mes": round(float(inclinacao_dia * 30), 2),
                "pct_dias_negativos": round(float((s < 0).mean()), 3),
                "pct_dias_perto_de_zero": round(float((s.abs() < piso).mean()), 3),
                "dia_da_renda": _dia_da_maior_entrada(caixa),
                "dias_pico_gasto": _dias_de_pico_de_gasto(caixa),
                "autocorr_7": round(float(variacao.autocorr(7)), 3),
                "autocorr_30": round(float(variacao.autocorr(30)), 3),
            }
        )
    return pd.DataFrame(linhas).set_index("persona")


def _dia_da_maior_entrada(caixa: pd.DataFrame) -> str:
    """Dia do mês em que cai a maior entrada de cada mês (o salário, na renda fixa)."""
    entradas = caixa.loc[caixa["amount"] > 0]
    if entradas.empty:
        return "-"
    mes = entradas["posted_at"].dt.to_period("M")
    maiores = entradas.loc[entradas.groupby(mes)["amount"].idxmax()]
    dias = maiores["posted_at"].dt.day.value_counts()
    return ", ".join(f"{d} ({n}x)" for d, n in dias.head(3).items())


def _dias_de_pico_de_gasto(caixa: pd.DataFrame, n: int = 3) -> str:
    """Dias do mês com a maior saída média de caixa."""
    saidas = caixa.loc[caixa["amount"] < 0]
    if saidas.empty:
        return "-"
    por_dia = saidas.assign(data=saidas["posted_at"].dt.normalize()).groupby("data")["amount"].sum()
    media_por_dia_do_mes = (-por_dia).groupby(por_dia.index.day).mean().sort_values(ascending=False)
    return ", ".join(str(d) for d in media_por_dia_do_mes.head(n).index)


def relatorio_markdown(resumo: pd.DataFrame, base: Base, piso: float = PISO_MAPE) -> str:
    inicio = base.saldo.index[0].date()
    fim = base.ultimo_dia_de_treino.date()
    colunas = {
        "grupo": "Grupo",
        "tipo_renda": "Renda",
        "cv_renda": "CV renda",
        "saldo_medio": "Saldo médio",
        "saldo_dp": "Desvio",
        "tendencia_mes": "Tendência/mês",
        "pct_dias_negativos": "% dias < 0",
        "pct_dias_perto_de_zero": f"% dias |saldo| < {piso:.0f}",
        "dia_da_renda": "Dia da maior entrada",
        "dias_pico_gasto": "Dias de pico de gasto",
        "autocorr_7": "Autocorr. 7d",
        "autocorr_30": "Autocorr. 30d",
    }
    tabela = resumo[list(colunas)].rename(columns=colunas)
    partes = [
        "# Forecast: análise exploratória do saldo diário",
        "",
        f"Período analisado: {inicio} a {fim} (só meses de treino; os meses de teste ficam travados).",
        "Valores em reais. Gerado por `pandora-ml forecast-eda`.",
        "",
        _tabela_md(tabela),
        "",
        "## Como ler",
        "",
        "- **Renda fixa ou variável:** coeficiente de variação da renda mensal <= 0,10 conta como fixa.",
        "- **Tendência/mês:** inclinação de uma reta ajustada ao saldo. Negativa = o saldo afunda com o tempo.",
        f"- **% dias |saldo| < {piso:.0f}:** dias em que o MAPE fica instável (divisão por quase zero).",
        "- **Autocorrelação** das variações diárias do saldo: 7d mede ciclo semanal; 30d, ciclo mensal",
        "  (salário, contas fixas, fatura).",
    ]
    return "\n".join(partes) + "\n"


def _tabela_md(df: pd.DataFrame) -> str:
    cabecalho = "| " + " | ".join([df.index.name or ""] + [str(c) for c in df.columns]) + " |"
    separador = "|" + "---|" * (len(df.columns) + 1)
    linhas = ["| " + " | ".join([str(i)] + [_fmt(v) for v in linha]) + " |" for i, linha in df.iterrows()]
    return "\n".join([cabecalho, separador, *linhas])


def _fmt(valor) -> str:
    if isinstance(valor, float):
        return "-" if np.isnan(valor) else f"{valor:,.3f}".rstrip("0").rstrip(".")
    return str(valor)
