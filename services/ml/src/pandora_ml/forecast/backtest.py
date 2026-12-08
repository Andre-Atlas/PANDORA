"""Backtesting com origem móvel (*rolling origin*) para o forecast de saldo (#60).

Para cada persona, horizonte H e origem o: o previsor vê o saldo até o (inclusive) e prevê
os dias o+1 ... o+H. O erro é medido na janela inteira de H dias.

Trava do teste (vazamento temporal):
- Modo de desenvolvimento (padrão): a série é cortada no último dia de treino ANTES de qualquer
  cálculo. Os meses de teste do `split.json` nem chegam aos previsores, nem como valor real.
- Modo final (`final=True`, só para a #93): origens a partir do último dia de treino, com alvos
  dentro dos meses de teste.
"""

from __future__ import annotations

import platform
from importlib.metadata import PackageNotFoundError, version

import numpy as np
import pandas as pd

from pandora_ml.forecast.baselines import PREVISORES
from pandora_ml.forecast.dados import UM_DIA, Base, tipo_de_renda
from pandora_ml.forecast.metricas import PISO_MAPE

HORIZONTES = (30, 60, 90)


def origens(
    indice: pd.DatetimeIndex,
    horizonte: int,
    limite: pd.Timestamp,
    passo: int,
    treino_min: int,
    primeira_permitida: pd.Timestamp | None = None,
) -> list[pd.Timestamp]:
    """Origens com pelo menos `treino_min` dias de histórico e alvo até `limite`.

    Ancoradas na última origem possível e recuando de `passo` em `passo` dias.
    """
    primeira = indice[0] + pd.Timedelta(days=treino_min - 1)
    if primeira_permitida is not None:
        primeira = max(primeira, primeira_permitida)
    ultima = limite - pd.Timedelta(days=horizonte)
    if ultima < primeira:
        return []
    n = (ultima - primeira).days // passo + 1
    return [ultima - pd.Timedelta(days=k * passo) for k in reversed(range(n))]


def executar(
    base: Base,
    modelos: list[str] | None = None,
    horizontes: tuple[int, ...] = HORIZONTES,
    passo: int = 7,
    treino_min: int = 90,
    piso: float = PISO_MAPE,
    final: bool = False,
) -> pd.DataFrame:
    """Uma linha por (modelo, persona, horizonte, origem), com as somas que permitem agregar sem viés."""
    modelos = modelos or list(PREVISORES)
    desconhecidos = set(modelos) - set(PREVISORES)
    if desconhecidos:
        raise ValueError(f"modelos desconhecidos: {sorted(desconhecidos)}")

    if final:
        saldo = base.saldo
        limite = saldo.index[-1]
        primeira_permitida = base.ultimo_dia_de_treino
    else:
        saldo = base.saldo.loc[: base.ultimo_dia_de_treino]  # o teste nem entra
        limite = base.ultimo_dia_de_treino
        primeira_permitida = None

    tipos = tipo_de_renda(base.mensal, base.corte_teste)
    linhas = []
    for persona in saldo.columns:
        serie = saldo[persona]
        for horizonte in horizontes:
            for origem in origens(serie.index, horizonte, limite, passo, treino_min, primeira_permitida):
                historico = serie.loc[:origem]
                real = serie.loc[origem + UM_DIA : origem + pd.Timedelta(days=horizonte)].to_numpy()
                assert len(real) == horizonte, (persona, horizonte, origem)
                validos = np.abs(real) >= piso
                for modelo in modelos:
                    previsto = PREVISORES[modelo](historico, horizonte)
                    erro = np.abs(real - previsto)
                    linhas.append(
                        {
                            "modelo": modelo,
                            "persona": persona,
                            "grupo": base.grupos.get(persona, "?"),
                            "tipo_renda": tipos.get(persona, "?"),
                            "horizonte": horizonte,
                            "origem": origem.date().isoformat(),
                            "soma_erro_abs": float(erro.sum()),
                            "soma_real_abs": float(np.abs(real).sum()),
                            "soma_ape": float((erro[validos] / np.abs(real[validos])).sum()),
                            "dias_mape": int(validos.sum()),
                            "dias": horizonte,
                            "erro_no_ultimo_dia": float(real[-1] - previsto[-1]),
                        }
                    )
    return pd.DataFrame(linhas)


def agregar(resultados: pd.DataFrame, chaves: list[str]) -> pd.DataFrame:
    """WAPE, MAPE (dias acima do piso), MAE e número de origens por grupo de chaves."""
    g = resultados.groupby(chaves, sort=True)
    somas = g[["soma_erro_abs", "soma_real_abs", "soma_ape", "dias_mape", "dias"]].sum()
    tabela = pd.DataFrame(
        {
            "wape": somas["soma_erro_abs"] / somas["soma_real_abs"],
            "mape": somas["soma_ape"] / somas["dias_mape"].where(somas["dias_mape"] > 0),
            "mae": somas["soma_erro_abs"] / somas["dias"],
            "dias_fora_do_mape": 1 - somas["dias_mape"] / somas["dias"],
            "origens": g.size(),  # as chaves sempre incluem o modelo: uma linha por origem
        }
    )
    return tabela


