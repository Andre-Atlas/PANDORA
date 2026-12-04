"""Traduz os números da pessoa para o formato que os agentes do RAG leem (`ContextoPessoa`).

Aqui só se muda a forma: centavos viram reais, e nenhum valor é recalculado. As transações não vão.
"""

from __future__ import annotations

from decimal import Decimal

from pandora_api.dominio.antecipacao import Antecipacao, Cenario
from pandora_api.dominio.apostas import ResumoDeApostas
from pandora_api.dominio.cartao import SimulacaoDoMinimo
from pandora_api.dominio.conversa import ContextoDaPessoa, DescontosNaConversa, SimulacaoPedida
from pandora_api.dominio.cuidado import CustosDoCuidado
from pandora_api.dominio.divida import DividaAnalisada, Serie, TipoAlerta
from pandora_api.dominio.folego import Folego
from pandora_api.dominio.maiores_gastos import MaioresGastos
from pandora_api.dominio.plano import PlanoCalculado
from pandora_api.dominio.reserva import SERIE_CDI, SERIE_SELIC
from pandora_api.dominio.troca import Troca

_SERIES_COMPARADAS = ("22022", "25467")
_SERIES_DIARIAS = (SERIE_SELIC, SERIE_CDI)


def contexto_para_o_rag(contexto: ContextoDaPessoa) -> dict:
    dividas = [a for a in contexto.dividas if a.divida.saldo_centavos > 0]
    corpo: dict = {"taxas": {s.codigo: _taxa(s) for s in contexto.taxas}}
    orcamento = contexto.orcamento
    if orcamento is not None:
        parcelas = [a.divida.parcela_mensal_centavos for a in dividas if a.divida.parcela_mensal_centavos]
        corpo["perfil"] = {
            "renda_mensal": _reais(orcamento.renda_centavos),
            "minimo_existencial": _reais(orcamento.minimo_existencial_centavos),
            "capacidade_poupanca": _reais(contexto.sobra_para_poupar_centavos),
            "meta_reserva_6_meses": _reais(contexto.meta_de_reserva_centavos),
            "parcela_referencia": _reais(max(parcelas)) if parcelas else None,
        }
        soma = contexto.parcelas_centavos
        corpo["diagnostico"] = {
            "persona_id": "usuario",
            "renda_mensal": _reais(orcamento.renda_centavos),
            "minimo_existencial": _reais(orcamento.minimo_existencial_centavos),
            "folga_disponivel": _reais(max(0, orcamento.folga_centavos)),
            "sobra_real_mensal": (
                _reais(orcamento.sobra_centavos) if orcamento.sobra_centavos is not None else None
            ),
            "gasto_dividas_mensal": _reais(soma),
            "total_dividas": _reais(sum(a.divida.saldo_centavos for a in dividas)),
            "comprometimento_dividas_pct": (
                round(soma * 100 / orcamento.renda_centavos, 2) if orcamento.renda_centavos else 0.0
            ),
            "dividas_identificadas": [_divida(a) for a in dividas],
            "comparativos_sgs": _comparativos(dividas),
            "alertas": [alerta.mensagem for a in dividas for alerta in a.alertas],
        }
    if contexto.avalanche is not None and contexto.bola_de_neve is not None:
        corpo["plano"] = _plano(contexto.avalanche, contexto.bola_de_neve, dividas)
    if contexto.apostas is not None:
        corpo["apostas"] = _apostas(contexto.apostas)
    if contexto.simulacao is not None:
        corpo["simulacao"] = _simulacao(contexto.simulacao)
    if contexto.troca is not None:
        corpo["troca"] = _troca(contexto.troca)
    if contexto.minimo is not None:
        corpo["minimo"] = _minimo(contexto.minimo)
    if contexto.minimo_sem_valor:
        corpo["minimo_sem_valor"] = True
    if contexto.folego is not None:
        corpo["folego"] = _folego(contexto.folego)
    if contexto.folego_sem_dados:
        corpo["folego_sem_dados"] = True
    if contexto.cuidado is not None:
        corpo["cuidado"] = _cuidado(contexto.cuidado)
    if contexto.cuidado_sem_marcas:
        corpo["cuidado_sem_marcas"] = True
    if contexto.descontos is not None:
        corpo["descontos"] = _descontos(contexto.descontos)
    if contexto.palavra_da_familia is not None:
        corpo["palavra_da_familia"] = {"combinada": contexto.palavra_da_familia, "dica": contexto.dica_da_palavra}
    if contexto.antecipacao is not None:
        corpo["antecipacao"] = _antecipacao(contexto.antecipacao)
    if contexto.antecipacao_sem_divida:
        corpo["antecipacao_sem_divida"] = True
    if contexto.gastos is not None:
        corpo["gastos"] = _gastos(contexto.gastos)
    if contexto.gastos_sem_dados:
        corpo["gastos_sem_dados"] = True
    return corpo


def _cuidado(c: CustosDoCuidado) -> dict:
    return {
        "total": _reais(c.total_centavos),
        "media_mensal": _reais(c.media_mensal_centavos),
        "meses": len(c.por_mes),
        "lancamentos": len(c.linhas),
        "por_mes": [{"mes": m.mes, "total": _reais(m.total_centavos)} for m in c.por_mes],
    }


