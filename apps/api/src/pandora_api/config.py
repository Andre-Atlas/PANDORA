from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from pandora_api.dominio.transacao import LIMIAR_CONFIANCA_REVISAO_PADRAO, validar_limiar_confianca


@dataclass(frozen=True)
class Config:
    url_banco: str
    duracao_sessao: timedelta
    origens_cors: tuple[str, ...]
    url_rag: str
    caminho_trilha: Path | None
    caminho_modelo: Path
    token_rag: str = field(default="", repr=False)
    proxy_rag: str = ""
    limite_auth_por_minuto: int = 10
    limite_chat_por_minuto: int = 20
    limite_preparo_por_minuto: int = 60
    pluggy_client_id: str = field(default="", repr=False)
    pluggy_client_secret: str = field(default="", repr=False)
    pluggy_url_webhook: str | None = None
    """URL pública de `POST /webhooks/pluggy`. Vazia, a API só consulta o status das conexões."""
    origens_cors_regex: str | None = None
    chave_credenciais: str | None = field(default=None, repr=False)
    """Chave usada para cifrar credenciais Pluggy pessoais em repouso (`PANDORA_CHAVE_CREDENCIAIS`)."""
    limiar_confianca_revisao: float = LIMIAR_CONFIANCA_REVISAO_PADRAO
    intervalo_sincronizacao: timedelta | None = timedelta(hours=6)
    """De quanto em quanto tempo o Open Finance é buscado sozinho. `None` desliga."""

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
        origens_regex = os.environ.get("PANDORA_ORIGENS_CORS_REGEX", "").strip() or None
        if origens_regex:
            try:
                re.compile(origens_regex)
            except re.error as exc:
                raise RuntimeError(f"PANDORA_ORIGENS_CORS_REGEX inválida: {exc}") from exc
        bruto_limiar = (
            os.environ.get("PANDORA_LIMIAR_CONFIANCA_REVISAO", str(LIMIAR_CONFIANCA_REVISAO_PADRAO)).strip()
            or str(LIMIAR_CONFIANCA_REVISAO_PADRAO)
        )
        try:
            limiar_confianca_revisao = validar_limiar_confianca(float(bruto_limiar))
        except ValueError as exc:
            raise RuntimeError(
                f"PANDORA_LIMIAR_CONFIANCA_REVISAO inválida ({bruto_limiar!r}): informe número em (0.0, 1.0]."
            ) from exc
        bruto_horas = os.environ.get("PANDORA_SINCRONIZACAO_HORAS", "").strip() or "6"
        if not bruto_horas.isdigit():
            raise RuntimeError(f"PANDORA_SINCRONIZACAO_HORAS inválida ({bruto_horas!r}): informe horas inteiras ou 0.")
        horas_sincronizacao = int(bruto_horas)
        trilha = os.environ.get("PANDORA_TRILHA_JSON")
        return cls(
            url_banco=url,
            duracao_sessao=timedelta(hours=horas),
            origens_cors=tuple(o.strip() for o in origens.split(",") if o.strip()),
            url_rag=os.environ.get("PANDORA_RAG_URL", "http://localhost:8010"),
            token_rag=os.environ.get("PANDORA_RAG_TOKEN", "").strip(),
            proxy_rag=os.environ.get("PANDORA_RAG_PROXY", "").strip(),
            caminho_trilha=Path(trilha) if trilha else None,
            caminho_modelo=Path(modelo),
            limite_auth_por_minuto=int(os.environ.get("PANDORA_LIMITE_AUTH_POR_MINUTO", "10")),
            limite_chat_por_minuto=int(os.environ.get("PANDORA_LIMITE_CHAT_POR_MINUTO", "20")),
            limite_preparo_por_minuto=int(os.environ.get("PANDORA_LIMITE_PREPARO_POR_MINUTO", "60")),
            pluggy_client_id=os.environ.get("PLUGGY_CLIENT_ID", "").strip(),
            pluggy_client_secret=os.environ.get("PLUGGY_CLIENT_SECRET", "").strip(),
            pluggy_url_webhook=os.environ.get("PLUGGY_WEBHOOK_URL", "").strip() or None,
            origens_cors_regex=origens_regex,
            chave_credenciais=os.environ.get("PANDORA_CHAVE_CREDENCIAIS", "").strip() or None,
            limiar_confianca_revisao=limiar_confianca_revisao,
            intervalo_sincronizacao=timedelta(hours=horas_sincronizacao) if horas_sincronizacao else None,
        )
