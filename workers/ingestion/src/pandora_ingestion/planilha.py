"""Planilha XLSX de extrato (exportação "Excel" de vários bancos): vira linhas de texto e segue o caminho do CSV."""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time
from decimal import Decimal

from pandora_ingestion.csv_ import ler_linhas
from pandora_ingestion.erros import ArquivoIlegivel
from pandora_ingestion.esquema import Leitura

# Um extrato de um ano inteiro cabe com folga; acima disso o arquivo não é um extrato.
MAXIMO_LINHAS = 20_000


def ler_xlsx(conteudo: bytes, nomes: tuple[str, ...] = ()) -> Leitura:
    # Importado aqui: só quem envia planilha paga o custo de carregar o openpyxl.
    from openpyxl import load_workbook

    try:
        livro = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError):
        raise ArquivoIlegivel("Não foi possível abrir a planilha. Ela pode estar corrompida.") from None
    try:
        for aba in livro.worksheets:
            linhas = [
                [_texto(c) for c in linha]
                for linha, _ in zip(aba.iter_rows(values_only=True), range(MAXIMO_LINHAS), strict=False)
            ]
            try:
                return ler_linhas(linhas, nomes)
            except ArquivoIlegivel:
                if aba is livro.worksheets[-1]:
                    raise
        raise ArquivoIlegivel("A planilha está vazia.")
    finally:
        livro.close()


def _texto(celula: object) -> str:
    """Data vira ISO e número vira texto com ponto decimal, que o leitor de CSV já entende."""
    if celula is None:
        return ""
    if isinstance(celula, datetime):
        return celula.isoformat()
    if isinstance(celula, date):
        return celula.isoformat()
    if isinstance(celula, time):
        return ""
    if isinstance(celula, bool):
        return "sim" if celula else "nao"
    if isinstance(celula, float):
        # repr curto do float (12.3, não 12.300000000000001) e arredondado aos centavos.
        return str(Decimal(repr(celula)).quantize(Decimal("0.01")))
    return str(celula)
