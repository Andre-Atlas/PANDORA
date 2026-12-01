from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path


@dataclass(frozen=True)
class Config:
    url_banco: str
    duracao_sessao: timedelta
    origens_cors: tuple[str, ...]
    url_rag: str
    caminho_trilha: Path | None
    caminho_modelo: Path
    limite_auth_por_minuto: int = 10
    limite_chat_por_minuto: int = 20
    limite_preparo_por_minuto: int = 60
    pluggy_client_id: str = field(default="", repr=False)
    pluggy_client_secret: str = field(default="", repr=False)
    pluggy_url_webhook: str | None = None
    """URL pública de `POST /webhooks/pluggy`. Vazia, a API só consulta o status das conexões."""

    @classmethod
    def do_ambiente(cls) -> Config:
        url = os.environ.get("PANDORA_DB_URL")
        if not url:
            raise RuntimeError("Defina PANDORA_DB_URL (veja .env.example na raiz).")
        modelo = os.environ.get("PANDORA_MODELO_CLASSIFICADOR")
        if not modelo:
            raise RuntimeError(
                "Defina PANDORA_MODELO_CLASSIFICADOR com o arquivo gerado por `pandora-ml treinar` "
                "(a imagem Docker da API já define)."
            )
        horas = int(os.environ.get("PANDORA_SESSAO_HORAS", "168"))
        origens = os.environ.get("PANDORA_ORIGENS_CORS", "http://localhost:3000")
        trilha = os.environ.get("PANDORA_TRILHA_JSON")
        return cls(
            url,
            timedelta(hours=horas),
            tuple(o.strip() for o in origens.split(",") if o.strip()),
            os.environ.get("PANDORA_RAG_URL", "http://localhost:8010"),
            Path(trilha) if trilha else None,
            Path(modelo),
            int(os.environ.get("PANDORA_LIMITE_AUTH_POR_MINUTO", "10")),
            int(os.environ.get("PANDORA_LIMITE_CHAT_POR_MINUTO", "20")),
            int(os.environ.get("PANDORA_LIMITE_PREPARO_POR_MINUTO", "60")),
            os.environ.get("PLUGGY_CLIENT_ID", "").strip(),
            os.environ.get("PLUGGY_CLIENT_SECRET", "").strip(),
            os.environ.get("PLUGGY_WEBHOOK_URL", "").strip() or None,
        )
