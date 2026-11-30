"""Consulta monitorada: quando o corpus não cobre a pergunta, busca em páginas oficiais e responde citando.

Inspirada no Corrective RAG (CRAG): a nota do reranker do melhor trecho define a faixa de adequação.
- `alta` (nota >= τ+): só o corpus, como antes;
- `ambigua` (τ− <= nota < τ+): corpus mais trechos de páginas oficiais;
- `baixa` (nota < τ−, ou o LLM não achou sustentação): páginas oficiais.

Camadas de proteção, todas no código e nenhuma no prompt:
- só os termos da pergunta mascarada saem da máquina (`lacunas.mascarar` + `lacunas.termos`);
- só domínios de dominios.yaml, com robots.txt, ritmo, anti-robô e limite de tamanho (`ClienteEducado`);
- no máximo 2 buscas e 3 páginas por pergunta, dentro de um orçamento de tempo;
- os trechos web passam pelo mesmo reranker e pelo mesmo portão (τ−) que os do corpus;
- cada consulta é registrada (sem a pergunta original) e há limite por minuto e por dia;
- o que for citado vira candidata e rascunho de pergunta; só entra no corpus pela trava.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import yaml

from pandora_rag.config import CRAWL_DIR, DATA_DIR, REPO_ROOT, ROOT
from pandora_rag.index.registro import Registro
from pandora_rag.ingest.buscas_oficiais import Busca, Resultado, montar_buscas
from pandora_rag.ingest.lacunas import mascarar, termos
from pandora_rag.ingest.web import AcessoRecusado, ClienteEducado, canonica, dominio_de, formato_do_conteudo
from pandora_rag.retrieve.hybrid import Hit

logger = logging.getLogger("pandora.consulta_web")
BUSCAS_PATH = ROOT / "buscas.yaml"
REGISTRO_PATH = DATA_DIR / "consultas_web.jsonl"
CACHE_DIR = DATA_DIR / "web_cache"
AMPLIACAO_PATH = REPO_ROOT / "evals" / "golden" / "ampliacao.v1.jsonl"
FORMATOS = {"html": "html", "pdf": "pdf", "json": "bcb_api"}
PRE_FILTRO = 40  # trechos por consulta que chegam ao embedding e ao reranker


def faixa(hits: list[Hit], tau_baixo: float | None, tau_alto: float | None) -> str:
    """Faixa de adequação pela nota do reranker do melhor trecho do corpus."""
    if not hits or hits[0].score_rerank is None or tau_baixo is None:
        return "baixa" if not hits else "alta"  # sem reranker não há como medir: mantém o comportamento antigo
    nota = hits[0].score_rerank
    if nota < tau_baixo:
        return "baixa"
    if tau_alto is not None and nota < tau_alto:
        return "ambigua"
    return "alta"


@dataclass
class Config:
    ligada: bool = False
    buscas: list[str] = field(default_factory=lambda: ["senado", "bcb", "candidatas"])
    max_buscas: int = 2
    max_paginas: int = 3
    orcamento_s: float = 8.0
    por_minuto: int = 10
    por_dia: int = 300
    cache_horas: int = 24

    @classmethod
    def carregar(cls, caminho: Path = BUSCAS_PATH, env: dict | None = None) -> "Config":
        import os

        env = os.environ if env is None else env
        dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
        c = cls(**{k: v for k, v in (dados or {}).items() if k in cls.__dataclass_fields__})
        c.ligada = env.get("PANDORA_CONSULTA_WEB") == "1"
        return c


@dataclass
class Consulta:
    faixa: str
    termos: list[str] = field(default_factory=list)
    buscas: list[str] = field(default_factory=list)
    lidas: list[str] = field(default_factory=list)
    hits: list[Hit] = field(default_factory=list)
    motivo: str = ""
    latencia_s: float = 0.0
    paginas: dict[str, tuple[Resultado, bytes, str, list[dict]]] = field(default_factory=dict)  # url -> dados


class Limite:
    def __init__(self, por_minuto: int, por_dia: int, relogio=time.monotonic):
        self.por_minuto, self.por_dia, self.relogio = por_minuto, por_dia, relogio
        self.minuto: deque[float] = deque()
        self.dia, self.n_dia = date.today(), 0
        self._trava = threading.Lock()

    def tentar(self) -> bool:
        with self._trava:
            agora = self.relogio()
            while self.minuto and agora - self.minuto[0] > 60:
                self.minuto.popleft()
            if self.dia != date.today():
                self.dia, self.n_dia = date.today(), 0
            if len(self.minuto) >= self.por_minuto or self.n_dia >= self.por_dia:
                return False
            self.minuto.append(agora)
            self.n_dia += 1
            return True


class ConsultaMonitorada:
    def __init__(self, config: Config, cliente: ClienteEducado | None = None, buscas: list[Busca] | None = None,
                 registro: Path = REGISTRO_PATH, cache: Path = CACHE_DIR, relogio=time.monotonic):
        self.config = config
        self.cliente = cliente or ClienteEducado(intervalo=0.5, tentativas=1)
        self.buscas = buscas if buscas is not None else montar_buscas(config.buscas)
        self.registro, self.cache, self.relogio = registro, cache, relogio
        self.limite = Limite(config.por_minuto, config.por_dia, relogio)
        self.falhas: dict[str, int] = {}  # busca -> falhas seguidas; 3 seguidas desligam a busca até reiniciar
        self._trava = threading.Lock()
        self.contagem = {"dia": date.today().isoformat(), "consultas": 0, "respondidas": 0}

    # --- estado para /saude -------------------------------------------------------------------
    def saude(self) -> dict:
        if self.contagem["dia"] != date.today().isoformat():
            self.contagem = {"dia": date.today().isoformat(), "consultas": 0, "respondidas": 0}
        return {**self.contagem, "buscas_desligadas": sorted(b for b, n in self.falhas.items() if n >= 3)}

    # --- busca e leitura -------------------------------------------------------------------------
    def _baixar(self, url: str) -> tuple[bytes, str]:
        chave = hashlib.sha256(canonica(url).encode()).hexdigest()[:24]
        arq, meta = self.cache / f"{chave}.bin", self.cache / f"{chave}.json"
        if arq.exists() and meta.exists():
            m = json.loads(meta.read_text())
            if datetime.fromisoformat(m["em"]) > datetime.now(timezone.utc) - timedelta(hours=self.config.cache_horas):
                return arq.read_bytes(), m["tipo"]
        resp = self.cliente.get(url)
        self.cache.mkdir(parents=True, exist_ok=True)
        arq.write_bytes(resp.conteudo)
        meta.write_text(json.dumps({"url": url, "tipo": resp.tipo, "em": datetime.now(timezone.utc).isoformat()}))
        return resp.conteudo, resp.tipo

    def consultar(self, pergunta: str, faixa_atual: str, retriever, tau_baixo: float | None, k: int = 3) -> Consulta:
        """Busca páginas oficiais, extrai trechos e devolve os que passam no portão, já ranqueados."""
        from pandora_rag.ingest.extract import blocos_de

        t0 = self.relogio()
        mascarada = mascarar(pergunta)
        c = Consulta(faixa_atual, termos=termos(mascarada)[:8])
        if not self.config.ligada:
            c.motivo = "consulta web desligada"
            return c
        if not c.termos:
            c.motivo = "sem termos para buscar"
            return c
        if not self.limite.tentar():
            c.motivo = "limite de consultas atingido"
            return self._fechar(c, t0)
        resultados: list[Resultado] = []
        for b in self.buscas:
            if len(c.buscas) >= self.config.max_buscas or self.relogio() - t0 > self.config.orcamento_s:
                break
            if self.falhas.get(b.nome, 0) >= 3 or not b.aplica(mascarada, c.termos):
                continue
            c.buscas.append(b.nome)
            try:
                achados = b.buscar(mascarada, c.termos, self.cliente, self.config.max_paginas)
                self.falhas[b.nome] = 0
            except (AcessoRecusado, httpx.HTTPError, ValueError, KeyError) as erro:
                self.falhas[b.nome] = self.falhas.get(b.nome, 0) + 1
                logger.warning("busca %s falhou: %s", b.nome, erro)
                continue
            resultados += achados
        vistos: set[str] = set()
        for r in resultados:
            if len(c.paginas) >= self.config.max_paginas or self.relogio() - t0 > self.config.orcamento_s:
                break
            u = canonica(r.url)
            if u in vistos:
                continue
            vistos.add(u)
            try:
                if r.conteudo is not None:
                    conteudo, tipo = r.conteudo, {"pdf": "application/pdf", "bcb_api": "application/json"}.get(r.formato or "", "text/html")
                else:
                    if dominio_de(r.url, self.cliente.dominios) is None:
                        continue
                    conteudo, tipo = self._baixar(r.url)
                formato = r.formato if r.formato == "bcb_api" else FORMATOS.get(formato_do_conteudo(conteudo, tipo) or "")
                if not formato:
                    continue
                blocos = blocos_de(formato, conteudo)
            except (AcessoRecusado, httpx.HTTPError, ValueError, KeyError, IndexError, RuntimeError) as erro:
                logger.warning("página %s não lida: %s", r.url, erro)
                continue
            if blocos:
                c.lidas.append(r.url)
                c.paginas[r.url] = (r, conteudo, formato, blocos)
        c.hits = self._ranquear(pergunta, c, retriever, tau_baixo, k)
        c.motivo = "ok" if c.hits else ("nenhum trecho passou no portão" if c.lidas else "nenhuma página lida")
        return self._fechar(c, t0)

    def _ranquear(self, pergunta: str, c: Consulta, retriever, tau_baixo: float | None, k: int) -> list[Hit]:
        import numpy as np

        regs = []
        hoje = date.today().isoformat()
        for url, (r, _, formato, blocos) in c.paginas.items():
            regs += registros_da_pagina(r, formato, blocos, hoje)
        if not regs:
            return []
        # PDFs longos têm centenas de trechos: só os que mais contêm os termos seguem para o embedding
        from pandora_rag.ingest.buscas_oficiais import sem_acento

        alvo = {sem_acento(t) for t in c.termos}
        regs.sort(key=lambda x: -len(alvo & set(sem_acento(x.texto).split())))
        regs = regs[:PRE_FILTRO]
        emb = retriever.embedder
        consulta = emb.consultas([pergunta])[0]
        vetores = emb.passagens([x.texto_indexado(True) for x in regs])
        notas_vet = vetores @ consulta
        ordem = np.argsort(-notas_vet)[: max(k * 4, 12)]
        candidatos = [regs[i] for i in ordem]
        if retriever.reranker is None:
            return [Hit(x, float(notas_vet[i]), float(notas_vet[i])) for x, i in zip(candidatos[:k], ordem[:k])]
        notas = retriever.reranker.pontuar(pergunta, [x.texto_indexado(True) for x in candidatos])
        hits = []
        for x, n in sorted(zip(candidatos, notas), key=lambda p: -p[1]):
            if tau_baixo is not None and n < tau_baixo:
                continue
            h = Hit(x, float(n))
            h.score_rerank = float(n)
            hits.append(h)
        return hits[:k]

    def _fechar(self, c: Consulta, t0: float) -> Consulta:
        c.latencia_s = round(self.relogio() - t0, 2)
        with self._trava:
            self.contagem["consultas"] += 1
        return c

    # --- monitoramento e caminho até o corpus ---------------------------------------------------
    def registrar(self, c: Consulta, respondeu: bool, citadas: list[str], nota_corpus: float | None) -> None:
        """Uma linha por consulta, sem a pergunta original nem o contexto."""
        linha = {"em": date.today().isoformat(), "faixa": c.faixa, "nota_corpus": None if nota_corpus is None else round(nota_corpus, 4),
                 "termos": c.termos, "buscas": c.buscas, "lidas": c.lidas, "citadas": citadas, "respondeu": respondeu,
                 "motivo": c.motivo, "latencia_s": c.latencia_s}
        with self._trava:
            if respondeu and citadas:
                self.contagem["respondidas"] += 1
            self.registro.parent.mkdir(parents=True, exist_ok=True)
            with self.registro.open("a", encoding="utf-8") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")

    def encaminhar(self, pergunta: str, c: Consulta, citados: list[Registro], ampliacao: Path = AMPLIACAO_PATH) -> list[str]:
        """Páginas citadas viram candidatas (para a trava) e a pergunta mascarada vira rascunho de ampliação."""
        from pandora_rag.ingest.descobrir import QuaseDuplicatas, guardar, montar_candidata
        from pandora_rag.ingest.fontes import carregar_candidatas, carregar_fontes, salvar_candidatas

        urls_citadas = {x.link for x in citados}
        with self._trava:
            fontes, cands = carregar_fontes(), carregar_candidatas()
            conhecidas = {canonica(f.url) for f in fontes} | {canonica(f.link) for f in fontes} | {canonica(x.url) for x in cands}
            ids = {f.id for f in fontes} | {x.id for x in cands}
            quase = QuaseDuplicatas.do_corpus([DATA_DIR / "text"])
            novas, ids_novas = [], {}
            for url, (r, conteudo, formato, blocos) in c.paginas.items():
                if not ({r.url, r.url_citacao} & urls_citadas):
                    continue
                if canonica(r.url) in conhecidas:
                    existente = next((x.id for x in cands if canonica(x.url) == canonica(r.url)), None)
                    ids_novas.update({r.url: existente, r.url_citacao or r.url: existente})
                    continue
                if quase.contido_em(blocos)[0]:
                    continue
                d = dominio_de(r.url, self.cliente.dominios)
                dica = {**r.dica, **({"url_citacao": r.url_citacao} if r.url_citacao else {})}
                cand = montar_candidata(r.url, "json" if formato == "bcb_api" else formato, conteudo, blocos, dica,
                                        d.orgao if d else r.orgao, ids, origem="web")
                if cand is None:
                    continue
                cand.motivos.append(f"citada numa resposta da consulta monitorada ({', '.join(c.buscas)})")
                guardar(cand, conteudo, blocos, CRAWL_DIR)
                novas.append(cand)
                ids_novas.update({r.url: cand.id, r.url_citacao or r.url: cand.id})
            if novas:
                salvar_candidatas(cands + novas)
            self._rascunho_ampliacao(pergunta, citados, ids_novas, ampliacao)
        return [x.id for x in novas]

    @staticmethod
    def _rascunho_ampliacao(pergunta: str, citados: list[Registro], ids: dict, caminho: Path) -> None:
        itens = [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines() if x.strip()] if caminho.exists() else []
        mascarada = mascarar(pergunta)
        if any(x["pergunta"] == mascarada for x in itens):
            return
        reg = next((x for x in citados if ids.get(x.link)), None)
        fonte_nova = ids.get(reg.link) if reg else None
        if not (reg and fonte_nova):
            return
        frases = [f.strip() for f in reg.texto.replace("\n", " ").split(". ") if len(f.strip()) > 20]
        trecho = (". ".join(frases[:2]) if frases else reg.texto[:300]).strip()
        itens.append({
            "id": f"a-{len(itens) + 1:03d}", "tipo": "normativa", "tema": "ampliacao", "persona": None,
            "pergunta": mascarada, "resposta_referencia": None,
            "trechos_ouro": [{"fonte_id": fonte_nova, "chunk_origem": None, "texto": trecho}],
            "norma": reg.norma, "artigo": reg.artigo, "link": reg.link, "deve_abster": False,
            "autor": "consulta-web", "revisor": None, "status_revisao": "pendente", "fonte_nova": fonte_nova,
        })
        caminho.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in itens), encoding="utf-8")


def registros_da_pagina(r: Resultado, formato: str, blocos: list[dict], hoje: str) -> list[Registro]:
    """Trechos de uma página oficial lida agora, com os mesmos cortes do corpus."""
    from pandora_rag.ingest.chunk import dividir
    from pandora_rag.ingest.descobrir import data_de, slug, tipo_de
    from pandora_rag.ingest.fontes import CAMADAS, TIPOS, Fonte

    tipo = r.dica.get("tipo") or tipo_de(r.url, r.titulo)
    data = r.dica.get("data_referencia_normativa") or r.data or data_de(r.titulo, blocos, r.url)[0] or hoje
    fonte = Fonte(
        id=f"web-{slug(r.titulo, 40)}", titulo=r.titulo, orgao=r.orgao, tipo=tipo if tipo in TIPOS else "estudo",
        formato=formato if formato in ("html", "pdf", "bcb_api") else "html", url=r.url, url_citacao=r.url_citacao,
        camada_dominio=r.dica.get("camada_dominio") if r.dica.get("camada_dominio") in CAMADAS else "juridico_superendividamento",
        data_referencia_normativa=data[:10],
    )
    saida = []
    for ch in dividir(fonte, blocos):
        saida.append(Registro(
            id=f"{fonte.id}#{ch.id.split('#', 1)[-1]}", fonte_id=fonte.id, titulo=fonte.titulo, orgao=fonte.orgao, tipo=fonte.tipo,
            norma=fonte.titulo, artigo=ch.artigo, secao=ch.secao, pagina=ch.pagina, ordem=ch.ordem, texto=ch.texto, hash=ch.hash,
            link=fonte.link, data_coleta=hoje, data_referencia_normativa=fonte.data_referencia_normativa,
            camada_dominio=fonte.camada_dominio, origem="web", consultado_em=hoje,
        ))
    return saida
