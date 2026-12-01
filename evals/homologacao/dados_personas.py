"""Dados sintéticos das personas que o gerador de `services/ml/sintetico` não cobre.

Tudo é inventado a partir das fichas em `docs/personas/`: nomes de lojas genéricos, nenhum dado real.
As datas ficam nos três meses que o app olha por padrão.
"""

from __future__ import annotations

import calendar
import csv
import io
from datetime import date

from PIL import Image, ImageDraw, ImageFont

Linha = tuple[str, str, str, int]
"""(data "AAAA-MM-DD", hora "HH:MM", descrição, centavos)."""

ROSANGELA: tuple[Linha, ...] = (
    ("2026-09-17", "06:40", "CREDITO BOLSA FAMILIA", 70_000),
    ("2026-09-17", "23:40", "PIX ENVIADO BET.BR APOSTAS", -10_000),
    ("2026-09-18", "17:20", "PIX RECEBIDO DIARIA FAXINA", 22_000),
    ("2026-09-19", "01:15", "PIX ENVIADO JOGOS ONLINE BET", -8_000),
    ("2026-09-20", "09:30", "PIX ENVIADO EMPRESTIMO PARTICULAR", -16_000),
    ("2026-09-22", "10:05", "MERCADINHO DO BAIRRO", -18_500),
    ("2026-09-26", "00:30", "PIX ENVIADO BET.BR APOSTAS", -9_000),
    ("2026-09-28", "16:10", "PIX RECEBIDO DIARIA FAXINA", 21_000),
    ("2026-10-03", "02:10", "PIX ENVIADO JOGOS ONLINE BET", -11_000),
    ("2026-10-05", "18:45", "PIX RECEBIDO DIARIA FAXINA", 22_000),
    ("2026-10-07", "11:20", "REVENDA DE GAS", -11_500),
    ("2026-10-10", "23:55", "PIX ENVIADO BET.BR APOSTAS", -7_000),
    ("2026-10-12", "17:30", "PIX RECEBIDO DIARIA FAXINA", 21_000),
    ("2026-10-17", "06:40", "CREDITO BOLSA FAMILIA", 70_000),
    ("2026-10-17", "23:12", "PIX ENVIADO BET.BR APOSTAS", -12_000),
    ("2026-10-18", "02:05", "PIX ENVIADO JOGOS ONLINE BET", -20_000),
    ("2026-10-20", "09:30", "PIX ENVIADO EMPRESTIMO PARTICULAR", -16_000),
    ("2026-10-22", "10:15", "MERCADINHO DO BAIRRO", -24_000),
    ("2026-10-24", "23:30", "PIX ENVIADO BET.BR APOSTAS", -18_000),
    ("2026-10-26", "16:00", "PIX RECEBIDO DIARIA FAXINA", 21_000),
    ("2026-10-31", "01:45", "PIX ENVIADO JOGOS ONLINE BET", -15_000),
)
"""9 envios para apostas, R$ 1.100,00, todos entre 23h e 3h (caso 1)."""

# Cada print repete a última linha do anterior, como quem rola a tela.
CORTES_DOS_PRINTS = ((0, 8), (7, 15), (14, len(ROSANGELA)))

_MES_DO_RAFAEL = (
    (1, "JUROS + IOF CHEQUE ESPECIAL", -20_540, "OUTRA"),
    (5, "PIX ENVIADO PADARIA", -9_460, "PIX"),
    (10, "CREDITO SALARIO", 520_000, "TED"),
    (10, "PARCELA EMPRESTIMO CONSIGNADO", -64_000, "DEBITO_AUTOMATICO"),
    (12, "PAGAMENTO ALUGUEL", -90_000, "PIX"),
    (15, "PARCELA EMPRESTIMO PESSOAL", -52_000, "DEBITO_AUTOMATICO"),
    (16, "PAGAMENTO FATURA CARTAO", -180_000, "BOLETO"),
    (17, "SUPERMERCADO", -60_000, "CARTAO_DEBITO"),
    (20, "MENSALIDADE ESCOLA", -38_000, "BOLETO"),
    (30, "CONTA DE ENERGIA", -6_000, "DEBITO_AUTOMATICO"),
)
"""Conta do salário: entra e sai o mesmo valor no mês, que começa e termina R$ 2.700,00 no vermelho."""
SALDO_DO_RAFAEL = -270_000
"""Saldo no fim de 30/11/2026, sem o limite: o que a pessoa informa para o raio-x."""
_MES_DA_SEGUNDA_CONTA = (
    (2, "PIX RECEBIDO CAMILA", 90_000, "PIX"),
    (3, "SUPERMERCADO", -45_000, "CARTAO_DEBITO"),
    (23, "PIX RECEBIDO CAMILA", 90_000, "PIX"),
    (24, "CONTA DE INTERNET", -45_000, "BOLETO"),
)


