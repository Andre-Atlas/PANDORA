"""Classes e parâmetros do classificador de transações (RF02, #68)."""

# Consumo: alvo do F1 macro (docs/escopo/06 e services/ml/sintetico/README.md).
CATEGORIAS_CONSUMO = (
    "MORADIA",
    "UTILIDADES",
    "ALIMENTACAO",
    "SAUDE",
    "TRANSPORTE",
    "EDUCACAO",
    "LAZER",
    "COMPRAS_IMPULSO",
    "INSUMO_MEI",
)
# Contexto: classificadas também, fora do F1 macro.
CATEGORIAS_CONTEXTO = ("RENDA", "DIVIDA_JUROS", "INVESTIMENTO", "TRANSFERENCIA", "APOSTAS_BETS", "FRAUDE_SUSPEITA")
CATEGORIAS = CATEGORIAS_CONSUMO + CATEGORIAS_CONTEXTO

# Nunca entram no Mínimo Existencial (regras E70 e E80 de regras_essencialidade.csv).
NUNCA_ESSENCIAIS = frozenset({"LAZER", "COMPRAS_IMPULSO", *CATEGORIAS_CONTEXTO})

VERSAO_LIGHTGBM = "lightgbm-0.2.0"
SEMENTE = 42