def resumir(resultados: pd.DataFrame, config: dict) -> dict:
    """Conteúdo do metrics.json."""
    geral = agregar(resultados, ["modelo", "horizonte"])
    por_renda = agregar(resultados, ["modelo", "horizonte", "tipo_renda"])
    por_persona = agregar(resultados, ["modelo", "horizonte", "persona"])
    melhor = geral["wape"].groupby(level="horizonte").idxmin().map(lambda chave: chave[0])
    return {
        "config": config,
        "ambiente": _ambiente(),
        "melhor_baseline_por_horizonte_wape": {int(h): m for h, m in melhor.items()},
        "geral": _registros(geral),
        "por_tipo_de_renda": _registros(por_renda),
        "por_persona": _registros(por_persona),
    }


def _registros(tabela: pd.DataFrame) -> list[dict]:
    saida = tabela.reset_index()
    saida = saida.astype({c: float for c in ["wape", "mape", "mae", "dias_fora_do_mape", "origens"]})
    return [
        {k: (None if isinstance(v, float) and np.isnan(v) else (round(v, 4) if isinstance(v, float) else v))
         for k, v in linha.items()}
        for linha in saida.to_dict(orient="records")
    ]


def _ambiente() -> dict:
    pacotes = {}
    for nome in ["numpy", "pandas", "statsmodels"]:
        try:
            pacotes[nome] = version(nome)
        except PackageNotFoundError:
            pacotes[nome] = None
    return {"python": platform.python_version(), **pacotes}


def tabela_markdown(resultados: pd.DataFrame, config: dict) -> str:
    geral = agregar(resultados, ["modelo", "horizonte"])
    por_renda = agregar(resultados, ["modelo", "horizonte", "tipo_renda"])
    por_persona = agregar(resultados, ["modelo", "horizonte", "persona"])
    modelos = list(dict.fromkeys(resultados["modelo"]))
    modo = "final (meses de teste)" if config["final"] else "desenvolvimento (teste travado)"

    partes = [
        "# Forecast: baselines por persona e horizonte",
        "",
        (
            f"Modo: **{modo}**. Origens a cada {config['passo']} dias, histórico mínimo de "
            f"{config['treino_min']} dias, alvo até {config['limite']}. "
            f"MAPE só nos dias com |saldo| >= R$ {config['piso_mape']:.0f}."
        ),
        "Gerado por `pandora-ml forecast-backtest`. A métrica principal é o **WAPE** (o MAPE explode",
        "com saldo perto de zero). Meta do escopo: MAPE <= 15% em 30 dias.",
        "",
        "## Todas as personas",
        "",
        _pivot(geral, "horizonte", modelos, formato=_wape_mape),
        "",
        "Cada célula: WAPE / MAPE. Em negrito, o menor WAPE do horizonte.",
        "",
        "## Por tipo de renda",
        "",
        _pivot(por_renda, ["tipo_renda", "horizonte"], modelos, formato=_wape_mape),
        "",
        "## Por persona (WAPE / MAPE)",
        "",
    ]
    for horizonte in sorted(resultados["horizonte"].unique()):
        recorte = por_persona.xs(horizonte, level="horizonte")
        partes += [f"### {horizonte} dias", "", _pivot(recorte, "persona", modelos, formato=_wape_mape), ""]
    return "\n".join(partes)


def _pivot(tabela: pd.DataFrame, linhas, modelos: list[str], formato) -> str:
    linhas = [linhas] if isinstance(linhas, str) else linhas
    largo = tabela.reset_index().set_index(linhas + ["modelo"])[["wape", "mape"]]
    chaves = list(dict.fromkeys(i[:-1] for i in largo.index))
    cabecalho = "| " + " | ".join(linhas + modelos) + " |"
    separador = "|" + "---|" * (len(linhas) + len(modelos))
    corpo = []
    for chave in chaves:
        valores = {m: largo.loc[(*chave, m)] for m in modelos if (*chave, m) in largo.index}
        melhor = min(valores, key=lambda m: valores[m]["wape"]) if valores else None
        celulas = []
        for m in modelos:
            if m not in valores:
                celulas.append("-")
                continue
            texto = formato(valores[m])
            celulas.append(f"**{texto}**" if m == melhor else texto)
        corpo.append("| " + " | ".join([str(c) for c in chave] + celulas) + " |")
    return "\n".join([cabecalho, separador, *corpo])


def _wape_mape(linha: pd.Series) -> str:
    mape = "-" if pd.isna(linha["mape"]) else f"{linha['mape']:.1%}"
    return f"{linha['wape']:.1%} / {mape}"
