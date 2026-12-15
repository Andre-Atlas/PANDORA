"""Hook do MkDocs para montar o staging de `docs/` e normalizar links sem editar `docs/`."""

from __future__ import annotations

import os
import posixpath
import re
import shutil
from pathlib import Path

REPO_BLOB = "https://github.com/Andre-Atlas/PANDORA/blob/main"
REPO_TREE = "https://github.com/Andre-Atlas/PANDORA/tree/main"

SITE_DIR = Path(__file__).resolve().parent
RAIZ_REPO = SITE_DIR.parent
DOCS_ORIGEM = RAIZ_REPO / "docs"
STAGING_DIR = SITE_DIR / ".build_docs"

PASTAS_IGNORADAS_DOCS = {"atlas"}
ARQUIVOS_IGNORADOS_DOCS = {"branch-docs.md"}

EXTENSOES_PROIBIDAS = {
    ".csv",
    ".mp4",
    ".mov",
    ".webm",
    ".avi",
    ".mkv",
    ".wav",
    ".mp3",
    ".ogg",
    ".env",
    ".key",
    ".pem",
    ".db",
    ".sqlite",
    ".joblib",
    ".pkl",
    ".zip",
    ".tar",
    ".gz",
}

ATIVOS_DS_PERMITIDOS = [
    "Marca/elpis-medalhao.svg",
    "Marca/caixa-esperanca.svg",
    "Cena/pandora-cena-1600.webp",
    "Ornamentos/meandro.svg",
    "Ornamentos/serra.svg",
]


def _arquivo_proibido(caminho: Path) -> bool:
    nome = caminho.name.lower()
    if nome.startswith(".env") or nome in {".ds_store", "thumbs.db"}:
        return True
    return caminho.suffix.lower() in EXTENSOES_PROIBIDAS


def _copiar_docs_filtrados() -> None:
    for raiz, dirs, arquivos in os.walk(DOCS_ORIGEM):
        raiz_path = Path(raiz)
        rel_raiz = raiz_path.relative_to(DOCS_ORIGEM)

        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and not (rel_raiz == Path(".") and d.lower() in PASTAS_IGNORADAS_DOCS)
        ]

        destino_dir = STAGING_DIR / rel_raiz
        destino_dir.mkdir(parents=True, exist_ok=True)

        for arquivo in arquivos:
            origem = raiz_path / arquivo
            if origem.is_symlink():
                continue
            if rel_raiz == Path(".") and arquivo in ARQUIVOS_IGNORADOS_DOCS:
                continue
            if rel_raiz == Path("apresentacao") and arquivo == "README.md":
                continue
            if _arquivo_proibido(origem):
                continue
            shutil.copy2(origem, destino_dir / arquivo)


def _copiar_ativos_design_system() -> None:
    ds_assets = RAIZ_REPO / "frontend" / "design-system" / "assets"
    destino_base = STAGING_DIR / "ativos-ds"

    for rel in ATIVOS_DS_PERMITIDOS:
        origem = ds_assets / rel
        if origem.is_file():
            destino = destino_base / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, destino)

    for subpasta, extensoes in [("Telas", {".png"}), ("Telas/responsivo", {".jpg", ".jpeg", ".png"})]:
        pasta_origem = ds_assets / subpasta
        if not pasta_origem.is_dir():
            continue
        for item in pasta_origem.iterdir():
            if item.is_file() and item.suffix.lower() in extensoes:
                destino = destino_base / subpasta / item.name
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, destino)


def on_config(config):  # noqa: ANN001, ANN201
    """Monta `site/.build_docs/` limpo a partir de `docs/`, `README.md` e páginas do site."""
    if STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    (STAGING_DIR / ".gitkeep").touch()

    _copiar_docs_filtrados()
    _copiar_ativos_design_system()

    # README.md da raiz vira index.md
    shutil.copy2(RAIZ_REPO / "README.md", STAGING_DIR / "index.md")

    # Apresentação (já existente em docs/apresentacao/README.md) vira apresentacao.md
    apresentacao_origem = DOCS_ORIGEM / "apresentacao" / "README.md"
    if apresentacao_origem.is_file():
        shutil.copy2(apresentacao_origem, STAGING_DIR / "apresentacao.md")

    # Páginas de índice e CSS do próprio site
    shutil.copy2(SITE_DIR / "paginas" / "entregas.md", STAGING_DIR / "entregas" / "index.md")
    (STAGING_DIR / "ml").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SITE_DIR / "paginas" / "ml.md", STAGING_DIR / "ml" / "index.md")

    estilos_dest = STAGING_DIR / "estilos"
    estilos_dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SITE_DIR / "estilos" / "pandora.css", estilos_dest / "pandora.css")
    # Ícone do app (o mesmo favicon do apps/web) no cabeçalho e na aba
    shutil.copy2(SITE_DIR / "estilos" / "icone-pandora.png", estilos_dest / "icone-pandora.png")

    return config


