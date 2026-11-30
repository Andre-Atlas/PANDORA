"""Buscas oficiais usadas pela consulta monitorada. Nenhuma usa chave nem buscador de terceiros.

Testadas em 2026-11-24:
- BCB, busca de normativos: JSON com texto completo e marcação de revogação;
- Senado, dados abertos de legislação: confirma a norma citada pelo número e a data; o texto vem do Planalto;
- candidatas locais: textos oficiais que o crawler já baixou (data/crawl) e ainda não entraram no corpus.

Ficaram de fora: gov.br (a busca exige permissão na API REST), CNJ (resultados só por JavaScript),
STJ (403), LexML (verificação anti-robô), CVM (410), dados.gov.br (exige token) e Câmara (projeto de
lei não é norma vigente).
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import quote

from pandora_rag.config import CRAWL_DIR
from pandora_rag.ingest.web import AcessoRecusado, ClienteEducado

SENADO = "https://legis.senado.leg.br/dadosabertos/legislacao/lista?tipo={tipo}&numero={numero}{ano}"
NORMA_CITADA = re.compile(r"\b(lei|decreto)(?:\s+(?:n[º°o.]*|n\.?º))?\s*(\d{1,2}\.?\d{3})(?:\s*[/,]\s*(?:de\s+)?(\d{4}))?", re.I)
PERIODOS = [(2023, 2026, "_ato2023-2026"), (2019, 2022, "_ato2019-2022"), (2015, 2018, "_ato2015-2018"),
            (2011, 2014, "_ato2011-2014"), (2007, 2010, "_ato2007-2010"), (2004, 2006, "_ato2004-2006")]
GENERICOS = {"funciona", "mudou", "muda", "define", "valores", "valor", "fazer", "faço", "pode", "posso", "deve", "devo",
             "qual", "quais", "como", "quando", "onde", "sobre", "regra", "regras", "lei", "caso", "ainda", "tudo",
             "estabelece", "diz", "vale", "existe", "precisa", "nome", "pessoa", "falha", "quero", "saber", "seria"}
TERMOS_BANCARIOS = ("cartao", "rotativo", "juros", "tarifa", "pix", "portabilidade", "consignado", "cheque", "banco",
                    "credito", "emprestimo", "financiamento", "fatura", "cet", "golpe", "fraude", "conta")


def sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


@dataclass
class Resultado:
    url: str
    titulo: str
    orgao: str
    busca: str
    formato: str | None = None  # quando já se sabe (bcb_api); senão a consulta descobre pelo conteúdo
    url_citacao: str | None = None
    data: str | None = None
    dica: dict = field(default_factory=dict)
    conteudo: bytes | None = None  # resultados locais já trazem o conteúdo


class Busca:
    nome = "busca"

    def aplica(self, pergunta: str, termos: list[str]) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def buscar(self, pergunta: str, termos: list[str], cliente: ClienteEducado, limite: int) -> list[Resultado]:  # pragma: no cover
        raise NotImplementedError


class BuscaSenado(Busca):
    """Norma citada pelo número ("Lei 14.181/2021", "Decreto nº 11.150"): confirma no Senado e lê no Planalto."""

    nome = "senado"

    def aplica(self, pergunta, termos):
        return bool(NORMA_CITADA.search(pergunta))

    def buscar(self, pergunta, termos, cliente, limite):
        saida = []
        for m in NORMA_CITADA.finditer(pergunta):
            if len(saida) >= limite:
                break
            tipo = "LEI" if m.group(1).lower() == "lei" else "DEC"
            numero = m.group(2).replace(".", "")
            ano = m.group(3)
            resp = cliente.get(SENADO.format(tipo=tipo, numero=numero, ano=f"&ano={ano}" if ano else ""))
            texto = resp.conteudo.decode("utf-8", "ignore")
            nome = re.search(r"<normaNome>([^<]+)", texto)
            assinatura = re.search(r"<dataassinatura>(\d{2})/(\d{2})/(\d{4})", texto)
            if not (nome and assinatura):
                continue
            dia, mes, ano_real = assinatura.groups()
            url = url_planalto(tipo, numero, int(ano_real))
            ementa = re.search(r"<ementa>([^<]+)", texto)
            saida.append(Resultado(url, nome.group(1), "Presidência da República", self.nome,
                                   "html", data=f"{ano_real}-{mes}-{dia}",
                                   dica={"tipo": "lei" if tipo == "LEI" else "decreto",
                                         "titulo": nome.group(1) + (f" ({ementa.group(1)[:80].rstrip('.')})" if ementa else ""),
                                         "camada_dominio": "juridico_superendividamento",
                                         "data_referencia_normativa": f"{ano_real}-{mes}-{dia}"}))
        return saida


def url_planalto(tipo: str, numero: str, ano: int) -> str:
    pasta = "lei" if tipo == "LEI" else "decreto"
    letra = "l" if tipo == "LEI" else "d"
    for ini, fim, periodo in PERIODOS:
        if ini <= ano <= fim:
            return f"https://www.planalto.gov.br/ccivil_03/{periodo}/{ano}/{pasta}/{letra}{numero}.htm"
    base = "leis" if tipo == "LEI" else "decreto"
    return f"https://www.planalto.gov.br/ccivil_03/{base}/{letra}{numero}.htm"


class BuscaBCB(Busca):
    """Busca de texto nos normativos do BCB e do CMN; revogados e cancelados nunca entram."""

    nome = "bcb"
    TIPOS = ("Resolução CMN", "Resolução BCB", "Resolução Conjunta")

    def aplica(self, pergunta, termos):
        alvo = sem_acento(" ".join(termos) + " " + pergunta)
        return any(t in alvo for t in TERMOS_BANCARIOS)

    def buscar(self, pergunta, termos, cliente, limite):
        from pandora_rag.ingest.descobrir import BCB_CITACAO, BCB_TEXTO, _limpar_html, url_busca_bcb

        saida: list[Resultado] = []
        especificos = [t for t in dict.fromkeys(termos) if sem_acento(t) not in GENERICOS and not t.isdigit()]
        tentativas = [especificos[:3], especificos[:2]] if len(especificos) > 2 else [especificos]
        linhas: list[tuple[str, dict]] = []
        for tipo in self.TIPOS:
            for ts in tentativas:  # com 3 termos a busca do BCB (E lógico) às vezes não acha nada; tenta com 2
                if not ts:
                    break
                resp = cliente.get(url_busca_bcb(tipo, date(2000, 1, 1), date.today(), 0, por_pagina=5, texto_livre=" ".join(ts)))
                achados = json.loads(resp.conteudo).get("Rows") or []
                if achados:
                    linhas += [(tipo, r) for r in achados]
                    break
        for tipo, r in linhas:
            if len(saida) >= limite:
                break
            if r.get("RevogadoOWSBOOL") == "1" or r.get("CanceladoOWSBOOL") == "1":
                continue
            numero = str(r.get("NumeroOWSNMBR", "")).split(".")[0]
            if not numero.isdigit():
                continue
            assunto = _limpar_html(r.get("AssuntoNormativoOWSMTXT", ""))
            data = (r.get("data") or "")[:10] or None
            titulo = f"{tipo} {int(numero):,}/{(data or '????')[:4]}".replace(",", ".") + f" ({assunto[:90].rstrip('.')})"
            saida.append(Resultado(
                BCB_TEXTO.format(tipo=quote(tipo), numero=numero), titulo,
                "Conselho Monetário Nacional" if "CMN" in tipo else "Banco Central do Brasil", self.nome, "bcb_api",
                url_citacao=BCB_CITACAO.format(tipo=quote(tipo), numero=numero), data=data,
                dica={"tipo": "resolucao", "titulo": titulo, "camada_dominio": "regulatorio_bancario",
                      **({"data_referencia_normativa": data} if data else {})},
            ))
        return saida


class BuscaCandidatas(Busca):
    """Textos oficiais já baixados pelo crawler (data/crawl) que ainda não estão no corpus. Não usa rede."""

    nome = "candidatas"

    def __init__(self, raiz: Path = CRAWL_DIR):
        self.raiz = raiz

    def aplica(self, pergunta, termos):
        return bool(termos)

    def buscar(self, pergunta, termos, cliente, limite):
        from pandora_rag.ingest.collect import caminho_bruto
        from pandora_rag.ingest.fontes import carregar_candidatas

        alvo = {sem_acento(t) for t in termos}
        notas = []
        for c in carregar_candidatas():
            arq = self.raiz / "text" / f"{c.id}.jsonl"
            bruto = caminho_bruto(c, self.raiz / "raw")
            if not (arq.exists() and bruto.exists()) or "quase duplicata" in " ".join(c.motivos):
                continue
            palavras = re.findall(r"\w+", sem_acento(arq.read_text(encoding="utf-8")))
            if not palavras:
                continue
            conta = sum(1 for p in palavras if p in alvo)
            cobertos = len(alvo & set(palavras))
            if cobertos >= max(1, len(alvo) // 2):
                notas.append((cobertos, conta / len(palavras), c, bruto))
        notas.sort(key=lambda x: (-x[0], -x[1]))
        return [Resultado(c.url, c.titulo, c.orgao, self.nome, c.formato, url_citacao=c.url_citacao, data=c.data_referencia_normativa,
                          dica={k: getattr(c, k) for k in ("tipo", "titulo", "camada_dominio", "modalidade_divida", "nivel_urgencia",
                                                           "data_referencia_normativa")},
                          conteudo=bruto.read_bytes())
                for _, _, c, bruto in notas[:limite]]


BUSCAS = {"senado": BuscaSenado, "bcb": BuscaBCB, "candidatas": BuscaCandidatas}


def montar_buscas(nomes: list[str]) -> list[Busca]:
    return [BUSCAS[n]() for n in nomes if n in BUSCAS]


__all__ = ["AcessoRecusado", "Busca", "BuscaBCB", "BuscaCandidatas", "BuscaSenado", "Resultado", "montar_buscas", "url_planalto"]
