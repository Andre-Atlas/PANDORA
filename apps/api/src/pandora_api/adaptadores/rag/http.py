"""Fala com o serviço do RAG (services/rag, `pandora-rag servir`) por HTTP."""

from __future__ import annotations

import base64
import json
import logging
from collections.abc import Callable

import httpx
from pydantic import ValidationError

from pandora_api.adaptadores.dados.trilha_json import licao_de_dados
from pandora_api.adaptadores.http.monitoramento import ligar_repasse, registrar_evento
from pandora_api.adaptadores.rag.contexto import contexto_para_o_rag
from pandora_api.dominio.citacao import Citacao
from pandora_api.dominio.conversa import Anexo, BoletoConferido, PixConferido, Verificacao
from pandora_api.dominio.erros import AssistenteIndisponivel, RespostaInvalida
from pandora_api.dominio.trilha import Licao, Tema
from pandora_api.portas.assistente import PedidoDeConversa, RespostaElpis

# O modelo local leva de 8 a 15 s; o teto cobre uma pergunta lenta sem deixar o front pendurado.
TEMPO_MAXIMO = httpx.Timeout(60.0, connect=3.0)
# A conversa ainda pode ler imagem (modelo de visão) ou áudio antes de responder.
TEMPO_MAXIMO_DA_CONVERSA = httpx.Timeout(120.0, connect=3.0)
# Uma lição nova é explicação e perguntas: duas gerações seguidas no modelo local.
TEMPO_MAXIMO_DA_LICAO = httpx.Timeout(240.0, connect=3.0)
# Só para saber se o RAG está no ar antes de esperar por uma resposta longa.
TEMPO_MAXIMO_DA_SONDA = httpx.Timeout(4.0, connect=2.0)
# O RAG aceita o adiantamento e trabalha depois de responder: não há por que esperar.
TEMPO_MAXIMO_DO_PREPARO = httpx.Timeout(2.0, connect=1.0)


