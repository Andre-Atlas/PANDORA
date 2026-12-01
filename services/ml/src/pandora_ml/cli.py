"""`pandora-ml treinar` e `pandora-ml avaliar`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main(argumentos: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="pandora-ml", description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    treinar = comandos.add_parser("treinar", help="treina e grava o modelo servido pela API")
    treinar.add_argument("--dados", type=Path, required=True, help="transacoes.csv do gerador sintético")
    treinar.add_argument("--saida", type=Path, required=True)
    avaliar = comandos.add_parser("avaliar", help="mede o classificador contra as metas do escopo")
    avaliar.add_argument("--dados", type=Path, required=True)
    avaliar.add_argument("--saida", type=Path, help="grava o relatório em JSON")
    _comandos_do_forecast(comandos)
    a = parser.parse_args(argumentos)

    if a.comando.startswith("forecast-"):
        _rodar_forecast(a)
        return
    if a.comando == "treinar":
        from pandora_ml.classificador.treino import treinar_arquivo

        artefato = treinar_arquivo(a.dados, a.saida)
        print(f"{artefato['versao']}: {artefato['linhas_de_treino']} transações de treino, modelo em {a.saida}")
        return
    from pandora_ml.classificador.avaliacao import avaliar as _avaliar

    relatorio = json.dumps(_avaliar(a.dados), ensure_ascii=False, indent=2)
    if a.saida:
        a.saida.parent.mkdir(parents=True, exist_ok=True)
        a.saida.write_text(relatorio + "\n", encoding="utf-8")
    print(relatorio)


def _comandos_do_forecast(comandos) -> None:
    from pandora_ml.forecast.dados import PASTA_PADRAO

    eda = comandos.add_parser("forecast-eda", help="análise exploratória do saldo diário (#60)")
    eda.add_argument("--dados-dir", type=Path, default=PASTA_PADRAO, help="pasta saida/ do gerador sintético")
    eda.add_argument("--saida", type=Path, default=Path("resultados/forecast"))

    bt = comandos.add_parser("forecast-backtest", help="backtesting dos baselines do forecast (#60)")
    bt.add_argument("--dados-dir", type=Path, default=PASTA_PADRAO, help="pasta saida/ do gerador sintético")
    bt.add_argument("--saida", type=Path, default=Path("resultados/forecast"))
    bt.add_argument("--modelos", nargs="+", help="padrão: todos os baselines")
    bt.add_argument("--horizontes", nargs="+", type=int, default=[30, 60, 90])
    bt.add_argument("--passo", type=int, default=7, help="dias entre origens")
    bt.add_argument("--treino-min", type=int, default=90, help="dias mínimos de histórico na origem")
    bt.add_argument("--piso-mape", type=float, default=100.0, help="MAPE só com |saldo| >= piso (R$)")
    bt.add_argument(
        "--final",
        action="store_true",
        help="mede nos meses de teste do split; use só no fechamento (#93)",
    )


def _rodar_forecast(a: argparse.Namespace) -> None:
    from pandora_ml.forecast.dados import carregar

    base = carregar(a.dados_dir)
    a.saida.mkdir(parents=True, exist_ok=True)

    if a.comando == "forecast-eda":
        from pandora_ml.forecast.eda import relatorio_markdown, resumo_por_persona

        resumo = resumo_por_persona(base)
        resumo.to_csv(a.saida / "eda.csv", encoding="utf-8")
        (a.saida / "eda.md").write_text(relatorio_markdown(resumo, base), encoding="utf-8")
        print(resumo.to_string())
        print(f"\nRelatório em {a.saida / 'eda.md'}")
        return

    from pandora_ml.forecast.backtest import executar, resumir, tabela_markdown

    limite = base.saldo.index[-1] if a.final else base.ultimo_dia_de_treino
    config = {
        "final": a.final,
        "passo": a.passo,
        "treino_min": a.treino_min,
        "piso_mape": a.piso_mape,
        "horizontes": a.horizontes,
        "limite": limite.date().isoformat(),
        "corte_teste": base.corte_teste.date().isoformat(),
    }
    resultados = executar(
        base,
        modelos=a.modelos,
        horizontes=tuple(a.horizontes),
        passo=a.passo,
        treino_min=a.treino_min,
        piso=a.piso_mape,
        final=a.final,
    )
    sufixo = "-final" if a.final else ""
    resultados.to_csv(a.saida / f"backtest-origens{sufixo}.csv", index=False, encoding="utf-8")
    metricas = resumir(resultados, config)
    (a.saida / f"metrics{sufixo}.json").write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tabela = tabela_markdown(resultados, config)
    (a.saida / f"baselines{sufixo}.md").write_text(tabela + "\n", encoding="utf-8")
    print(tabela)


if __name__ == "__main__":
    main()
