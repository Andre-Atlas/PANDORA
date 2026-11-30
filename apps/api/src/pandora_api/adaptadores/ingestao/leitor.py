"""Leitor de OFX, CSV e PDF: o pacote `pandora_ingestion` (workers/ingestion), que mascara a PII."""

from __future__ import annotations

import csv

from pandora_ingestion import erros as ingestao
from pandora_ingestion.esquema import Transacao as TransacaoDoArquivo
from pandora_ingestion.importador import ler
from pandora_ingestion.pdf import PrecisaDeOcr as PdfSemTexto

from pandora_api.adaptadores.ingestao.conversao import avisos_de_conferencia
from pandora_api.dominio.erros import ArquivoIlegivel, FormatoNaoSuportado, PrecisaDeOcr
from pandora_api.dominio.transacao import Categoria, FormaPagamento, Parcela, TransacaoLida
from pandora_api.portas.ingestao import LeituraExtrato


class LeitorPandora:
    def ler(self, nome_arquivo: str, conteudo: bytes) -> LeituraExtrato:
        try:
            leitura = ler(nome_arquivo, conteudo)
        except PdfSemTexto as erro:
            raise PrecisaDeOcr(str(erro)) from None
        except ingestao.FormatoNaoSuportado as erro:
            raise FormatoNaoSuportado(str(erro)) from None
        except ingestao.ArquivoIlegivel as erro:
            raise ArquivoIlegivel(str(erro)) from None
        except (csv.Error, ValueError, OverflowError):
            raise ArquivoIlegivel("Não foi possível ler o arquivo. Ele pode estar corrompido.") from None
        return LeituraExtrato(
            tuple(_lida(t) for t in leitura.transacoes),
            avisos_de_conferencia(
                leitura.avisos, leitura.reconciliado, leitura.divergencia_centavos, leitura.usou_ocr
            ),
        )


def _lida(t: TransacaoDoArquivo) -> TransacaoLida:
    return TransacaoLida(
        conta_id=t.conta_id,
        data_hora=t.data_hora,
        valor_centavos=t.valor_centavos,
        forma_pagamento=FormaPagamento(t.forma_pagamento.value),
        descricao_mascarada=t.descricao_mascarada[:200],
        mcc=t.mcc,
        parcela=Parcela(t.parcela.numero, t.parcela.total) if t.parcela else None,
        categoria_no_arquivo=Categoria(t.categoria_no_arquivo)
        if t.categoria_no_arquivo in Categoria.__members__
        else None,
        essencial_no_arquivo=t.essencial_no_arquivo,
        descricao_original=t.descricao_original[:200],
    )