class AssistenteHttp:
    def __init__(
        self, url: str, cliente: httpx.Client | None = None, k: int = 3, token: str = "", proxy: str = ""
    ) -> None:
        cabecalhos = {"Authorization": f"Bearer {token}"} if token else {}
        self._cliente = ligar_repasse(
            cliente or httpx.Client(base_url=url, timeout=TEMPO_MAXIMO, headers=cabecalhos, proxy=proxy or None)
        )
        self._k = k

    def vivo(self) -> bool:
        try:
            return self._cliente.get("/saude", timeout=TEMPO_MAXIMO_DA_SONDA).status_code == 200
        except httpx.HTTPError:
            return False

    def responder(self, pergunta: str, contexto: str | None = None) -> RespostaElpis:
        corpo: dict = {"pergunta": pergunta, "k": self._k}
        if contexto:
            corpo["contexto"] = contexto
        d = self._pedir("/responder", corpo, TEMPO_MAXIMO)
        try:
            return _resposta(d)
        except (ValueError, KeyError, TypeError) as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc

    def conversar(self, pedido: PedidoDeConversa) -> RespostaElpis:
        d = self._pedir("/agente", pedido_para_o_rag(pedido, self._k), TEMPO_MAXIMO_DA_CONVERSA)
        return self._da_conversa(d)

    def conversar_em_fluxo(self, pedido: PedidoDeConversa, ao_parcial: Callable[[str, str], None]) -> RespostaElpis:
        """A mesma conversa pelo `/agente/fluxo` (SSE): cada pedaço do rascunho chega a `ao_parcial("parcial", texto)`
        e `ao_parcial("reinicio", "")` manda apagá-lo. Devolve a resposta final, que substitui o rascunho.
        Um RAG antigo, sem o fluxo, responde 404: aí a conversa segue pelo `/agente`, sem rascunho."""
        corpo = pedido_para_o_rag(pedido, self._k)
        final: dict | None = None
        try:
            with self._cliente.stream("POST", "/agente/fluxo", json=corpo, timeout=TEMPO_MAXIMO_DA_CONVERSA) as r:
                if r.status_code == 404:
                    return self.conversar(pedido)
                if r.status_code != 200:
                    r.read()
                    self._recusar(r.status_code, corpo)
                evento = ""
                for linha in r.iter_lines():
                    if linha.startswith("event:"):
                        evento = linha[6:].strip()
                    elif linha.startswith("data:"):
                        dados = json.loads(linha[5:])
                        if evento == "parcial" and isinstance(dados.get("texto"), str):
                            ao_parcial("parcial", dados["texto"])
                        elif evento == "reinicio":
                            ao_parcial("reinicio", "")
                        elif evento == "final":
                            final = dados
                        elif evento == "erro":
                            self._recusar(int(dados.get("status", 502)), corpo)
        except httpx.HTTPError as exc:
            raise AssistenteIndisponivel(f"sem resposta do RAG ({type(exc).__name__})") from exc
        except (ValueError, AttributeError) as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc
        if not isinstance(final, dict):
            raise AssistenteIndisponivel("o RAG encerrou sem a resposta final")
        return self._da_conversa(final)

    def _da_conversa(self, d: dict) -> RespostaElpis:
        try:
            audio = d.get("audio_wav_base64")
            conferido = d.get("verificacao")
            return _resposta(
                d,
                crise=bool(d["crise"]),
                bloqueio_cvm=bool(d["bloqueio_cvm"]),
                agentes=tuple(d["agentes"]),
                transcricao=d.get("transcricao") or None,
                resumo_falado=d.get("resumo_falado") or "",
                audio_wav=base64.b64decode(audio, validate=True) if audio else None,
                verificacao=_verificacao(conferido) if conferido else None,
                pode_contestar_pix=bool(d.get("pode_contestar_pix")),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc

    def transcrever(self, audio: Anexo) -> str:
        corpo = {"conteudo_base64": base64.b64encode(audio.conteudo).decode("ascii")}
        try:
            r = self._cliente.post("/transcrever", json=corpo, timeout=TEMPO_MAXIMO)
        except httpx.HTTPError as exc:
            raise AssistenteIndisponivel(f"sem resposta do RAG ({type(exc).__name__})") from exc
        if r.status_code == 422:
            raise RespostaInvalida("Não consegui abrir este áudio. Grave de novo.")
        if r.status_code != 200:
            raise AssistenteIndisponivel(f"o RAG respondeu {r.status_code}")
        try:
            texto = r.json()["texto"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc
        if not isinstance(texto, str):
            raise AssistenteIndisponivel("resposta inesperada do RAG")
        return texto

    def ler_anuncio(self, imagem: Anexo) -> str:
        corpo = {"conteudo_base64": base64.b64encode(imagem.conteudo).decode("ascii")}
        try:
            r = self._cliente.post("/ocr/texto", json=corpo, timeout=TEMPO_MAXIMO_DA_CONVERSA)
        except httpx.HTTPError as exc:
            raise AssistenteIndisponivel(f"sem resposta do RAG ({type(exc).__name__})") from exc
        if r.status_code == 422:
            raise RespostaInvalida("Não consegui ler este print. Envie outro ou cole o texto do anúncio.")
        if r.status_code != 200:
            raise AssistenteIndisponivel(f"o RAG respondeu {r.status_code}")
        try:
            texto = r.json()["texto"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc
        if not isinstance(texto, str):
            raise AssistenteIndisponivel("resposta inesperada do RAG")
        return texto

    def preparar(self, pergunta: str) -> None:
        try:
            self._cliente.post("/preparar", json={"pergunta": pergunta, "k": self._k}, timeout=TEMPO_MAXIMO_DO_PREPARO)
        except httpx.HTTPError:
            pass

    @staticmethod
    def _recusar(status: int, corpo: dict) -> None:
        if status == 422 and "anexos" in corpo:
            raise RespostaInvalida("Não consegui abrir este arquivo. Tente outra foto, PDF ou áudio.")
        raise AssistenteIndisponivel(f"o RAG respondeu {status}")

    def _pedir(self, caminho: str, corpo: dict, tempo: httpx.Timeout) -> dict:
        try:
            r = self._cliente.post(caminho, json=corpo, timeout=tempo)
        except httpx.HTTPError as exc:
            registrar_evento("rag_falhou", logging.WARNING, caminho=caminho, erro=type(exc).__name__)
            raise AssistenteIndisponivel(f"sem resposta do RAG ({type(exc).__name__})") from exc
        if r.status_code != 200:
            registrar_evento("rag_falhou", logging.WARNING, caminho=caminho, status=r.status_code)
        if caminho == "/agente" and r.status_code == 422 and "anexos" in corpo:
            raise RespostaInvalida("Não consegui abrir este arquivo. Tente outra foto, PDF ou áudio.")
        if r.status_code != 200:
            self._recusar(r.status_code, corpo if caminho == "/agente" else {})
        try:
            d = r.json()
        except ValueError as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc
        if not isinstance(d, dict):
            raise AssistenteIndisponivel("resposta inesperada do RAG")
        return d


def pedido_para_o_rag(pedido: PedidoDeConversa, k: int) -> dict:
    """O corpo de `POST /agente` (services/rag, `servico/agente.py`)."""
    corpo: dict = {"mensagem": pedido.mensagem, "k": k, "gerar_audio": pedido.gerar_audio}
    if pedido.contexto is not None:
        corpo["contexto"] = contexto_para_o_rag(pedido.contexto)
    anexos = [
        {
            "tipo": a.tipo.value,
            "nome": a.nome,
            "mime_type": a.mime_type,
            "conteudo_base64": base64.b64encode(a.conteudo).decode("ascii"),
        }
        for a in (pedido.anexo, pedido.audio)
        if a is not None
    ]
    if anexos:
        corpo["anexos"] = anexos
    if pedido.linha_digitavel:
        corpo["linha_digitavel"] = pedido.linha_digitavel
    if pedido.qrcode_pix:
        corpo["qrcode_pix"] = pedido.qrcode_pix
    return corpo


def _resposta(d: dict, **extras) -> RespostaElpis:
    citacoes = tuple(
        Citacao(
            c["n"],
            c["norma"],
            c.get("artigo"),
            c["link"],
            c["trecho"],
            c.get("pagina"),
            c.get("ressalva"),
            origem="web" if c.get("origem") == "web" else "corpus",
            consultado_em=c.get("consultado_em"),
            data_coleta=c.get("data_coleta"),
        )
        for c in d["citacoes"]
    )
    origem = d.get("origem_resposta")
    return RespostaElpis(
        d["texto"],
        bool(d["abstencao"]),
        d["modelo"],
        citacoes,
        origem_resposta=origem if origem in ("web", "misto") else "corpus",
        aviso=d.get("aviso") or None,
        **extras,
    )


def _verificacao(v: dict) -> Verificacao:
    boleto, pix = v.get("boleto"), v.get("pix")
    return Verificacao(
        lido=bool(v["lido"]),
        fraude=bool(v["fraude"]),
        motivos=tuple(v["motivos"]),
        sinais=tuple(v["sinais"]),
        boleto=BoletoConferido(
            bool(boleto["suspeito"]),
            tuple(boleto["motivos"]),
            boleto.get("codigo_banco"),
            boleto.get("valor_centavos"),
            bool(boleto["linha_valida"]),
        )
        if boleto
        else None,
        pix=PixConferido(
            bool(pix["suspeito"]),
            tuple(pix["motivos"]),
            pix.get("tipo_chave"),
            pix.get("valor_centavos"),
            pix.get("recebedor"),
        )
        if pix
        else None,
        instrucao_oculta_bloqueada=bool(v.get("instrucao_oculta_bloqueada")),
        roteiro_med=tuple(v["roteiro_med"]),
        prazo_med_dias=int(v["prazo_med_dias"]),
        id_fim_a_fim=v.get("id_fim_a_fim") or None,
    )


class GeradorDeLicoesHttp:
    """Pede ao RAG uma lição nova (`POST /trilha/licao`). Vai só o tema: nada sobre a pessoa."""

    def __init__(self, url: str, cliente: httpx.Client | None = None) -> None:
        self._cliente = ligar_repasse(cliente or httpx.Client(base_url=url, timeout=TEMPO_MAXIMO_DA_LICAO))

    def gerar(self, tema: Tema, licao_id: str) -> Licao | None:
        corpo = {"id": licao_id, "titulo": tema.titulo, "busca": tema.busca, "guia": tema.guia}
        try:
            r = self._cliente.post("/trilha/licao", json=corpo, timeout=TEMPO_MAXIMO_DA_LICAO)
        except httpx.HTTPError as exc:
            raise AssistenteIndisponivel(f"sem resposta do RAG ({type(exc).__name__})") from exc
        if r.status_code != 200:
            raise AssistenteIndisponivel(f"o RAG respondeu {r.status_code}")
        try:
            dados = r.json()["licao"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AssistenteIndisponivel("resposta inesperada do RAG") from exc
        if dados is None:
            return None
        try:
            return licao_de_dados(dados)
        except ValidationError:
            return None  # o RAG já valida; se algo escapar, a lição é descartada e outro tema entra
