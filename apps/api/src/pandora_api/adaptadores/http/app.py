from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from pandora_api import __version__
from pandora_api.adaptadores.http.conteiner import Conteiner
from pandora_api.adaptadores.http.monitoramento import CABECALHO, registrar_monitoramento
from pandora_api.adaptadores.http.problemas import registrar_tratadores
from pandora_api.adaptadores.http.rotas import (
    apoio,
    chat,
    conta,
    cuidado,
    diagnostico,
    dividas,
    open_finance,
    pessoa,
    privacidade,
    raio_x,
    sistema,
    transicao,
    trilha,
)

DESCRICAO = """
API do PANDORA. Front, ingestão, modelos e agentes conversam por aqui.

- **Valores** em centavos inteiros. **Taxas** em decimal, enviadas como texto para não perder precisão.
- **Erros** em `application/problem+json`.
- **Limite** (429, com `Retry-After`): cadastro, login e rotas que chamam o modelo, por endereço de quem chama.
- **Cálculos** (dívidas, score, plano, previsão, reserva) são feitos por código determinístico e trazem o bloco
  `calculo` com os valores usados. Sem dado suficiente, a resposta é **409** dizendo o que informar.
- **Sem token**: `/trilha*`, que não guarda dado pessoal, e o aviso da Pluggy em `/webhooks/pluggy`.
- **Autenticação**: `POST /auth/sessoes` devolve um token; envie `Authorization: Bearer <token>`.
- **Transação**: esquema em **rascunho** (dataset da #51), a fechar com a ingestão (#57).
- **Extrato**: OFX, CSV, planilha XLSX ou PDF, ou direto do banco pelo Open Finance.
"""

TAGS = [
    {"name": "sistema"},
    {"name": "conta", "description": "Cadastro e sessão."},
    {"name": "privacidade", "description": "Consentimento e exclusão total (LGPD)."},
    {"name": "raio-x", "description": "Extratos, transações e Raio-X (#72)."},
    {"name": "open-finance", "description": "Conexão com bancos pelo agregador (Pluggy, ambiente de testes)."},
    {"name": "dividas", "description": "Mapa de dívidas, score, plano e dossiê (#65, #71, #72)."},
    {"name": "previsao", "description": "Previsão de caixa e orçamento pelo piso de renda (#84)."},
    {"name": "protecao", "description": "Apostas, lançamentos atípicos, travas e conferência de documentos."},
    {"name": "transicao", "description": "Saída do emprego: rescisão, FGTS, fôlego sem salário e decisões."},
    {"name": "perfil", "description": "Respostas da abertura e metas."},
    {"name": "apoio", "description": "Diário de humor (RF15), contato de confiança e Painel do Casal (RF16)."},
    {"name": "reserva", "description": "Reserva de emergência e perfil de investidor, educativos."},
    {"name": "chat", "description": "Elpis: agentes e RAG, com anexos e voz. Pede conta."},
    {"name": "trilha", "description": "Trilha de educação financeira, com fontes. Pública."},
]


def criar_app(
    conteiner: Conteiner,
    origens_cors: tuple[str, ...] = (),
    lifespan=None,
    origens_cors_regex: str | None = None,
) -> FastAPI:
    app = FastAPI(
        title="PANDORA API",
        version=__version__,
        description=DESCRICAO,
        openapi_tags=TAGS,
        lifespan=lifespan,
        # operationId = nome da função: vira o nome da operação nos tipos do front.
        generate_unique_id_function=lambda rota: rota.name,
    )
    app.state.conteiner = conteiner
    origens_regex = origens_cors_regex.strip() or None if origens_cors_regex else None
    if origens_cors or origens_regex:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(origens_cors),
            allow_origin_regex=origens_regex,
            allow_methods=["*"],
            allow_headers=["Authorization", "Content-Type", CABECALHO],
            expose_headers=[CABECALHO],
        )
    registrar_tratadores(app)
    registrar_monitoramento(app)  # por último: fica por fora de tudo e registra até o CORS
    app.include_router(sistema.router)
    app.include_router(conta.router)
    app.include_router(privacidade.router)
    routers = (
        raio_x.router,
        open_finance.router,
        dividas.router,
        diagnostico.previsao,
        diagnostico.protecao,
        transicao.router,
        pessoa.travas,
        apoio.contatos,
        apoio.diario,
        apoio.casal,
        cuidado.router,
        pessoa.perfil,
        pessoa.reserva,
        chat.router,
        chat.preparo,
        trilha.router,
    )
    for router in routers:
        app.include_router(router)
    return app
