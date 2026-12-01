# PANDORA: arquitetura e documentação

> Copiloto de IA para sair das dívidas, controlar gastos compulsivos e reconstruir a vida financeira.
> Challenge 2 · CBL · Big Idea **Qualidade de Vida** · Tema do grupo: **Finanças**.

Esta página é o índice da documentação do projeto. A branch `docs` guarda só documentação e é gerada a partir da `develop` por `scripts/sincronizar_docs.py`. O código fica na [`develop`](https://github.com/Andre-Atlas/PANDORA/tree/develop).

## Essential Question

> **Como agentes de IA, apoiados em evidências confiáveis, podem ajudar pessoas endividadas ou com comportamento financeiro compulsivo a recuperar o controle das finanças e, com isso, a qualidade de vida?**

## O problema em números

| Indicador | Valor | Fonte |
|---|---|---|
| Brasileiros inadimplentes | **81,7 milhões** (fev/2026) | [Serasa](https://www.serasa.com.br/imprensa/10-anos-do-mapa-de-inadimplencia/) |
| Famílias endividadas | **81,7%** (set/2026) | [CNC/Peic](https://portaldocomercio.org.br/acoes-institucionais/cnc-inadimplencia-e-endividamento-das-familias-brasileiras-recuam-em-setembro/) |
| Juros do rotativo do cartão | **435,9% a.a.** (fev/2026) | [Agência Brasil / BCB](https://agenciabrasil.ebc.com.br/economia/noticia/2026-03/juros-do-cartao-de-credito-pesam-mais-para-familias-em-fevereiro) |
| Pix para apostas online | **R$ 20,8 bilhões** em ago/2024 | [BCB, Estudo Especial 119/2024](https://www.bcb.gov.br/conteudo/relatorioinflacao/EstudosEspeciais/EE119_Analise_tecnica_sobre_o_mercado_de_apostas_online_no_Brasil_e_o_perfil_dos_apostadores.pdf) |
| Vítimas de golpes com Pix ou boleto | **24 milhões**, quase R$ 29 bi (jul/2024–jun/2025) | [Datafolha/FBSP](https://www12.senado.leg.br/radio/1/noticia/2025/08/18/mais-de-24-milhoes-de-pessoas-foram-vitimas-de-golpes-pelo-pix) |

## Arquitetura

| Documento | Conteúdo |
|---|---|
| [Arquitetura geral](docs/arquitetura-geral.md) | Visão em 6 camadas, portas, requisitos não funcionais |
| [Decisões arquiteturais (ADR)](docs/adr/README.md) | Registros de decisão |
| [Sistema multiagente](docs/agentes/README.md) | Agentes, responsabilidades, fluxo LangGraph e multimodal |
| [RAG híbrido](docs/rag/README.md) | Ingestão, chunking, embeddings, banco vetorial, golden set e métricas |
| [Modelos auxiliares](docs/ml/modelos-auxiliares.md) | Classificador, detector de apostas e demais modelos |

## Módulos

| Módulo | Documento |
|---|---|
| API (FastAPI hexagonal) | [api](docs/modulos/api.md) |
| Aplicação web (PWA) | [web](docs/modulos/web.md) |
| Ingestão de extratos | [ingestao](docs/modulos/ingestao.md) |
| Dados sintéticos | [dados-sinteticos](docs/modulos/dados-sinteticos.md) |
| Design system | [design system](docs/design-system/README.md) · [componentes](docs/design-system/componentes.md) |

## Projeto

| Documento | Conteúdo |
|---|---|
| [Problema e Essential Question](docs/01-problema-e-essential-question.md) | Contexto, stakeholders, personas e fontes |
| [Escopo (Markdown e PDF)](docs/escopo/README.md) | Cenário, requisitos RF/RNF, riscos, premissas e métricas |
| [Personas](docs/personas/README.md) | Fichas, dores e casos de uso |
| [Evidências](docs/evidencias/README.md) | Notícias, artigos e fontes de dados |

## Entregas

| Entrega | Documento |
|---|---|
| 02 · Base de conhecimento e protótipo RAG | [documento](docs/entregas/02-base-conhecimento-e-prototipo-rag/README.md) |
| 03 · LLM × RAG | [documento](docs/entregas/03-llm-x-rag/README.md) |
| 04 · Primeiro protótipo multiagente | [documento](docs/entregas/04-primeiro-prototipo-multiagente/README.md) |
| 05 · Agentes multimodais | [documento](docs/entregas/05-agentes-multimodais/README.md) |
| 06 · Homologação | [relatório](docs/entregas/06-homologacao/README.md) |
| 07 · Escopo completo | [cobertura](docs/entregas/07-escopo-completo/README.md) · [textos legais](docs/entregas/07-escopo-completo/textos-legais-para-revisao.md) |

## Telas

<table>
  <tr>
    <td align="center"><img src="docs/design-system/telas/tela-05.png" alt="Início (Raio-X)" width="200"><br><sub>Início (Raio-X)</sub></td>
    <td align="center"><img src="docs/design-system/telas/tela-06.png" alt="Dívidas" width="200"><br><sub>Dívidas</sub></td>
    <td align="center"><img src="docs/design-system/telas/tela-07.png" alt="Elpis: resposta com fonte" width="200"><br><sub>Elpis</sub></td>
    <td align="center"><img src="docs/design-system/telas/tela-12.png" alt="Guardião: golpes" width="200"><br><sub>Guardião</sub></td>
  </tr>
</table>
