"""Quando cada fonte deve ser recoletada e o agendador (APScheduler) que dispara isso sozinho.

Cada fonte tem a frequência do item do catálogo a que pertence (`alvos[].fonte_id`); fonte do corpus fora
do catálogo é tratada como `eventual`. O agendador acorda uma vez por dia e roda só as fontes devidas,
pelo histórico de execuções: reiniciar o serviço não perde nem repete a agenda.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from pandora_rag.agenda import registro as reg
from pandora_rag.agenda.orquestrador import FonteDesconhecida, Orquestrador
from pandora_rag.agenda.trava import JaEmExecucao

logger = logging.getLogger("pandora.agenda")

INTERVALO_DIAS: dict[str, int | None] = {
    "diaria": 1, "mensal": 30, "trimestral": 91, "semestral": 182, "anual": 365,
    "eventual": 7,  # muda por alteração legal: confere toda semana
    "estatica": None,  # não muda; só o webhook reprocessa
}
RETENTATIVA = timedelta(hours=24)
"""Depois de uma falha, tenta de novo no dia seguinte, não só quando a frequência vencer."""
FUSO = ZoneInfo("America/Sao_Paulo")


def frequencias(itens_do_catalogo, ids_do_corpus: set[str]) -> dict[str, str]:
    """fonte_id -> frequência. Fonte em mais de um item fica com a mais frequente."""
    freq = {i: "eventual" for i in ids_do_corpus}
    visto: dict[str, str] = {}
    for item in itens_do_catalogo:
        for alvo in item.alvos:
            if alvo.fonte_id in ids_do_corpus:
                atual = visto.get(alvo.fonte_id)
                menor = lambda f: INTERVALO_DIAS[f] if INTERVALO_DIAS[f] is not None else 10**6  # noqa: E731
                if atual is None or menor(item.frequencia) < menor(atual):
                    visto[alvo.fonte_id] = item.frequencia
    return {**freq, **visto}


def _quando(iso: str) -> datetime:
    t = datetime.fromisoformat(iso)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def devidas(freq: dict[str, str], execucoes: list[reg.Execucao], agora: datetime) -> list[str]:
    """Fontes cuja última coleta bem-sucedida é mais velha que a frequência (ou que nunca rodaram)."""
    por_fonte: dict[str, list[reg.Execucao]] = {}
    for e in execucoes:
        por_fonte.setdefault(e.fonte_id, []).append(e)
    saida = []
    for fonte_id, f in sorted(freq.items()):
        dias = INTERVALO_DIAS[f]
        if dias is None:
            continue
        historico = por_fonte.get(fonte_id, [])
        boas = [_quando(e.fim) for e in historico if e.resultado in (reg.ATUALIZADA, reg.SEM_MUDANCA)]
        tentativas = [_quando(e.fim) for e in historico if e.resultado == reg.FALHOU]
        if boas and agora - max(boas) < timedelta(days=dias):
            continue
        if tentativas and agora - max(tentativas) < RETENTATIVA and (not boas or max(tentativas) > max(boas)):
            continue
        saida.append(fonte_id)
    return saida


def rodar_devidas(orq: Orquestrador, freq: dict[str, str], agora: datetime | None = None,
                  caminho_registro=None) -> list[reg.Execucao]:
    """Roda a coleta das fontes devidas, uma a uma. A falha de uma não impede as outras."""
    agora = agora or datetime.now(timezone.utc)
    feitas: list[reg.Execucao] = []
    for fonte_id in devidas(freq, reg.ler(caminho_registro), agora):
        try:
            feitas.append(orq.reprocessar(fonte_id, reg.AGENDA))
        except JaEmExecucao:
            logger.info("%s já está em execução; fica para a próxima", fonte_id)
        except FonteDesconhecida:
            logger.warning("%s está no catálogo mas não no corpus", fonte_id)
    return feitas


def criar_agendador(
    orq: Orquestrador,
    frequencias_atuais: Callable[[], dict[str, str]],
    hora: int = 3,
    ao_atualizar: Callable[[], object] | None = None,
    gatilho=None,
):
    """Agendador em segundo plano: todo dia às `hora`h (Brasília) roda as fontes devidas.

    `ao_atualizar` é chamado se alguma fonte mudou (o serviço usa para recarregar o índice).
    `gatilho` existe para os testes trocarem o horário."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    def tarefa() -> None:
        feitas = rodar_devidas(orq, frequencias_atuais())
        logger.info("coleta agendada: %d fonte(s), %d atualizada(s)", len(feitas),
                    sum(e.resultado == reg.ATUALIZADA for e in feitas))
        if ao_atualizar and any(e.resultado == reg.ATUALIZADA for e in feitas):
            ao_atualizar()

    agendador = BackgroundScheduler(timezone=FUSO)
    agendador.add_job(tarefa, gatilho or CronTrigger(hour=hora, minute=0, timezone=FUSO), id="coleta-agendada",
                      max_instances=1, coalesce=True, misfire_grace_time=3600)
    return agendador
