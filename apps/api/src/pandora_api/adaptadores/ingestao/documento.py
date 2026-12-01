"""O texto de documentos em PDF (rescisão e FGTS), pelo pacote `pandora_ingestion`."""

from __future__ import annotations

from pandora_ingestion import erros as ingestao
from pandora_ingestion.pdf import PrecisaDeOcr as PdfSemTexto
from pandora_ingestion.pdf import texto_do_pdf

from pandora_api.dominio.erros import ArquivoIlegivel, PrecisaDeOcr


class LeitorDePdf:
    def texto(self, conteudo: bytes) -> str:
        try:
            return texto_do_pdf(conteudo)
        except PdfSemTexto:
            raise PrecisaDeOcr(
                "Este PDF é uma imagem, sem texto para ler. Envie o PDF original ou digite o salário e as datas."
            ) from None
        except ingestao.ArquivoIlegivel as erro:
            raise ArquivoIlegivel(str(erro)) from None
