"""Registra medições da Elpis (latência e qualidade) no MLflow local, para comparar antes e depois de cada item.

Cada medição vira uma execução no experimento `elpis-medicoes`, com a fase e o item como etiquetas e as
métricas com os nomes fixos abaixo, o que permite pôr qualquer par lado a lado na tela "Compare" do MLflow.
Nada vai para fora da máquina: o servidor é o `mlflow-rag` do `.claude/launch.json` (porta 5001).

Uso, de services/rag com o servidor no ar:
    uv run --frozen --extra train python ../../evals/homologacao/mlflow_registro.py baseline
    uv run --frozen --extra train python ../../evals/homologacao/mlflow_registro.py arquivo \
        --nome "1-streaming" --fase 1 --item streaming --latencia resultado_latencia.json
    uv run --frozen --extra train python ../../evals/homologacao/mlflow_registro.py tudo
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

AQUI = Path(__file__).parent
EXPERIMENTO = "elpis-medicoes"
URI = os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5001")

# Os números de 02/12/2026 (resultado_latencia.json, resultado_fidelidade.json e a recuperação no dev):
# o ponto de partida do plano de latência e qualidade.
BASELINE = {
    "p95_fria_s": 23.3,
    "fidelidade": 0.603,
    "relevancia": 0.598,
    "precisao_contexto": 0.739,
    "hit_3": 0.739,
    "hit_5": 0.848,
    "mrr": 0.670,
}
METAS = {"p95_fria_s": 12.0, "primeira_palavra_s": 3.0, "fidelidade": 0.78, "precisao_contexto": 0.82}


def _git() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=AQUI, capture_output=True, text=True).stdout.strip()


def registrar(nome: str, metricas: dict[str, float], fase: str, item: str, params: dict | None = None,
              artefatos: list[Path] | None = None) -> str:
    import mlflow

    mlflow.set_tracking_uri(URI)
    mlflow.set_experiment(EXPERIMENTO)
    with mlflow.start_run(run_name=nome) as run:
        mlflow.set_tags({"fase": fase, "item": item, "git": _git()})
        if params:
            mlflow.log_params(params)
        mlflow.log_metrics({k: float(v) for k, v in metricas.items() if v is not None})
        for a in artefatos or []:
            if a.exists():
                mlflow.log_artifact(str(a))
        return run.info.run_id


def metricas_de_latencia(caminho: Path) -> dict[str, float]:
    d = json.loads(caminho.read_text(encoding="utf-8"))
    r = d["resumo"]
    saida = {"p95_fria_s": r["fria"]["p95_s"], "mediana_fria_s": r["fria"]["mediana_s"]}
    for fase in ("preparo", "repetida", "com_arquivo", "primeira_palavra"):
        if fase in r:
            saida[f"p95_{fase}_s"] = r[fase]["p95_s"]
            saida[f"mediana_{fase}_s"] = r[fase]["mediana_s"]
    if "primeira_palavra" in r:
        saida["primeira_palavra_s"] = r["primeira_palavra"]["p95_s"]
    return saida


def metricas_de_fidelidade(caminho: Path) -> dict[str, float]:
    d = json.loads(caminho.read_text(encoding="utf-8"))
    return {
        "fidelidade": d.get("fidelidade_media_por_resposta") or d.get("fidelidade"),
        "relevancia": d.get("relevancia_da_resposta") or d.get("relevancia"),
        "precisao_contexto": d.get("precisao_do_contexto") or d.get("precisao_contexto"),
        **{k: d[k] for k in ("hit_3", "hit_5", "mrr", "recall_contexto") if d.get(k) is not None},
    }


def numeros(valor, prefixo: str = "") -> dict[str, float]:
    """Todo número de um resultado, com o caminho no nome (`resumo.fria.p95_s`). Listas ficam de fora: são os casos."""
    if isinstance(valor, dict):
        saida: dict[str, float] = {}
        for chave, v in valor.items():
            saida |= numeros(v, f"{prefixo}.{chave}" if prefixo else re.sub(r"[^\w\-. /]", "_", chave))
        return saida
    return {prefixo: float(valor)} if isinstance(valor, (int, float)) and prefixo else {}


def registrar_tudo(pasta: Path = AQUI) -> list[str]:
    """Uma execução por arquivo `resultado_*.json`. O par `x` e `x_antes` fica com o mesmo item, para comparar."""
    nomes = []
    for caminho in sorted(pasta.glob("resultado_*.json")):
        nome = caminho.stem.removeprefix("resultado_")
        metricas = numeros(json.loads(caminho.read_text(encoding="utf-8")))
        if not metricas:
            continue
        item = nome.removesuffix("_antes")
        registrar(nome, metricas, "antes" if nome != item else "medido", item, artefatos=[caminho])
        nomes.append(nome)
    return nomes


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("baseline")
    sub.add_parser("tudo", help="registra todos os resultado_*.json desta pasta")
    a = sub.add_parser("arquivo")
    a.add_argument("--nome", required=True)
    a.add_argument("--fase", required=True)
    a.add_argument("--item", required=True)
    a.add_argument("--latencia", type=Path)
    a.add_argument("--fidelidade", type=Path)
    a.add_argument("--metrica", action="append", default=[], help="nome=valor, repetível")
    a.add_argument("--param", action="append", default=[], help="nome=valor, repetível")
    args = ap.parse_args()
    if args.cmd == "baseline":
        run = registrar("0-baseline", BASELINE, "0", "baseline", {"modelo": "qwen2.5:14b", "k": 3},
                        [AQUI / "resultado_latencia.json", AQUI / "resultado_fidelidade.json"])
        registrar("metas", METAS, "0", "metas")
        print(run)
        return
    if args.cmd == "tudo":
        print("\n".join(registrar_tudo()))
        return
    metricas: dict[str, float] = {}
    arquivos = []
    for caminho, ler in ((args.latencia, metricas_de_latencia), (args.fidelidade, metricas_de_fidelidade)):
        if caminho:
            caminho = caminho if caminho.is_absolute() else AQUI / caminho
            metricas |= ler(caminho)
            arquivos.append(caminho)
    for par in args.metrica:
        k, _, v = par.partition("=")
        metricas[k] = float(v)
    params = dict(p.partition("=")[::2] for p in args.param)
    print(registrar(args.nome, metricas, args.fase, args.item, params, arquivos))


if __name__ == "__main__":
    main()
