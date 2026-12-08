"""CNAE do comerciante (Open Finance) traduzido para o MCC de mesmo sentido (ISO 18245).

Assim o ramo informado pelo banco entra pelo mesmo caminho do MCC do cartão: abaixo da marca conhecida e
acima do modelo. Só ramos com uma leitura única; o resto fica sem MCC.
"""

from __future__ import annotations

_PREFIXOS: tuple[tuple[str, str], ...] = (
    # O mais específico primeiro.
    ("4789004", "5995"),  # animais de estimação e rações
    ("7500", "0742"),  # veterinário
    ("4711", "5411"),  # super e hipermercados
    ("4712", "5411"),  # minimercados e mercearias
    ("4721", "5462"),  # padaria e confeitaria (varejo)
    ("4722", "5422"),  # açougue e peixaria
    ("5611", "5812"),  # restaurantes e lanchonetes
    ("4731", "5541"),  # combustíveis
    ("4771", "5912"),  # farmácias
    ("4781", "5651"),  # vestuário
    ("4782", "5661"),  # calçados
    ("4753", "5732"),  # eletrodomésticos e eletrônicos
    ("8610", "8062"),  # hospitais
    ("8630", "8099"),  # consultas médicas e odontológicas
    ("4921", "4111"),  # ônibus urbano
    ("4923", "4121"),  # táxi
    ("5223", "7523"),  # estacionamento
    ("3514", "4900"),  # distribuição de energia
    ("3600", "4900"),  # água
    ("61", "4814"),  # telecomunicações
    ("5914", "7832"),  # cinema
    ("9313", "7997"),  # academia
    ("5510", "7011"),  # hotéis
    ("8512", "8211"),  # educação infantil
    ("8513", "8211"),  # ensino fundamental
    ("8520", "8211"),  # ensino médio
    ("853", "8220"),  # ensino superior
)


def mcc_do_cnae(cnae: object) -> str | None:
    """`cnae` com 7 dígitos, com ou sem pontuação. Ramo fora da tabela ou texto inválido devolve None."""
    digitos = "".join(c for c in str(cnae or "") if c.isdigit())
    if len(digitos) != 7:
        return None
    return next((mcc for prefixo, mcc in _PREFIXOS if digitos.startswith(prefixo)), None)