def _descontos(d: DescontosNaConversa) -> dict:
    return {
        "de": d.de,
        "mensal": _reais(d.mensal_centavos),
        "total": _reais(d.total_centavos),
        "meses": d.meses,
        "itens": [
            {
                "descricao": x.descricao[:80],
                "valor": _reais(x.valor_centavos),
                "meses": x.meses,
                "total": _reais(x.total_centavos),
            }
            for x in d.descontos
        ],
    }


def _cenario(c: Cenario) -> dict:
    return {"meses": c.meses, "juros": _reais(c.juros_centavos), "pago": _reais(c.pago_centavos)}


def _antecipacao(a: Antecipacao) -> dict:
    economia = a.juros_economizados_centavos
    return {
        "credor": a.credor,
        "saldo": _reais(a.saldo_centavos),
        "parcela": _reais(a.parcela_centavos),
        "juros_mensal_pct": float(a.taxa_mensal_percentual),
        "taxa_informada": a.taxa_informada,
        "como_esta": _cenario(a.como_esta),
        "com_antecipacao": None if a.com_antecipacao is None else _cenario(a.com_antecipacao),
        "extra_mensal": _reais(a.extra_mensal_centavos),
        "valor_unico": _reais(a.valor_unico_centavos),
        "economia_juros": None if economia is None else _reais(economia),
        "meses_a_menos": a.meses_a_menos,
        "a_cada_100": _cenario(a.a_cada_100),
    }


def _folego(f: Folego) -> dict:
    s = f.situacao
    return {
        "caixa": _reais(s.caixa_centavos),
        "essencial": _reais(s.essencial_centavos),
        "parcela_do_seguro": _reais(s.parcela_do_seguro_centavos),
        "parcelas_do_seguro": s.parcelas_do_seguro,
        "meses": float(f.meses),
        "passa_do_teto": f.passa_do_teto,
        "reavaliar_no_mes": f.reavaliar_no_mes,
        "sai_antes": _reais(f.sai_do_guardado_antes_centavos),
        "sai_depois": _reais(f.sai_do_guardado_depois_centavos),
    }


def _minimo(m: SimulacaoDoMinimo) -> dict:
    return {
        "fatura": _reais(m.fatura_centavos),
        "minimo": _reais(m.minimo_centavos),
        "minimo_informado": m.minimo_informado,
        "taxa_anual_pct": float(m.taxa_anual_pct),
        "referencia": f"{m.referencia:%m/%Y}",
        "no_rotativo": _reais(m.no_rotativo_centavos),
        "juros_do_mes": _reais(m.juros_do_mes_centavos),
        "proxima": _reais(m.proxima_centavos),
        "teto_juros": _reais(m.teto_dos_juros_centavos),
        "maximo_total": _reais(m.maximo_total_centavos),
        "meses_ate_teto": m.meses_ate_o_teto,
    }


def _troca(t: Troca) -> dict:
    condicao = t.se_o_limite_voltar
    return {
        "dividas": [
            {
                "credor": d.credor,
                "saldo": _reais(d.saldo_centavos),
                "mensal": _reais(d.mensal_centavos),
                "so_juros": d.so_juros,
            }
            for d in t.dividas
        ],
        "mensal_hoje": _reais(t.mensal_hoje_centavos),
        "valor": _reais(t.novo.valor_centavos),
        "parcela": _reais(t.novo.parcela_centavos),
        "meses": t.novo.meses,
        "juros_mensal_pct": float(t.novo.juros_mensal_percentual),
        "taxa_informada": t.novo.taxa_informada,
        "diferenca_mensal": _reais(t.diferenca_mensal_centavos),
        "juros_novo": _reais(t.novo.juros_centavos),
        "juros_no_prazo_hoje": _reais(t.no_prazo.juros_centavos),
        "ainda_deve_no_prazo": _reais(t.no_prazo.ainda_deve_centavos),
        "meses_pagando_o_mesmo": t.pagando_o_mesmo.meses if t.pagando_o_mesmo else None,
        "limite_novo": _reais(condicao.limite_novo_centavos) if condicao else None,
        "mensal_se_voltar": _reais(condicao.mensal_centavos) if condicao else None,
        "divida_se_voltar": _reais(condicao.divida_total_centavos) if condicao else None,
    }


def _gastos(g: MaioresGastos) -> dict:
    return {
        "meses": list(g.meses),
        "total_medio": _reais(g.total_medio_centavos),
        "categorias": [
            {"nome": c.nome, "media_mensal": _reais(c.media_mensal_centavos), "essencial": _reais(c.essencial_centavos)}
            for c in g.gastos
        ],
    }


def _reais(centavos: int) -> float:
    return centavos / 100


def _taxa(s: Serie) -> dict:
    formato = "%d/%m/%Y" if s.codigo in _SERIES_DIARIAS else "%m/%Y"
    return {
        "codigo": s.codigo,
        "nome": s.nome[:200],
        "valor": float(s.valor),
        "unidade": f"% {s.periodo}",
        "referencia": f"{s.data:{formato}}",
    }