def extrato_do_rafael() -> bytes:
    """Doze meses (12/2025 a 11/2026) das duas contas da ficha 07.

    A ficha pede 24 de 30 dias no vermelho com o salário no dia 10; isso só fecha se a conta voltar ao
    vermelho no dia 16 (a ficha cita o dia 18, que daria 22 dias).
    """
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "descricao", "valor", "forma_pagamento", "conta"])
    for ano, mes in [(2025, 12), *((2026, m) for m in range(1, 12))]:
        ultimo = calendar.monthrange(ano, mes)[1]
        for conta, linhas in (("banco_a", _MES_DO_RAFAEL), ("banco_b", _MES_DA_SEGUNDA_CONTA)):
            for dia, descricao, centavos, forma in linhas:
                data = date(ano, mes, min(dia, ultimo))
                escritor.writerow([f"{data}T12:00:00", descricao, f"{centavos / 100:.2f}", forma, conta])
    return saida.getvalue().encode()


_MES_DO_LUCAS = (
    (5, "10:00", "CREDITO BOLSA ESTAGIO", 140_000, "PIX", "0000"),
    (6, "14:00", "ASSINATURA STREAMING", -4_080, "CREDIT_CARD", "4899"),
    (12, "14:00", "ASSINATURA JOGOS", -3_600, "CREDIT_CARD", "5816"),
    (12, "14:05", "ASSINATURA MUSICA", -2_390, "CREDIT_CARD", "5815"),
    (13, "09:00", "ASSINATURA NUVEM", -1_800, "CREDIT_CARD", "5818"),
)
"""Ficha 08: bolsa e quatro assinaturas (R$ 118,70), nos três meses do primeiro cartão."""
_SO_NO_MES_DO_LUCAS = (
    ("2026-10-03", "21:15", "LOJA ONLINE SMARTPHONE PARC 01/12", -15_900, "CREDIT_CARD", "5732"),
    ("2026-10-09", "22:47", "PIX ENVIADO PESSOA FISICA *** OUTLET", -38_900, "PIX", "4829"),
    ("2026-10-21", "19:30", "PIX ENVIADO PESSOA FISICA *** TAXA VIP", -12_000, "PIX", "4829"),
    ("2026-11-03", "21:15", "LOJA ONLINE SMARTPHONE PARC 02/12", -15_900, "CREDIT_CARD", "5732"),
)


def extrato_do_lucas() -> bytes:
    """Setembro a novembro: a bolsa, as assinaturas, o celular parcelado e os dois golpes de outubro."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "descricao", "valor", "forma_pagamento", "mcc"])
    todos_os_meses = [
        (f"2026-{mes:02d}-{dia:02d}", hora, *resto) for mes in (9, 10, 11) for dia, hora, *resto in _MES_DO_LUCAS
    ]
    for data, hora, descricao, centavos, forma, mcc in sorted([*todos_os_meses, *_SO_NO_MES_DO_LUCAS]):
        escritor.writerow([f"{data}T{hora}:00", descricao, f"{centavos / 100:.2f}", forma, mcc])
    return saida.getvalue().encode()


_MESES = (
    "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
)
_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def _fonte(tamanho: int) -> ImageFont.ImageFont:
    for caminho in ("/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(caminho, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(tamanho)


def _reais(centavos: int) -> str:
    inteiro, resto = divmod(abs(centavos), 100)
    sinal = "- " if centavos < 0 else "+ "
    return f"{sinal}R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


def print_do_banco(linhas: tuple[Linha, ...]) -> bytes:
    """Imagem como a tela de extrato de um celular: título por dia, sem o ano, e a hora de cada linha."""
    largura = 1080
    dias = len({linha[0] for linha in linhas})
    imagem = Image.new("RGB", (largura, 260 + 80 * dias + 150 * len(linhas)), "white")
    pincel = ImageDraw.Draw(imagem)
    pincel.rectangle((0, 0, largura, 180), fill=(30, 60, 110))
    pincel.text((48, 40), "Banco Exemplo (dados fictícios)", font=_fonte(40), fill="white")
    pincel.text((48, 105), "Extrato", font=_fonte(52), fill="white")
    y, dia_anterior = 220, None
    for data, hora, descricao, centavos in linhas:
        if data != dia_anterior:
            d = date.fromisoformat(data)
            pincel.text((48, y), f"{_DIAS[d.weekday()]}, {d.day} de {_MESES[d.month - 1]}", font=_fonte(34), fill=(90, 90, 90))
            y += 80
            dia_anterior = data
        pincel.text((48, y), descricao, font=_fonte(36), fill=(20, 20, 20))
        pincel.text((48, y + 52), hora, font=_fonte(30), fill=(110, 110, 110))
        valor = _reais(centavos)
        cor = (180, 30, 30) if centavos < 0 else (20, 120, 60)
        pincel.text((largura - 48, y + 52), valor, font=_fonte(38), fill=cor, anchor="ra")
        pincel.line((48, y + 125, largura - 48, y + 125), fill=(225, 225, 225), width=2)
        y += 150
    saida = io.BytesIO()
    imagem.crop((0, 0, largura, y + 20)).save(saida, format="PNG")
    return saida.getvalue()


def prints_da_rosangela() -> list[bytes]:
    return [print_do_banco(ROSANGELA[inicio:fim]) for inicio, fim in CORTES_DOS_PRINTS]
