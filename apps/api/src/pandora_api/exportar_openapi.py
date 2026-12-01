"""Gera apps/api/openapi.json sem precisar de banco: `uv run python -m pandora_api.exportar_openapi`."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from pandora_api.adaptadores.http.app import criar_app
from pandora_api.adaptadores.http.conteiner import Agregador, Apoio, Financeiro, Motores, montar
from pandora_api.adaptadores.persistencia.memoria import (
    AvisosEmMemoria,
    CasaisEmMemoria,
    ConexoesEmMemoria,
    ConsentimentosEmMemoria,
    CustosDoCuidadoEmMemoria,
    DelegacoesEmMemoria,
    DiarioEmMemoria,
    DividasEmMemoria,
    EsperasEmMemoria,
    ExtratosEmMemoria,
    MetasEmMemoria,
    PerfisEmMemoria,
    SessoesEmMemoria,
    SuitabilityEmMemoria,
    TransacoesEmMemoria,
    TravasEmMemoria,
    UsuariosEmMemoria,
    VinculosEmMemoria,
)
from pandora_api.adaptadores.seguranca.scrypt import HasherScrypt, RelogioDoSistema
from pandora_api.portas.assistente import RespostaElpis

DESTINO = Path(__file__).resolve().parents[2] / "openapi.json"


class _SemAssistente:
    def responder(self, pergunta, contexto=None) -> RespostaElpis:
        raise NotImplementedError


class _SemIngestao:
    """Leitores e classificador não aparecem no contrato: nada aqui é chamado."""


class _SemMotor:
    """BCB, detectores e PDF não aparecem no contrato."""


class _SemTrilha:
    def etapas(self):
        return []


def gerar() -> str:
    conteiner = montar(
        UsuariosEmMemoria(),
        SessoesEmMemoria(),
        ConsentimentosEmMemoria(),
        HasherScrypt(),
        RelogioDoSistema(),
        timedelta(hours=1),
        _SemAssistente(),
        _SemTrilha(),
        Financeiro(ExtratosEmMemoria(), TransacoesEmMemoria(), _SemIngestao(), _SemIngestao(), _SemIngestao()),
        Agregador(ConexoesEmMemoria()),
        Motores(
            DividasEmMemoria(),
            PerfisEmMemoria(),
            TravasEmMemoria(),
            MetasEmMemoria(),
            EsperasEmMemoria(),
            SuitabilityEmMemoria(),
            _SemMotor(),
            _SemMotor(),
            _SemMotor(),
            _SemMotor(),
            _SemMotor(),
        ),
        Apoio(
            VinculosEmMemoria(),
            AvisosEmMemoria(),
            DiarioEmMemoria(),
            CasaisEmMemoria(),
            DelegacoesEmMemoria(),
            CustosDoCuidadoEmMemoria(),
        ),
    )
    return json.dumps(criar_app(conteiner).openapi(), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    DESTINO.write_text(gerar(), encoding="utf-8")
    print(f"OpenAPI escrito em {DESTINO}")
