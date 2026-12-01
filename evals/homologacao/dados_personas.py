"""Dados sintéticos das personas que o gerador de `services/ml/sintetico` não cobre.

Tudo é inventado a partir das fichas em `docs/personas/`: nomes de lojas genéricos, nenhum dado real.
As datas ficam nos três meses que o app olha por padrão.
"""

from __future__ import annotations

import calendar
import csv
import io
from datetime import date, timedelta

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


def pdf_com_texto(texto: str) -> bytes:
    """PDF de uma página só com texto selecionável (fonte padrão Helvetica), sem biblioteca de PDF.

    É o que o app lê: um PDF com texto, como o que o RH e a Caixa mandam. Foto ou escaneado fica de fora.
    """
    linhas = [linha for linha in texto.strip("\n").splitlines()]
    por_pagina = 52
    paginas = [linhas[i : i + por_pagina] for i in range(0, len(linhas), por_pagina)] or [[]]
    objetos: list[bytes] = []

    def novo(corpo: bytes) -> int:
        objetos.append(corpo)
        return len(objetos)

    novo(b"")  # 1: catálogo, preenchido no fim
    novo(b"")  # 2: páginas, preenchido no fim
    fonte = novo(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    ids = []
    for pagina in paginas:
        partes = [b"BT /F1 9 Tf 12 TL 40 800 Td"]
        for linha in pagina:
            seguro = linha.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            partes.append(b"(" + seguro + b") Tj T*")
        partes.append(b"ET")
        conteudo = b"\n".join(partes)
        c = novo(b"<< /Length %d >>\nstream\n" % len(conteudo) + conteudo + b"\nendstream")
        ids.append(novo(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {fonte} 0 R >> >> /Contents {c} 0 R >>".encode()))
    objetos[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objetos[1] = ("<< /Type /Pages /Kids [" + " ".join(f"{i} 0 R" for i in ids) + f"] /Count {len(ids)} >>").encode()
    saida = bytearray(b"%PDF-1.4\n")
    posicoes = []
    for numero, corpo in enumerate(objetos, 1):
        posicoes.append(len(saida))
        saida += f"{numero} 0 obj\n".encode() + corpo + b"\nendobj\n"
    inicio = len(saida)
    saida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    for posicao in posicoes:
        saida += f"{posicao:010d} 00000 n \n".encode()
    saida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio}\n%%EOF\n".encode()
    return bytes(saida)


TRCT_DA_FERNANDA = """
TERMO DE RESCISÃO DO CONTRATO DE TRABALHO (documento fictício)
10 Nome FERNANDA EXEMPLO DA SILVA          11 CPF 529.982.247-25
13 PIS/PASEP 120.12345.67-8
22 Causa do Afastamento: Despedida sem justa causa, pelo empregador
23 Remuneração Mês Ant. 4.800,00
24 Data de Admissão 12/05/2014   25 Data do Aviso Prévio 14/09/2026   26 Data de Afastamento 14/09/2026
DISCRIMINAÇÃO DAS VERBAS RESCISÓRIAS
50 Saldo de 14/dias Salário 2.240,00   51 Comissões 0,00
63 13º Salário Proporcional 11/12 avos 4.400,00   65 Férias Proporc. 6/12 avos 2.400,00
68 Terço Constitucional de Férias 800,00   69 Aviso Prévio Indenizado (66 dias) 10.560,00
TOTAL BRUTO 20.400,00
112.1 Previdência Social 900,00   114.1 IRRF 1.200,00
115 Adiantamento Salarial 4.700,00
TOTAL DAS DEDUÇÕES 6.800,00
VALOR LÍQUIDO 13.600,00
"""
"""O termo da ficha 09: líquido de R$ 13.600,00, com o aviso de 66 dias e as verbas que conferem com a lei."""

FGTS_DA_FERNANDA = """
CAIXA - EXTRATO DE CONTA DO FUNDO DE GARANTIA - FGTS (documento fictício)
TRABALHADOR: FERNANDA EXEMPLO DA SILVA     PIS/PASEP: 120.12345.67-8
Sistemática de saque: SAQUE-ANIVERSÁRIO
SALDO ATUAL R$ 72.400,00
VALOR PARA FINS RESCISÓRIOS R$ 72.250,00
MULTA RESCISÓRIA 40% R$ 28.900,00
VALOR ALIENADO (antecipação do saque-aniversário) R$ 16.500,00
"""

_MES_DA_FERNANDA = (
    (5, "FINANCIAMENTO APARTAMENTO", -145_000, "DEBITO_AUTOMATICO"),
    (7, "PLANO DE SAUDE", -115_000, "BOLETO"),
    (8, "SUPERMERCADO", -110_000, "CARTAO_DEBITO"),
    (10, "MENSALIDADE FACULDADE", -89_000, "BOLETO"),
    (12, "CONDOMINIO", -52_000, "BOLETO"),
    (15, "CONTAS DE CASA", -48_000, "DEBITO_AUTOMATICO"),
)
"""Os R$ 5.590,00 de despesas essenciais da ficha 09."""


def extrato_da_fernanda() -> bytes:
    """Outubro e novembro: as despesas essenciais e a primeira das cinco parcelas do seguro, em 20/11.

    O caixa de R$ 42.500,00 não vem do extrato: a pessoa informa no perfil.
    """
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "descricao", "valor", "forma_pagamento"])
    for mes in (10, 11):
        for dia, descricao, centavos, forma in _MES_DA_FERNANDA:
            escritor.writerow([f"2026-{mes:02d}-{dia:02d}T12:00:00", descricao, f"{centavos / 100:.2f}", forma])
    escritor.writerow(["2026-11-20T09:00:00", "CREDITO SEGURO DESEMPREGO 1/5", "2500.00", "TED"])
    return saida.getvalue().encode()


def _meses_para_tras(hoje: date, quantos: int, *, desde_o_atual: bool) -> list[tuple[int, int]]:
    """Os `quantos` meses mais recentes, do mais antigo ao mais novo. Fechados (até o mês passado) ou com o atual."""
    indice = hoje.year * 12 + hoje.month - 1 - (0 if desde_o_atual else 1)
    return [((i // 12), i % 12 + 1) for i in range(indice - quantos + 1, indice + 1)]


def extrato_da_dona_lurdes(hoje: date | None = None) -> bytes:
    """A pensão do INSS de R$ 1.850,00 com dois descontos que ela não reconhece, em oito meses fechados.

    R$ 92,50 de reserva de margem de cartão consignado + R$ 45,00 de contribuição associativa = R$ 137,50 por mês,
    R$ 1.100,00 em oito meses (ficha 10). Os Pix ficam nos últimos 30 dias: um de noite, um grande e depois de outros
    menores, que é o que o aviso para a cuidadora procura.
    """
    hoje = hoje or date.today()
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "descricao", "valor", "forma_pagamento"])
    for ano, mes in _meses_para_tras(hoje, 8, desde_o_atual=False):
        for dia, hora, descricao, valor, forma in (
            (5, "09:00", "INSS BENEFICIO PENSAO POR MORTE", "1850.00", "TED"),
            (5, "09:05", "RESERVA DE MARGEM RMC BANCO AZUL", "-92.50", "DEBITO"),
            (6, "09:05", "CONTRIBUICAO ASSOCIATIVA", "-45.00", "DEBITO"),
            (10, "10:00", "MERCADO DO BAIRRO", "-420.00", "DEBITO"),
            (12, "10:00", "FARMACIA POPULAR", "-310.00", "DEBITO"),
        ):
            escritor.writerow([f"{ano}-{mes:02d}-{dia:02d}T{hora}:00", descricao, valor, forma])
    for dias_atras, hora, descricao, valor in (
        (75, "15:00", "PIX ENVIADO FILHA", "-300.00"),
        (60, "15:00", "PIX ENVIADO NETA", "-50.00"),
        (20, "22:30", "PIX ENVIADO CONTATO", "-90.00"),
        (19, "15:00", "PIX ENVIADO NETA", "-60.00"),
        (18, "14:00", "PIX ENVIADO CONTATO NOVO", "-800.00"),
        (16, "14:00", "PIX ENVIADO FILHA", "-300.00"),
    ):
        dia = hoje - timedelta(days=dias_atras)
        escritor.writerow([f"{dia.isoformat()}T{hora}:00", descricao, valor, "PIX"])
    return saida.getvalue().encode()


def extrato_da_patricia(hoje: date | None = None) -> bytes:
    """Salário e os gastos da casa, mais o que é do cuidado: cuidadora, remédios e fraldas (R$ 1.550,00 por mês).

    Tudo no dia 1 dos três últimos meses (o atual e os dois anteriores), para o app somar o que a pessoa marcar.
    """
    hoje = hoje or date.today()
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "descricao", "valor", "forma_pagamento"])
    for ano, mes in _meses_para_tras(hoje, 3, desde_o_atual=True):
        for hora, descricao, valor, forma in (
            ("08:00", "SALARIO HOSPITAL", "3900.00", "TED"),
            ("08:05", "PLANTOES EXTRAS", "900.00", "TED"),
            ("08:10", "PIX ENVIADO CUIDADORA MARIA", "-960.00", "PIX"),
            ("08:20", "FARMACIA POPULAR", "-310.00", "DEBITO"),
            ("08:30", "FRALDAS GERIATRICAS", "-280.00", "DEBITO"),
            ("08:40", "MERCADO DA CASA", "-700.00", "DEBITO"),
            ("08:50", "ALUGUEL", "-1100.00", "BOLETO"),
        ):
            escritor.writerow([f"{ano}-{mes:02d}-01T{hora}:00", descricao, valor, forma])
    return saida.getvalue().encode()
