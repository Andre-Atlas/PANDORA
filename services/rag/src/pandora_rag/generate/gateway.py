"""LLM Gateway: interface única para modelos locais (Ollama) e da Anthropic.

- máscara de PII antes de qualquer chamada externa;
- custo acumulado com teto de orçamento;
- cada chamada registrada em JSONL (latência, tokens, custo).
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
import yaml

from pandora_rag.config import OLLAMA_URL, ROOT
from pandora_rag.generate.pii import mascarar
from pandora_rag.rastreio import trecho


# Trocar o tamanho do contexto recarrega o modelo, e o padrão do Ollama o descarrega após 5 minutos parado.
# Só o modelo de texto fica na memória: o visual é carregado sob demanda e sai logo depois (perceiver e
# ingestao_adapter usam config.MANTER_VISUAL), para os dois não disputarem a RAM com o embedder e o reranker.
NUM_CTX = 8192
MANTER_CARREGADO = "2h"


class OrcamentoExcedido(RuntimeError):
    pass


class LLMExternoBloqueado(RuntimeError):
    """O sistema não chama LLM de terceiros; só avaliações antigas, com permissão explícita."""


def externo_permitido() -> bool:
    import os

    return os.environ.get("PANDORA_PERMITIR_LLM_EXTERNO") == "1"


@dataclass
class Completude:
    texto: str
    modelo: str
    tokens_in: int
    tokens_out: int
    custo_usd: float
    latencia_s: float
    pii_mascarada: dict


def carregar_modelos(caminho: Path = ROOT / "modelos.yaml") -> dict:
    return yaml.safe_load(caminho.read_text(encoding="utf-8"))


class Gateway:
    def __init__(self, config: dict | None = None, log: Path | None = None, orcamento_usd: float | None = None):
        self.config = config or carregar_modelos()
        self.orcamento = orcamento_usd if orcamento_usd is not None else self.config.get("orcamento_usd", 30.0)
        self.gasto = 0.0
        self.log = log
        self._anthropic = None

    def _cliente_anthropic(self):
        if self._anthropic is None:
            import anthropic

            self._anthropic = anthropic.Anthropic(max_retries=3, timeout=120)
        return self._anthropic

    def gerar(self, chave: str, sistema: str, usuario: str, max_tokens: int = 1024, json_modo: bool = False,
              ao_parte: Callable[[str], None] | None = None) -> Completude:
        """Com `ao_parte`, o modelo local responde em fluxo e cada pedaço do texto é entregue assim que sai."""
        m = self.config["modelos"][chave]
        mascarada: dict = {}
        if m.get("externo") and not externo_permitido():
            raise LLMExternoBloqueado(
                f"o modelo '{chave}' é externo ({m['provedor']}); o PANDORA usa só modelos locais. "
                "Para reproduzir uma avaliação antiga, defina PANDORA_PERMITIR_LLM_EXTERNO=1."
            )
        if m.get("externo"):
            sistema, c1 = mascarar(sistema)
            usuario, c2 = mascarar(usuario)
            mascarada = {k: c1.get(k, 0) + c2.get(k, 0) for k in {*c1, *c2}}
            if self.gasto >= self.orcamento:
                raise OrcamentoExcedido(f"orçamento de US$ {self.orcamento:.2f} atingido (gasto US$ {self.gasto:.2f})")
        t0 = time.perf_counter()
        with trecho("llm", "LLM", modelo=m["id"], usuario=usuario) as span:
            if m["provedor"] == "ollama" and ao_parte is not None:
                texto, tin, tout, primeira = self._ollama_fluxo(m, sistema, usuario, max_tokens, ao_parte)
                span.set_attribute("primeira_parte_s", primeira)
            elif m["provedor"] == "ollama":
                texto, tin, tout = self._ollama(m, sistema, usuario, max_tokens, json_modo)
            else:
                texto, tin, tout = self._anthropic_chamar(m, sistema, usuario, max_tokens)
            span.set_outputs(texto)
            span.set_attributes({"tokens_in": tin, "tokens_out": tout})
        latencia = time.perf_counter() - t0
        custo = (tin * m.get("usd_in", 0) + tout * m.get("usd_out", 0)) / 1_000_000
        self.gasto += custo
        r = Completude(texto, m["id"], tin, tout, custo, latencia, mascarada)
        if self.log:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with self.log.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"chave": chave, **{k: v for k, v in r.__dict__.items() if k != "texto"}}, ensure_ascii=False) + "\n")
        return r

    def aquecer(self, chave: str, sistema: str, usuario: str, so_se_carregado: bool = False) -> bool:
        """Deixa o modelo local carregado e com o começo do prompt já lido, sem produzir resposta.

        A chamada seguinte que começar igual reaproveita a leitura. Modelo externo não é aquecido.
        Com `so_se_carregado`, nunca carrega: carregar este modelo pode expulsar da memória o que lê imagens,
        e a próxima imagem passaria a esperar a volta dele.
        """
        m = self.config["modelos"][chave]
        if m["provedor"] != "ollama" or (so_se_carregado and not self._carregado(m["id"])):
            return False
        self._ollama(m, sistema, usuario, max_tokens=1)
        return True

    def _carregado(self, modelo: str) -> bool:
        """Na dúvida, falso: o adiantamento é dispensável."""
        try:
            resposta = httpx.get(f"{OLLAMA_URL}/api/ps", timeout=2)
            resposta.raise_for_status()
            return any(x.get("name") == modelo for x in resposta.json().get("models", []))
        except (httpx.HTTPError, ValueError):
            return False

    @staticmethod
    def _corpo_ollama(m: dict, sistema: str, usuario: str, max_tokens: int, json_modo: bool, fluxo: bool) -> dict:
        return {
            "model": m["id"], "stream": fluxo, **({"format": "json"} if json_modo else {}),
            "keep_alive": MANTER_CARREGADO,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            "options": {"temperature": 0, "seed": 7, "num_ctx": NUM_CTX, "num_predict": max_tokens},
        }

    def _ollama(self, m: dict, sistema: str, usuario: str, max_tokens: int, json_modo: bool = False) -> tuple[str, int, int]:
        resp = httpx.post(f"{OLLAMA_URL}/api/chat", json=self._corpo_ollama(m, sistema, usuario, max_tokens, json_modo, False),
                          timeout=600)
        resp.raise_for_status()
        d = resp.json()
        return d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0)

    def _ollama_fluxo(self, m: dict, sistema: str, usuario: str, max_tokens: int,
                      ao_parte: Callable[[str], None]) -> tuple[str, int, int, float | None]:
        """O mesmo pedido com `stream: true`: o Ollama manda uma linha JSON por pedaço e a última traz as contagens."""
        t0 = time.perf_counter()
        partes: list[str] = []
        primeira: float | None = None
        tin = tout = 0
        corpo = self._corpo_ollama(m, sistema, usuario, max_tokens, False, True)
        with httpx.stream("POST", f"{OLLAMA_URL}/api/chat", json=corpo, timeout=600) as resp:
            resp.raise_for_status()
            for linha in resp.iter_lines():
                if not linha.strip():
                    continue
                d = json.loads(linha)
                pedaco = (d.get("message") or {}).get("content") or ""
                if pedaco:
                    if primeira is None:
                        primeira = round(time.perf_counter() - t0, 3)
                    partes.append(pedaco)
                    ao_parte(pedaco)
                if d.get("done"):
                    tin, tout = d.get("prompt_eval_count", 0), d.get("eval_count", 0)
        return "".join(partes), tin, tout, primeira

    def _anthropic_chamar(self, m: dict, sistema: str, usuario: str, max_tokens: int) -> tuple[str, int, int]:
        # Sem temperature: Sonnet 5.5 e Haiku 5.5 rejeitam valores fora do padrão.
        r = self._cliente_anthropic().messages.create(
            model=m["id"], max_tokens=max_tokens, system=sistema,
            messages=[{"role": "user", "content": usuario}],
            output_config={"effort": m.get("effort", "low")},
        )
        texto = "".join(b.text for b in r.content if b.type == "text")
        return texto, r.usage.input_tokens, r.usage.output_tokens
