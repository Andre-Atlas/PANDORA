"""Geração fundamentada: prompt com fontes numeradas, citação obrigatória e abstenção."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from pandora_rag.generate.gateway import Gateway
from pandora_rag.retrieve.hybrid import Hit

SEM_RESPOSTA = "NAO_SUSTENTADO"
MENSAGEM_ABSTENCAO = (
    "Não encontrei isso nas fontes oficiais que tenho, então não vou arriscar uma resposta. "
    "Para esse caso, procure o Procon, a Defensoria Pública ou o canal de atendimento do Banco Central."
)

SISTEMA = f"""Você é o PANDORA, assistente de educação financeira para pessoas endividadas no Brasil.
Responda somente com base nas FONTES numeradas fornecidas. Regras:
1. Cada afirmação sobre lei, prazo, valor, percentual ou direito termina com a citação da fonte, no formato [1] ou [2][3].
2. Não use conhecimento externo e não invente artigo, prazo ou número. Se as fontes não sustentam a resposta, ou se a pergunta toma como certo algo (lei, artigo, súmula, proibição, obrigação ou garantia) que as fontes não confirmam, responda apenas: {SEM_RESPOSTA}
3. Se uma fonte traz AVISO DE VIGÊNCIA, repita o aviso numa frase que termina com a citação dessa fonte.
4. Não recomende compra ou venda de ativos específicos nem preveja retorno.
5. Comece pela resposta. Use no máximo 4 frases curtas, em até 90 palavras, em português e sem jargão.
6. Pessoas citadas nas FONTES (casos, exemplos, depoimentos) não são quem pergunta. Fale com a pessoa por "você" e nunca a chame pelo nome de alguém das fontes."""

RE_CITACAO = re.compile(r"\[(\d+)\]")
AVISO_WEB = ("Parte desta resposta vem de página oficial consultada agora ({fontes}) e ainda não foi verificada "
             "pela curadoria do PANDORA. Confira no link antes de agir.")


@dataclass
class Citacao:
    n: int
    norma: str
    artigo: str | None
    link: str
    trecho: str
    pagina: int | None = None
    ressalva: str | None = None
    origem: str = "corpus"  # "web": página oficial lida agora pela consulta monitorada
    consultado_em: str | None = None
    data_coleta: str | None = None


@dataclass
class Resposta:
    texto: str
    abstencao: bool
    citacoes: list[Citacao] = field(default_factory=list)
    hits: list[Hit] = field(default_factory=list)
    modelo: str = ""
    custo_usd: float = 0.0
    latencia_s: float = 0.0
    citacao_valida: bool = False

    @property
    def origem_resposta(self) -> str:
        origens = {c.origem for c in self.citacoes}
        if "web" in origens:
            return "misto" if "corpus" in origens else "web"
        return "corpus"

    @property
    def aviso(self) -> str | None:
        web = [c for c in self.citacoes if c.origem == "web"]
        if not web:
            return None
        from urllib.parse import urlsplit

        hosts = sorted({(urlsplit(c.link).hostname or "").removeprefix("www.") for c in web})
        return AVISO_WEB.format(fontes=", ".join(hosts))


def montar_prompt(pergunta: str, hits: list[Hit]) -> str:
    blocos = []
    for n, h in enumerate(hits, start=1):
        r = h.registro
        cab = f"[{n}] {r.norma}" + (f", {r.artigo}" if r.artigo else "") + (f" (p. {r.pagina})" if r.pagina else "")
        if getattr(r, "origem", "corpus") == "web":
            cab += " (página oficial consultada agora)"
        aviso = f"\nAVISO DE VIGÊNCIA: {r.ressalva}" if r.ressalva else ""
        blocos.append(f"{cab}{aviso}\n{r.texto}")
    return "FONTES:\n\n" + "\n\n".join(blocos) + f"\n\nPERGUNTA: {pergunta}"


def citacoes_validas(texto: str, n_fontes: int) -> list[int]:
    """Números citados que existem nas fontes fornecidas, sem repetir."""
    vistos: list[int] = []
    for m in RE_CITACAO.finditer(texto):
        n = int(m.group(1))
        if 1 <= n <= n_fontes and n not in vistos:
            vistos.append(n)
    return vistos


def montar_citacoes(hits: list[Hit], numeros: list[int]) -> list[Citacao]:
    saida = []
    for n in numeros:
        r = hits[n - 1].registro
        saida.append(Citacao(n, r.norma, r.artigo, r.link, r.texto[:400], r.pagina, r.ressalva,
                             getattr(r, "origem", "corpus"), getattr(r, "consultado_em", None),
                             getattr(r, "data_coleta", None)))
    return saida


def preparar(gateway: Gateway, modelo: str, pergunta: str, hits: list[Hit], so_se_carregado: bool = False) -> None:
    """Lê as instruções e as fontes antes da pergunta ficar pronta. A pergunta vem no fim do prompt, então
    a resposta que usar as mesmas fontes não precisa relê-las."""
    aquecer = getattr(gateway, "aquecer", None)
    if aquecer is not None:
        aquecer(modelo, SISTEMA, montar_prompt(pergunta, hits), so_se_carregado=so_se_carregado)


def responder(gateway: Gateway, modelo: str, pergunta: str, hits: list[Hit], max_tokens: int = 700,
              limiar_abstencao: float | None = None, pontuar=None) -> Resposta:
    """Com `pontuar` (o reranker), cada frase com `[n]` é conferida contra o trecho `n` e sai se não tiver apoio
    (`generate/checagem.py`). Se nenhuma frase com fonte sobra, a resposta vira abstenção."""
    if not hits:
        return Resposta(MENSAGEM_ABSTENCAO, True)
    if limiar_abstencao is not None and hits[0].score_rerank is not None and hits[0].score_rerank < limiar_abstencao:
        return Resposta(MENSAGEM_ABSTENCAO, True, [], hits, "portao", 0.0, 0.0)  # recuperação fraca: o LLM nem é chamado
    from pandora_rag.generate import fluxo

    ouvinte = fluxo.atual()
    extra = {}
    if ouvinte is not None:
        ouvinte.inicio()
        extra = {"ao_parte": ouvinte.parte}
    c = gateway.gerar(modelo, SISTEMA, montar_prompt(pergunta, hits), max_tokens=max_tokens, **extra)
    texto = c.texto.strip()
    abst = SEM_RESPOSTA in texto
    if abst:
        return Resposta(MENSAGEM_ABSTENCAO, True, [], hits, c.modelo, c.custo_usd, c.latencia_s)
    if pontuar is not None and citacoes_validas(texto, len(hits)):
        from pandora_rag.generate.checagem import conferir
        from pandora_rag.rastreio import trecho

        with trecho("checagem_citacoes", "CHAIN") as span:
            checada = conferir(texto, [h.registro.texto for h in hits], pontuar)
            span.set_outputs({"retiradas": checada.retiradas, "notas": checada.notas})
        texto = checada.texto
        if not citacoes_validas(texto, len(hits)):
            return Resposta(MENSAGEM_ABSTENCAO, True, [], hits, c.modelo, c.custo_usd, c.latencia_s)
    numeros = citacoes_validas(texto, len(hits))
    return Resposta(
        texto, False, montar_citacoes(hits, numeros), hits, c.modelo, c.custo_usd, c.latencia_s, citacao_valida=bool(numeros)
    )
