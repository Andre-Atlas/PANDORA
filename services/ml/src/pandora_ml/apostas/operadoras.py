from __future__ import annotations

import csv
import json
import os
import re
import shutil
import tempfile
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

PASTA_DADOS = Path(__file__).resolve().parent / "dados"
CAMINHO_OPERADORAS_PADRAO = PASTA_DADOS / "operadoras_spa.csv"
CAMINHO_APELIDOS_PADRAO = PASTA_DADOS / "apelidos_intermediadores.json"
CABECALHO_DESCRICAO_SPA = "Empresas autorizadas a explorar a modalidade lotérica de aposta de quota fixa"
CABECALHO_COLUNAS_SPA = [
    "",
    "PORTARIA DE AUTORIZAÇÃO",
    "DENOMINAÇÃO SOCIAL DA EMPRESA",
    "CNPJ",
    "MARCAS",
    "DOMÍNIOS",
    "NÚMERO E ANO DO REQUERIMENTO",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
]


class ListaOperadoras(list[dict[str, Any]]):
    """Lista de operadoras SPA/MF que expõe metadados da versão carregada."""

    def __init__(
        self,
        itens: list[dict[str, Any]] = (),  # type: ignore[assignment]
        metadados: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(itens)
        self.metadados: dict[str, Any] = dict(metadados or {})
        self.data_versao: str | None = self.metadados.get("data_versao")
        self.fonte: str | None = self.metadados.get("fonte")


def normalizar_texto(texto: Any) -> str:
    """Padroniza textos para facilitar comparações."""
    texto_str = str(texto or "").upper()

    texto_str = unicodedata.normalize("NFKD", texto_str)
    texto_str = "".join(
        caractere for caractere in texto_str
        if not unicodedata.combining(caractere)
    )

    texto_str = re.sub(r"[^A-Z0-9]", " ", texto_str)
    texto_str = re.sub(r"\s+", " ", texto_str)

    return texto_str.strip()


def normalizar_cnpj(cnpj: Any) -> str:
    """Remove caracteres não numéricos do CNPJ."""
    return re.sub(r"\D", "", str(cnpj or ""))


def normalizar_dominio(dominio: Any) -> str:
    """Padroniza domínios para comparação."""
    dominio_str = str(dominio or "").lower().strip()

    dominio_str = re.sub(r"^https?://", "", dominio_str)
    dominio_str = re.sub(r"^www\.", "", dominio_str)

    dominio_str = dominio_str.split("/")[0]
    dominio_str = dominio_str.split(":")[0]

    return dominio_str.strip(".")


def buscar_operadora_por_nome(
    nome: str,
    operadoras: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Busca uma operadora pelo nome empresarial ou por suas marcas."""
    nome_normalizado = normalizar_texto(nome)

    if not nome_normalizado:
        return None

    for operadora in operadoras:
        nomes = [
            operadora.get("nome", ""),
            operadora.get("marca", ""),
        ]

        nomes.extend(operadora.get("marcas") or [])

        for nome_cadastrado in nomes:
            if nome_normalizado == normalizar_texto(nome_cadastrado):
                return operadora

    return None


def verificar_operadora_autorizada(
    nome: str | None = None,
    cnpj: str | None = None,
    dominio: str | None = None,
    operadoras: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verifica se a operadora consta na lista fornecida."""
    operadoras = operadoras or []

    cnpj_normalizado = normalizar_cnpj(cnpj)
    dominio_normalizado = normalizar_dominio(dominio)

    # Busca pelo CNPJ
    if cnpj_normalizado:
        for operadora in operadoras:
            cnpj_cadastrado = normalizar_cnpj(operadora.get("cnpj"))

            if cnpj_normalizado == cnpj_cadastrado:
                return {
                    "encontrada": True,
                    "autorizada": True,
                    "operadora": operadora,
                    "evidencia": "CNPJ exato",
                }

    # Busca pelo domínio
    if dominio_normalizado:
        for operadora in operadoras:
            dominios = operadora.get("dominios") or []

            for dominio_cadastrado in dominios:
                dominio_limpo = normalizar_dominio(dominio_cadastrado)

                if dominio_normalizado == dominio_limpo:
                    return {
                        "encontrada": True,
                        "autorizada": True,
                        "operadora": operadora,
                        "evidencia": "Domínio exato",
                    }

    # Busca pelo nome ou marca
    if nome:
        resultado = buscar_operadora_por_nome(nome, operadoras)

        if resultado:
            return {
                "encontrada": True,
                "autorizada": True,
                "operadora": resultado,
                "evidencia": "Nome ou marca exatos",
            }

    return {
        "encontrada": False,
        "autorizada": None,
        "operadora": None,
        "evidencia": None,
    }


def _caminho_metadados(caminho: str | Path | None = None) -> Path:
    base = Path(caminho) if caminho is not None else CAMINHO_OPERADORAS_PADRAO
    if base.name.endswith(".meta.json"):
        return base
    return base.with_suffix(".meta.json")


def metadados_operadoras(caminho: str | Path | None = None) -> dict[str, Any]:
    """Lê os metadados (data da versão, fonte e histórico) da lista SPA/MF."""
    caminho_meta = _caminho_metadados(caminho)
    if not caminho_meta.exists():
        return {
            "data_versao": None,
            "fonte": None,
            "arquivo": Path(caminho).name if caminho else CAMINHO_OPERADORAS_PADRAO.name,
            "historico": [],
        }
    return json.loads(caminho_meta.read_text(encoding="utf-8-sig"))


def _normalizar_lista_strings(valor: Any) -> list[str]:
    if valor is None:
        return []
    if isinstance(valor, str):
        texto = valor.strip()
        return [texto] if texto else []
    if isinstance(valor, list):
        return [str(v).strip() for v in valor if v is not None and str(v).strip()]
    return []


def _ler_apelidos_e_intermediadores(caminho_tabela: Path) -> dict[str, Any]:
    if not caminho_tabela.exists():
        return {"apelidos": {}, "intermediadores": []}
    dados = json.loads(caminho_tabela.read_text(encoding="utf-8-sig"))
    apelidos_raw = dados.get("apelidos") or {}
    intermediadores_raw = dados.get("intermediadores") or []
    intermediadores: list[dict[str, Any] | str] = []
    for item in intermediadores_raw:
        if isinstance(item, str):
            if item.strip():
                intermediadores.append(item.strip())
        elif isinstance(item, dict):
            nome = str(item.get("nome") or "").strip()
            aliases = _normalizar_lista_strings(item.get("aliases"))
            if nome or aliases:
                intermediadores.append({"nome": nome, "aliases": aliases})
    return {
        "apelidos": {str(k): str(v) for k, v in apelidos_raw.items() if k and v},
        "intermediadores": intermediadores,
    }


@lru_cache(maxsize=1)
def _carregar_apelidos_e_intermediadores_padrao() -> dict[str, Any]:
    return _ler_apelidos_e_intermediadores(CAMINHO_APELIDOS_PADRAO)


def carregar_apelidos_e_intermediadores(
    caminho: str | Path | None = None,
) -> dict[str, Any]:
    """Carrega a tabela de apelidos de casas de aposta e intermediadores de pagamento."""
    if caminho is None:
        return _carregar_apelidos_e_intermediadores_padrao()
    return _ler_apelidos_e_intermediadores(Path(caminho))


def _ler_operadoras_csv(caminho: str | Path) -> list[dict[str, Any]]:
    operadoras: list[dict[str, Any]] = []

    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.reader(arquivo, delimiter=";")

        # Ignora a descrição inicial e o cabeçalho
        next(leitor, None)
        next(leitor, None)

        operadora_atual: dict[str, Any] | None = None

        for linha in leitor:
            linha += [""] * (7 - len(linha))

            nome = linha[2].strip()
            cnpj = linha[3].strip()
            marca = linha[4].strip()
            dominio = linha[5].strip()
            portaria = linha[1].strip()
            requerimento = linha[6].strip()

            # Nova empresa
            if nome and cnpj:
                operadora_atual = {
                    "nome": nome,
                    "cnpj": cnpj,
                    "marcas": [],
                    "marca": "",
                    "dominios": [],
                    "portaria": portaria,
                    "requerimento": requerimento,
                }

                operadoras.append(operadora_atual)

            # Ignora linhas sem empresa anterior
            if operadora_atual is None:
                continue

            # Adiciona marcas e domínios à empresa atual
            if marca and marca not in operadora_atual["marcas"]:
                operadora_atual["marcas"].append(marca)

            if dominio and dominio not in operadora_atual["dominios"]:
                operadora_atual["dominios"].append(dominio)

            # Mantém compatibilidade com o código existente
            if operadora_atual["marcas"]:
                operadora_atual["marca"] = operadora_atual["marcas"][0]

    return operadoras


def _ler_operadoras_json(caminho: str | Path) -> list[dict[str, Any]]:
    bruto = json.loads(Path(caminho).read_text(encoding="utf-8-sig"))
    itens = bruto.get("operadoras", bruto) if isinstance(bruto, dict) else bruto
    if not isinstance(itens, list):
        raise ValueError("Arquivo JSON de operadoras deve conter uma lista.")

    operadoras: list[dict[str, Any]] = []
    for item in itens:
        if not isinstance(item, dict):
            continue
        nome = str(item.get("nome") or "").strip()
        cnpj = str(item.get("cnpj") or "").strip()
        if not nome or not cnpj:
            continue
        marcas = _normalizar_lista_strings(item.get("marcas"))
        marca_unica = str(item.get("marca") or "").strip()
        if marca_unica and marca_unica not in marcas:
            marcas.insert(0, marca_unica)
        dominios = _normalizar_lista_strings(item.get("dominios"))
        operadoras.append({
            "nome": nome,
            "cnpj": cnpj,
            "marcas": marcas,
            "marca": marcas[0] if marcas else "",
            "dominios": dominios,
            "portaria": str(item.get("portaria") or "").strip(),
            "requerimento": str(item.get("requerimento") or "").strip(),
        })
    return operadoras


def _escrever_atomico(caminho: Path, escritor_fn: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=caminho.parent,
            prefix=f".{caminho.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            escritor_fn(tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, caminho)
    except BaseException:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _escrever_operadoras_csv(caminho: Path, operadoras: list[dict[str, Any]]) -> None:
    def _gravar(arquivo: Any) -> None:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow([CABECALHO_DESCRICAO_SPA] + [""] * 14)
        escritor.writerow(CABECALHO_COLUNAS_SPA)

        for indice, op in enumerate(operadoras, start=1):
            marcas = list(op.get("marcas") or ([] if not op.get("marca") else [op["marca"]]))
            dominios = list(op.get("dominios") or [])
            total_linhas = max(1, len(marcas), len(dominios))
            for pos in range(total_linhas):
                linha = [""] * 15
                if pos == 0:
                    linha[0] = str(indice)
                    linha[1] = op.get("portaria", "")
                    linha[2] = op["nome"]
                    linha[3] = op["cnpj"]
                    linha[6] = op.get("requerimento", "")
                linha[4] = marcas[pos] if pos < len(marcas) else ""
                linha[5] = dominios[pos] if pos < len(dominios) else ""
                escritor.writerow(linha)

    _escrever_atomico(caminho, _gravar)


def _caminho_snapshot(destino: Path, data_anterior: str) -> Path:
    pasta_historico = destino.parent / "historico"
    pasta_historico.mkdir(parents=True, exist_ok=True)
    sufixo_data = re.sub(r"[^0-9A-Za-z_-]", "-", str(data_anterior or "anterior"))
    candidato = pasta_historico / f"{destino.stem}_{sufixo_data}{destino.suffix}"
    contador = 1
    while candidato.exists():
        candidato = pasta_historico / f"{destino.stem}_{sufixo_data}_{contador}{destino.suffix}"
        contador += 1
    return candidato


def carregar_operadoras(caminho: str | Path | None = None) -> ListaOperadoras:
    """
    Carrega e agrupa as operadoras do CSV oficial da SPA/MF.
    Uma empresa pode possuir várias marcas e domínios.
    """
    if caminho is None:
        caminho = CAMINHO_OPERADORAS_PADRAO

    operadoras = _ler_operadoras_csv(caminho)
    meta = metadados_operadoras(caminho)
    return ListaOperadoras(operadoras, metadados=meta)


def atualizar_operadoras(
    arquivo: str | Path,
    data_versao: str | None = None,
    fonte: str | None = None,
    destino: str | Path | None = None,
) -> dict[str, Any]:
    """Atualiza `operadoras_spa.csv` e `operadoras_spa.meta.json` preservando histórico."""
    origem = Path(arquivo)
    if not origem.exists():
        raise FileNotFoundError(f"Arquivo de operadoras não encontrado: {origem}")

    if data_versao is not None:
        date.fromisoformat(data_versao)
        nova_data = data_versao
    else:
        nova_data = date.today().isoformat()

    destino_csv = Path(destino) if destino is not None else CAMINHO_OPERADORAS_PADRAO
    if origem.suffix.lower() == ".json":
        novas_operadoras = _ler_operadoras_json(origem)
    else:
        novas_operadoras = _ler_operadoras_csv(origem)

    if not novas_operadoras:
        raise ValueError(f"Nenhuma operadora válida encontrada em {origem}")

    nova_fonte = fonte or f"Lista oficial SPA/MF ({origem.name})"

    meta_anterior = metadados_operadoras(destino_csv)
    historico = list(meta_anterior.get("historico") or [])
    snapshot_anterior: str | None = None
    cnpjs_anteriores: dict[str, str] = {}

    if destino_csv.exists():
        operadoras_anteriores = _ler_operadoras_csv(destino_csv)
        cnpjs_anteriores = {
            normalizar_cnpj(op.get("cnpj")): op.get("nome", "")
            for op in operadoras_anteriores
            if normalizar_cnpj(op.get("cnpj"))
        }
        data_anterior = meta_anterior.get("data_versao") or "anterior"
        snapshot_path = _caminho_snapshot(destino_csv, data_anterior)
        shutil.copy2(destino_csv, snapshot_path)
        snapshot_anterior = str(snapshot_path.relative_to(destino_csv.parent))
        if not historico:
            historico.append({
                "data_versao": data_anterior,
                "fonte": meta_anterior.get("fonte"),
                "total_operadoras": len(operadoras_anteriores),
            })

    cnpjs_novos = {
        normalizar_cnpj(op.get("cnpj")): op.get("nome", "")
        for op in novas_operadoras
        if normalizar_cnpj(op.get("cnpj"))
    }
    adicionadas = sorted(cnpjs_novos[c] for c in cnpjs_novos.keys() - cnpjs_anteriores.keys())
    removidas = sorted(cnpjs_anteriores[c] for c in cnpjs_anteriores.keys() - cnpjs_novos.keys())

    _escrever_operadoras_csv(destino_csv, novas_operadoras)

    registro_atual: dict[str, Any] = {
        "data_versao": nova_data,
        "fonte": nova_fonte,
        "total_operadoras": len(novas_operadoras),
        "adicionadas": adicionadas,
        "removidas": removidas,
    }
    if snapshot_anterior is not None:
        registro_atual["snapshot_anterior"] = snapshot_anterior
    historico.append(registro_atual)

    novos_metadados = {
        "data_versao": nova_data,
        "fonte": nova_fonte,
        "arquivo": destino_csv.name,
        "total_operadoras": len(novas_operadoras),
        "historico": historico,
    }
    caminho_meta = _caminho_metadados(destino_csv)
    conteudo_meta = json.dumps(novos_metadados, ensure_ascii=False, indent=2) + "\n"
    _escrever_atomico(caminho_meta, lambda f: f.write(conteudo_meta))

    return {
        "destino": str(destino_csv),
        "metadados_path": str(caminho_meta),
        "data_versao": nova_data,
        "fonte": nova_fonte,
        "total_operadoras": len(novas_operadoras),
        "adicionadas": adicionadas,
        "removidas": removidas,
        "snapshot_anterior": snapshot_anterior,
        "historico_versoes": len(historico),
    }
