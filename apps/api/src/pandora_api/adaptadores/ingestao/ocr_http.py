"""PDF escaneado, print ou foto: o serviço do RAG lê com o modelo visual local, em quarentena (RNF05)."""

from __future__ import annotations

import base64
from datetime import datetime

import httpx

from pandora_api.adaptadores.http.monitoramento import ligar_repasse
from pandora_api.adaptadores.ingestao.conversao import avisos_de_conferencia
from pandora_api.dominio.erros import ArquivoIlegivel, OcrIndisponivel
from pandora_api.dominio.transacao import FormaPagamento, Parcela, TransacaoLida
from pandora_api.portas.ingestao import LeituraExtrato

# O modelo visual local leva de 30 s a 2 min por página, e o serviço lê até 10 páginas.
TEMPO_MAXIMO = httpx.Timeout(1200.0, connect=3.0)


class OcrHttp:
    def __init__(self, url: str, cliente: httpx.Client | None = None) -> None:
        self._cliente = ligar_repasse(cliente or httpx.Client(base_url=url, timeout=TEMPO_MAXIMO))

    def ler(self, conteudo: bytes) -> LeituraExtrato:
        corpo = {"conteudo_base64": base64.b64encode(conteudo).decode("ascii")}
        try:
            r = self._cliente.post("/ocr/extrato", json=corpo)
        except httpx.HTTPError as exc:
            raise OcrIndisponivel(f"sem resposta do serviço ({type(exc).__name__})") from exc
        if r.status_code == 422:
            raise ArquivoIlegivel("Não encontramos lançamentos legíveis na imagem. Envie o OFX ou CSV do banco.")
        if r.status_code != 200:
            raise OcrIndisponivel(f"o serviço respondeu {r.status_code}")
        try:
            d = r.json()
            return LeituraExtrato(
                tuple(_lida(t) for t in d["transacoes"]),
                avisos_de_conferencia(d["avisos"], d["reconciliado"], int(d["divergencia_centavos"]), True),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise OcrIndisponivel("resposta inesperada do serviço") from exc


def _lida(d: dict) -> TransacaoLida:
    parcela = d.get("parcela")
    return TransacaoLida(
        conta_id=str(d["conta_id"]),
        data_hora=datetime.fromisoformat(d["data_hora"]),
        valor_centavos=int(d["valor_centavos"]),
        forma_pagamento=FormaPagamento(d["forma_pagamento"]),
        descricao_mascarada=str(d["descricao_mascarada"])[:200],
        parcela=Parcela(int(parcela["numero"]), int(parcela["total"])) if parcela else None,
        descricao_original=str(d.get("descricao_original") or "")[:200],
    )
