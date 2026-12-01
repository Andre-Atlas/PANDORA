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
    a = parser.parse_args(argumentos)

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


if __name__ == "__main__":
    main()