def _divida(a: DividaAnalisada) -> dict:
    d = a.divida
    return {
        "credor": d.credor,
        "modalidade": d.modalidade.value,
        "saldo": _reais(d.saldo_centavos),
        # A taxa dos cálculos: a informada ou, sem ela, a média do Banco Central. Zero é "sem taxa".
        "cet_anual_pct": float(a.cet_usado or 0),
        "parcela_mensal": _reais(d.parcela_mensal_centavos or 0),
        "dias_atraso": d.dias_atraso,
        "essencial": d.servico_essencial,
        "saldo_original": None if d.saldo_original_centavos is None else _reais(d.saldo_original_centavos),
    }


def _comparativos(dividas: list[DividaAnalisada]) -> dict:
    """Só compara taxa que a pessoa (ou o banco) informou; com várias na mesma série, vale a mais cara."""
    comparativos: dict[str, dict] = {}
    maiores: dict[str, Decimal] = {}
    for a in dividas:
        cet, serie, media = a.divida.cet_anual, a.serie, a.media_bcb_anual
        if cet is None or serie is None or media is None or serie.codigo not in _SERIES_COMPARADAS:
            continue
        if serie.codigo in maiores and cet <= maiores[serie.codigo]:
            continue
        maiores[serie.codigo] = cet
        comparativos[serie.codigo] = {
            "serie": serie.nome,
            "cet_usuario_pct_aa": float(cet),
            "media_bcb_pct_aa": float(media),
            "diferenca_pp": float(round(cet - media, 2)),
            "referencia": f"{serie.data:%m/%Y}",
        }
    return comparativos


def _plano(avalanche: PlanoCalculado, bola: PlanoCalculado, dividas: list[DividaAnalisada]) -> dict:
    credor = {a.divida.id: a.divida.credor for a in dividas}

    def estrategia(plano: PlanoCalculado, nome: str, justificativa: str) -> dict:
        alocacao: dict[str, int] = {}
        for item in plano.ordem:
            quem = credor[item.divida_id]
            alocacao[quem] = alocacao.get(quem, 0) + item.pagamento_primeiro_mes_centavos
        return {
            "nome": nome,
            "ordem_credores": [credor[item.divida_id] for item in plano.ordem],
            "alocacao_mensal": {quem: _reais(v) for quem, v in alocacao.items()},
            "juros_12m_estimado": _reais(plano.simulacao.juros_centavos or 0),
            "justificativa": justificativa,
        }

    # A economia só existe quando as duas ordens chegam a quitar tudo.
    juros_a, juros_b = avalanche.simulacao.juros_centavos, bola.simulacao.juros_centavos
    economia = max(0, juros_b - juros_a) if juros_a is not None and juros_b is not None else 0
    return {
        "minimo_existencial_blindado": _reais(avalanche.minimo_existencial_centavos),
        "folga_para_acordos": _reais(avalanche.folga_mensal_centavos),
        "deficit_vital": _reais(avalanche.deficit_vital_centavos),
        "avalanche": estrategia(avalanche, "avalanche", "Serviço essencial atrasado e depois o maior CET."),
        "bola_de_neve": estrategia(bola, "bola_de_neve", "Serviço essencial atrasado e depois o menor saldo."),
        "estrategia_recomendada": "avalanche",
        "economia_estimada_juros": _reais(economia),
        "horizonte_economia": "até quitar tudo",
        "alerta_teto_rotativo_lei_14690": any(
            alerta.tipo == TipoAlerta.TETO_ROTATIVO for a in dividas for alerta in a.alertas
        ),
        "requer_repactuacao_lei_14181": avalanche.requer_repactuacao,
        "alertas": list(avalanche.alertas),
    }


def _apostas(r: ResumoDeApostas) -> dict:
    return {
        "total_apostado": _reais(r.apostado_centavos),
        "premios_recebidos": _reais(r.premios_centavos),
        "renda_no_periodo": _reais(r.renda_centavos),
        "apostas_de_madrugada": r.noturnas,
        "apostas_apos_receber": r.apos_receber,
        "valor_em_horario_de_risco": _reais(r.risco_centavos),
    }


def _simulacao(s: SimulacaoPedida) -> dict:
    inflacao = s.cenarios[0].inflacao_anual_percentual
    return {
        "aporte_mensal": _reais(s.aporte_mensal_centavos),
        "valor_inicial": _reais(s.valor_inicial_centavos),
        "inflacao_anual_pct": None if inflacao is None else float(inflacao),
        "cenarios": [
            {
                "meses": cenario.meses,
                "aportado": _reais(cenario.aportado_centavos),
                "classes": [
                    {
                        "classe": c.classe.value,
                        "nome": c.nome,
                        "liquido": _reais(c.liquido_centavos),
                        "poder_de_compra": None
                        if c.poder_de_compra_centavos is None
                        else _reais(c.poder_de_compra_centavos),
                    }
                    for c in cenario.classes
                ],
            }
            for cenario in s.cenarios
        ],
    }
