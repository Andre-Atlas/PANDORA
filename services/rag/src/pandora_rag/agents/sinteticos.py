"""Personas e transações **sintéticas** para avaliação, demonstração em linha de comando e testes.

Nada aqui participa do atendimento: o grafo e os agentes recebem os dados de quem pergunta em um
`ContextoPessoa`. Este módulo só monta contextos de mentira para exercitar o grafo.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from pandora_rag.agents.models import (
    ContextoPessoa,
    PerfilFinanceiro,
    TaxaReferencia,
    TransacaoPersona,
)
from pandora_rag.config import REPO_ROOT

CSV_PERSONAS_PADRAO = (
    REPO_ROOT / "docs" / "evidencias" / "datasets" / "amostra_transacoes_sinteticas_personas.csv"
)
_RE_PERSONA_ID_SEGURA = re.compile(r"[a-z0-9_]{1,40}")

# Retrato das séries do SGS usado só nos cenários (consultado em 30/11/2026). Em atendimento, as taxas
# vêm da API, que consulta o BCB.
TAXAS_DOS_CENARIOS: dict[str, TaxaReferencia] = {
    t.codigo: t
    for t in (
        TaxaReferencia(codigo="22022", nome="Taxa média de juros — PF — Cartão de crédito rotativo",
                       valor=445.99, unidade="% a.a.", referencia="out/2026"),
        TaxaReferencia(codigo="25467", nome="Taxa média de juros — PF — Crédito consignado INSS",
                       valor=1.77, unidade="% a.m.", referencia="out/2026"),
        TaxaReferencia(codigo="432", nome="Meta Selic definida pelo Copom",
                       valor=13.75, unidade="% a.a.", referencia="nov/2026"),
        TaxaReferencia(codigo="12", nome="CDI", valor=0.050788, unidade="% a.d.", referencia="nov/2026"),
        TaxaReferencia(codigo="433", nome="IPCA — variação mensal",
                       valor=0.14, unidade="% a.m.", referencia="out/2026"),
    )
}

PERFIS_PERSONAS: dict[str, dict[str, Any]] = {
    "carla_34": {
        "persona_id": "carla_34",
        "nome": "Carla Mendes",
        "idade": 34,
        "arquetipo": "Superendividamento Estrutural Familiar e Defesa do Mínimo Existencial",
        "renda_mensal": 2850.00,
        "minimo_existencial": 2100.00,
        "tom_comunicacao": "acolhedor_simples",
        "dividas": [
            {
                "credor": "Concessionaria Energia (Luz)",
                "modalidade": "servico_essencial",
                "saldo": 360.00,
                "cet_anual_pct": 12.0,
                "parcela_mensal": 360.00,
                "dias_atraso": 45,
                "essencial": True,
            },
            {
                "credor": "Cartao de Credito (Banco A)",
                "modalidade": "rotativo_cartao",
                "saldo": 4200.00,
                "cet_anual_pct": 448.0,
                "parcela_mensal": 630.00,
                "dias_atraso": 0,
                "essencial": False,
            },
            {
                "credor": "Emprestimo Pessoal (Financeira B)",
                "modalidade": "emprestimo_pessoal",
                "saldo": 5800.00,
                "cet_anual_pct": 112.0,
                "parcela_mensal": 480.00,
                "dias_atraso": 0,
                "essencial": False,
            },
        ],
    },
    "diego_24": {
        "persona_id": "diego_24",
        "nome": "Diego Oliveira",
        "idade": 24,
        "arquetipo": "Transtorno do Jogo Online (Bets) e Intervenção Comportamental Empática",
        "renda_mensal": 1120.00,
        "renda_mensal_estimada": 3100.00,
        "minimo_existencial": 515.00,
        "parcela_referencia": 450.00,
        "tom_comunicacao": "parceiro_sem_julgamento",
        "dividas": [],
    },
    "antonio_67": {
        "persona_id": "antonio_67",
        "nome": "Sr. Antônio Ferreira",
        "idade": 67,
        "arquetipo": "Vulnerabilidade Digital, Golpes no Pix/Boleto e Proteção Previdenciária",
        "renda_mensal": 2412.00,
        "minimo_existencial": 1650.00,
        "tom_comunicacao": "acessivel_idoso",
        "dividas": [
            {
                "credor": "Consignado INSS Contrato 04",
                "modalidade": "consignado_inss",
                "saldo": 18000.00,
                "cet_anual_pct": 26.8,
                "parcela_mensal": 723.60,
                "dias_atraso": 0,
                "essencial": False,
            }
        ],
    },
    "mariana_28": {
        "persona_id": "mariana_28",
        "nome": "Mariana Costa",
        "idade": 28,
        "arquetipo": "Renda Variável (MEI), Compras por Impulso (BNPL) e Fragmentação em 4 Cartões",
        "renda_mensal": 3200.00,
        "minimo_existencial": 2100.00,
        "tom_comunicacao": "pratico_estruturado",
        "dividas": [
            {
                "credor": "Cartoes Digitais Consolidados",
                "modalidade": "parcelado_cartao",
                "saldo": 6450.00,
                "cet_anual_pct": 79.4,
                "parcela_mensal": 2150.00,
                "dias_atraso": 0,
                "essencial": False,
            }
        ],
    },
    "julia_31": {
        "persona_id": "julia_31",
        "nome": "Júlia Santos",
        "idade": 31,
        "arquetipo": "Reconstrução Pós-Dívida, Ansiedade de Recaída e Educação sob Guardrails CVM",
        "renda_mensal": 4500.00,
        "minimo_existencial": 2800.00,
        "capacidade_poupanca": 500.00,
        "meta_reserva_6_meses": 16800.00,
        "tom_comunicacao": "educativo_calmo",
        "dividas": [],
    },
    "rosangela_43": {
        "persona_id": "rosangela_43",
        "nome": "Rosângela Souza",
        "idade": 43,
        "arquetipo": "Proteção do Benefício Social e Dano Colateral das Bets na Família",
        "renda_mensal": 1560.00,
        "minimo_existencial": 1400.00,
        "tom_comunicacao": "acolhedor_simples",
        "dividas": [],
    },
    "rafael_39": {
        "persona_id": "rafael_39",
        "nome": "Rafael Martins",
        "idade": 39,
        "arquetipo": "Cheque Especial Crônico e Troca de Dívida Cara por Barata",
        "renda_mensal": 5200.00,
        "minimo_existencial": 3600.00,
        "tom_comunicacao": "analitico_direto",
        "dividas": [],
    },
    "lucas_19": {
        "persona_id": "lucas_19",
        "nome": "Lucas Andrade",
        "idade": 19,
        "arquetipo": "Primeiro Cartão de Crédito e Golpes em Compras Digitais",
        "renda_mensal": 1400.00,
        "minimo_existencial": 600.00,
        "tom_comunicacao": "didatico_jovem",
        "dividas": [],
    },
    "fernanda_46": {
        "persona_id": "fernanda_46",
        "nome": "Fernanda Rocha",
        "idade": 46,
        "arquetipo": "Choque de Renda por Demissão, Gestão da Rescisão e Decisões sob Pressão",
        "renda_mensal": 2500.00,
        "minimo_existencial": 5590.00,
        "tom_comunicacao": "estruturado_acolhedor",
        "dividas": [],
    },
    "patricia_53": {
        "persona_id": "patricia_53",
        "nome": "Patrícia Nogueira",
        "idade": 53,
        "arquetipo": "Cuidadora: Finanças Delegadas da Mãe Idosa e Sobrecarga Financeira",
        "renda_mensal": 3900.00,
        "minimo_existencial": 3100.00,
        "tom_comunicacao": "pratico_cuidador",
        "dividas": [],
    },
}


def carregar_transacoes_persona(persona_id: str, csv_path: Path | None = None) -> list[TransacaoPersona]:
    """Lê as transações sintéticas de uma persona no CSV de evidências do repositório."""
    caminho = csv_path or CSV_PERSONAS_PADRAO
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de transações não encontrado: {caminho}")
    transacoes: list[TransacaoPersona] = []
    with caminho.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["persona_id"] != persona_id:
                continue
            transacoes.append(
                TransacaoPersona(
                    transaction_id=row["transaction_id"],
                    persona_id=row["persona_id"],
                    posted_at=row["posted_at"],
                    amount=float(row["amount"]),
                    payment_method=row["payment_method"],
                    description_masked=row["description_masked"],
                    mcc=row["mcc"],
                    category=row["category"],
                    is_bet=row["is_bet"].strip().lower() == "true",
                    anomaly_score=float(row["anomaly_score"]),
                    ground_truth_note=row.get("ground_truth_note", ""),
                )
            )
    return transacoes


def perfil_persona(persona_id: str) -> PerfilFinanceiro:
    """Perfil da persona; um identificador desconhecido devolve um perfil vazio."""
    dados: dict[str, Any] = PERFIS_PERSONAS.get(persona_id, {})
    return PerfilFinanceiro.model_validate(
        {campo: valor for campo, valor in dados.items() if campo in PerfilFinanceiro.model_fields}
    )


def contexto_persona(persona_id: str | None, csv_path: Path | None = None) -> ContextoPessoa | None:
    """Monta o contexto de uma persona sintética, ou `None` sem identificador válido."""
    if not persona_id or not _RE_PERSONA_ID_SEGURA.fullmatch(persona_id):
        return None
    try:
        transacoes = carregar_transacoes_persona(persona_id, csv_path)
    except FileNotFoundError:
        transacoes = []
    return ContextoPessoa(perfil=perfil_persona(persona_id), transacoes=transacoes, taxas=dict(TAXAS_DOS_CENARIOS))