def _eh_url_externa(url: str) -> bool:
    return url.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:"))


def _github_url(rel_repo: str, ancora: str = "") -> str:
    caminho_fs = RAIZ_REPO / rel_repo
    base = REPO_TREE if caminho_fs.is_dir() else REPO_BLOB
    return f"{base}/{rel_repo}{ancora}"


def _reescrever_alvo(alvo: str, origem_repo: str) -> str:
    if not alvo or _eh_url_externa(alvo):
        return alvo

    parte_caminho, sep_hash, ancora_part = alvo.partition("#")
    ancora = f"#{ancora_part}" if sep_hash else ""
    parte_caminho = parte_caminho.split("?", 1)[0].strip()
    if not parte_caminho:
        return alvo

    dir_origem = posixpath.dirname(origem_repo)
    norm_repo = (
        posixpath.normpath(posixpath.join(dir_origem, parte_caminho))
        if dir_origem
        else posixpath.normpath(parte_caminho)
    )

    # Ativos do design system copiados para ativos-ds/ no staging
    if norm_repo.startswith("frontend/design-system/assets/"):
        rel_ds = norm_repo[len("frontend/design-system/assets/") :]
        if (STAGING_DIR / "ativos-ds" / rel_ds).is_file():
            if origem_repo in {"README.md", "docs/apresentacao/README.md"}:
                return f"ativos-ds/{rel_ds}{ancora}"
            rel_atual_dir = posixpath.dirname(origem_repo[len("docs/") :])
            rel_alvo = posixpath.relpath(f"ativos-ds/{rel_ds}", rel_atual_dir or ".")
            return f"{rel_alvo}{ancora}"

    # Links que saem de docs/ (ou da raiz para fora de docs/) vão para o GitHub
    if not norm_repo.startswith("docs/"):
        return _github_url(norm_repo, ancora)

    rel_docs = norm_repo[len("docs/") :]
    destino_staging = STAGING_DIR / rel_docs

    if destino_staging.is_file():
        if origem_repo == "README.md":
            return f"{rel_docs}{ancora}"
        if origem_repo == "docs/apresentacao/README.md":
            return f"{rel_docs}{ancora}"
        return alvo

    if destino_staging.is_dir():
        readme_sub = destino_staging / "README.md"
        if readme_sub.is_file():
            rel_readme = f"{rel_docs.rstrip('/')}/README.md"
            if origem_repo in {"README.md", "docs/apresentacao/README.md"}:
                return f"{rel_readme}{ancora}"
            rel_atual_dir = posixpath.dirname(origem_repo[len("docs/") :])
            return f"{posixpath.relpath(rel_readme, rel_atual_dir or '.')}{ancora}"
        return _github_url(norm_repo.rstrip("/"), ancora)

    # Arquivo filtrado (ex.: .csv, .wav, .sh) ou pasta atlas/
    return _github_url(norm_repo, ancora)


def _reescrever_fora_codigo(texto: str, origem_repo: str) -> str:
    padrao_md = re.compile(r"(!?\[[^\]]*\])\(([^)\s]+)(\s+\"[^\"]*\")?\)")
    padrao_html = re.compile(r'(\b(?:src|href)=["\'])([^"\']+)(["\'])')

    def sub_md(match: re.Match[str]) -> str:
        prefixo, url, titulo = match.group(1), match.group(2), match.group(3) or ""
        novo = _reescrever_alvo(url, origem_repo)
        return f"{prefixo}({novo}{titulo})"

    def sub_html(match: re.Match[str]) -> str:
        ini, url, fim = match.group(1), match.group(2), match.group(3)
        novo = _reescrever_alvo(url, origem_repo)
        return f"{ini}{novo}{fim}"

    partes = re.split(r"(```.*?```)", texto, flags=re.S)
    for i in range(0, len(partes), 2):
        partes[i] = padrao_md.sub(sub_md, partes[i])
        partes[i] = padrao_html.sub(sub_html, partes[i])
    return "".join(partes)


def on_page_markdown(markdown: str, page, config, files) -> str:  # noqa: ANN001
    """Ajusta links relativos de cada página sem alterar os arquivos em `docs/`."""
    src_path = page.file.src_path.replace("\\", "/")
    if src_path == "index.md":
        origem_repo = "README.md"
    elif src_path == "apresentacao.md":
        origem_repo = "docs/apresentacao/README.md"
    elif src_path in {"entregas/index.md", "ml/index.md"}:
        return markdown
    else:
        origem_repo = f"docs/{src_path}"

    return _reescrever_fora_codigo(markdown, origem_repo)
