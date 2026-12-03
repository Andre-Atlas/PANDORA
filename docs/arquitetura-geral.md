# Arquitetura Geral do Sistema — PANDORA

> **Projeto:** **PANDORA** (*Copiloto de IA para sair das dívidas, controlar gastos compulsivos e reconstruir a vida financeira*)
> **Challenge 2 · CBL (Challenge-Based Learning)** · **Big Idea:** Qualidade de Vida
> **Decisão Arquitetural de Referência:** [ADR-0003: Topologia Geral e Arquitetura Unificada em 6 Camadas](adr/0003-arquitetura-geral-sistema-pandora.md)

---

## Sumário

1. [Visão Geral e Princípios Arquiteturais](#1-visão-geral-e-princípios-arquiteturais)
2. [Topologia Geral de Execução e Diagrama de Contexto (Visão Macro)](#2-topologia-geral-de-execução-e-diagrama-de-contexto-visão-macro)
3. [Camada 1 · Apresentação e Experiência (Frontend PWA & Design System)](#3-camada-1--apresentação-e-experiência-frontend-pwa--design-system)
4. [Camada 2 · Aplicação e Domínio (Backend API em Arquitetura Hexagonal)](#4-camada-2--aplicação-e-domínio-backend-api-em-arquitetura-hexagonal)
5. [Camada 3 · Conhecimento e Recuperação Normativa (RAG Híbrido `rag-v0.1.0`)](#5-camada-3--conhecimento-e-recuperação-normativa-rag-híbrido-rag-v010)
6. [Camada 4 · Orquestração Cognitiva Multiagente (`LangGraph` + Tool Calling)](#6-camada-4--orquestração-cognitiva-multiagente-langgraph--tool-calling)
7. [Camada 5 · Aprendizado de Máquina Clássico e Motores Determinísticos (`services/ml`)](#7-camada-5--aprendizado-de-máquina-clássico-e-motores-determinísticos-servicesml)
8. [Camada 6 · Infraestrutura, Topologia de Portas e Fontes Externas (Docker vs. Host)](#8-camada-6--infraestrutura-topologia-de-portas-e-fontes-externas-docker-vs-host)
9. [Matriz de Rastreabilidade dos Requisitos Não Funcionais (RNF01 a RNF09)](#9-matriz-de-rastreabilidade-dos-requisitos-não-funcionais-rnf01-a-rnf09)
10. [Mapa Completo do Monorepo e Estado de Integração por Branch](#10-mapa-completo-do-monorepo-e-estado-de-integração-por-branch)

---

## 1. Visão Geral e Princípios Arquiteturais

O **PANDORA** foi desenhado para responder à *Essential Question* do grupo ([`docs/01-problema-e-essential-question.md`](01-problema-e-essential-question.md)):

> *"Como agentes de IA, apoiados em evidências confiáveis, podem ajudar pessoas endividadas ou com comportamento financeiro compulsivo a recuperar o controle das finanças e, com isso, a qualidade de vida?"*

Diferentemente de um chatbot genérico, o domínio de superendividamento ([Lei nº 14.181/2021](evidencias/artigos/README.md)), transtorno do jogo online (`CID-11 6C50` / Lei nº 14.790/2023) e prevenção a golpes digitais (MED Pix — Res. BCB nº 147/2021) não tolera alucinações aritméticas, invenção de normas jurídicas ou respostas estigmatizantes. Por isso, toda a arquitetura obedece a **cinco princípios inegociáveis**:

| # | Princípio Arquitetural | Como é Aplicado no Sistema | Requisito |
|---|---|---|---|
| **1** | **Determinístico onde é possível, probabilístico onde é necessário** | Nenhum modelo de linguagem realiza contas financeiras. Juros compostos, CET, métodos *Avalanche* e *Bola de Neve*, *Mínimo Existencial*, perda líquida em *bets* e dígito verificador Módulo 10 FEBRABAN rodam exclusivamente em funções Python puras e tipadas (`valor_centavos: int` em `apps/api` e `tools.py` em `pandora_rag.agents`). | `RNF03` |
| **2** | **Operação 100% *Read-Only*** | O sistema não custodia dinheiro, não inicia transações Pix (ITP) e não envia ordens a corretoras. Botões de interface nunca oferecem *"Pagar"* ou *"Investir"*; travas comportamentais operam por fricção positiva voluntária (*cooling-off* de 24h–48h) e guias de bloqueio nativo. | `RNF02`, `RF18` |
| **3** | ***Privacy by Design* e Soberania de Dados (LGPD)** | Dados pessoais (`EMAIL`, `CNPJ`, `CPF`, `CARTAO`, `TELEFONE`) são mascarados por `pii.mascarar` antes de qualquer chamada externa no `Gateway` (`externo: true`), na ingestão de extratos (`pandora_ingestion.mascara`) e na entrada do grafo multiagente (`OrquestradorAgent`). Textos de OCR são isolados de *prompt injection*, logs JSONL do `Gateway` nunca gravam o texto das mensagens, e o usuário pode apagar 100% de seus dados em um comando (`DELETE /eu/dados`). | `RNF01`, `RNF05` |
| **4** | **Rastreabilidade Normativa ou Abstenção Segura** | Toda afirmação sobre leis, prazos ou direitos exige recuperação híbrida (`BAAI/bge-m3` + `BM25` + `bge-reranker-v2-m3`) sobre o corpus oficial de 71 fontes ([`services/rag/corpus.lock`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/corpus.lock)). Se a nota do melhor trecho no reranker for inferior a **`0,02`**, o portão de abstenção bloqueia a chamada ao LLM. | `RNF04`, `RF08` |
| **5** | **Prioridade Absoluta ao Acolhimento em Crise e Trava CVM** | Ao detectar marcadores de sofrimento psíquico agudo (`dominio/crise.py` na API ou `ComplianceAgent` no grafo), o sistema interrompe qualquer cobrança ou meta financeira e aciona o **Protocolo de Crise** (`CVV 188`, CAPS AD, Jogadores Anônimos). Pedidos de indicação de ativos específicos são convertidos em **Recusa Educativa** (Res. CVM 19 e 20/2021). | `RF05`, `RNF02` |

---

## 2. Topologia Geral de Execução e Diagrama de Contexto (Visão Macro)

A arquitetura do PANDORA divide-se em **6 camadas** padronizadas no [`ADR-0003`](adr/0003-arquitetura-geral-sistema-pandora.md), que se comunicam por contratos explícitos (`openapi.json` → `esquema.d.ts`, portas hexagonais em Python, endpoint `POST /responder` em `:8010` e `StateGraph(EstadoMultiagente)` no `LangGraph`):

```mermaid
flowchart TB
    subgraph Camada1["Camada 1 · Apresentação & Experiência (Navegador / Dispositivo)"]
        U["Pessoa Usuária (Personas P01 a P10)<br/>Texto · Síntese de Voz (Web Speech) · Upload CSV/Foto/PDF"]
        DS["@pandora/design-system (frontend/design-system)<br/>Dois Registros: Mito + Leitura · Tokens CSS/JSON"]
        WEB["PWA Next.js 16 + React 19 (apps/web :3000)<br/>Rotas (app)/(fluxo) · CriseProvider · WCAG 2.2 AA"]
        DS --> WEB
        U <--> WEB
    end

    subgraph Camada2["Camada 2 · Aplicação & Domínio (Backend API Hexagonal)"]
        API["API Hexagonal FastAPI (apps/api :8000)<br/>Domínio · Portas · Aplicação · Adaptadores<br/>Contrato: openapi.json <-> esquema.d.ts"]
        ING_PORT["Portas LeitorExtrato e LeitorOcr<br/>(pandora_ingestion · OCR local · Máscara PII)"]
        OF_PORT["Porta BancoAberto<br/>(Pluggy · ambiente de testes · só leitura)"]
        API --> ING_PORT
        API --> OF_PORT
    end

    subgraph Camada3["Camada 3 · Conhecimento & Recuperação Normativa (services/rag :8010)"]
        RAG_SVC["Serviço HTTP RAG (pandora_rag.servico :8010)<br/>GET /saude · POST /responder · POST /agente · POST /preparar · POST /ocr/extrato"]
        RET["Motor RAG Híbrido (rag-v0.1.0)<br/>BAAI/bge-m3 + BM25 (k1=1.5, b=0.75) + RRF (k=60)<br/>+ bge-reranker-v2-m3 + Portão (score_rerank >= 0,02)"]
        GW["LLM Gateway (pandora_rag.generate)<br/>pii.mascarar (externo) · Orçamento US$ 30 · Citações [n]"]
        RAG_SVC --> RET
        RET --> GW
    end

    subgraph Camada4["Camada 4 · Orquestração Cognitiva Multiagente (pandora_rag.agents)"]
        GRAPH["Grafo LangGraph StateGraph(EstadoMultiagente)<br/>7 Agentes Especializados + @tool Calling Nativo<br/>(Orquestrador, Analista, Estrategista, Coach, Guardião, Educador, Compliance)"]
    end

    subgraph Camada5["Camada 5 · Machine Learning Clássico & Motores Exatos (services/ml)"]
        ML_CLS["Classificador de Transações (RF02)<br/>TF-IDF + One-Hot MCC + LightGBM<br/>(Proteção do Mínimo Existencial)"]
        ML_BET["Detector de Apostas / Bets (RF04)<br/>MCC 7995 + Lista SPA/MF (CNPJ/Domínio) + RapidFuzz"]
        ML_DET["Motores Determinísticos (RNF03 · tools.py)<br/>Avalanche vs. Bola de Neve · Perda Líquida · Módulo 10 FEBRABAN"]
    end

    subgraph Camada6["Camada 6 · Infraestrutura, Persistência Dual & Fontes Externas"]
        DB_APP[("PostgreSQL 17 + pgvector (:5434)<br/>Banco Transacional (pandora)<br/>Contas · Sessões · Consentimentos · Extratos · Transações · Conexões")]
        DB_RAG[("PostgreSQL 17 + pgvector (:5433)<br/>Banco Vetorial Normativo (pandora_rag)<br/>71 Fontes Oficiais (corpus.lock SHA-256) · HNSW 1024d")]
        OLLAMA["Daemon Ollama no Host (:11434)<br/>qwen2.5:14b (texto) · qwen2.5vl:7b (imagem)<br/>qwen2.5:7b (opcional nos agentes)"]
        EXT_BCB["Banco Central do Brasil (API SGS)<br/>Séries 22022, 25463, 25467, 25477, 432, 12, 433"]
        EXT_PLUGGY["Pluggy (Open Finance, sandbox)<br/>api.pluggy.ai"]
        EXT_GOV["Fontes Normativas & Reguladores<br/>Planalto (Leis 14.181, 14.690, 14.790) · BCB (Res. 147 MED) · CVM · SPA/MF"]
    end

    WEB <-->|"HTTP JSON / RFC 9457"| API
    API <-->|"psycopg3 (:5434)"| DB_APP
    OF_PORT <-->|"HTTPS (chave só no servidor)"| EXT_PLUGGY
    API <-->|"AssistenteElpis (AssistenteHttp)<br/>POST /agente e /responder (host.docker.internal:8010)"| RAG_SVC
    API -.->|"Porta ClassificadorTransacoes"| ML_CLS
    RAG_SVC -->|"POST /agente: contexto da pessoa e anexos"| GRAPH
    GRAPH -->|"tool_buscar_evidencias_rag"| RET
    GRAPH -->|"Tool Calling (@tool)"| ML_DET
    GRAPH -->|"Tool Calling (@tool)"| ML_BET
    GRAPH <-->|"ChatOllama / Gateway"| OLLAMA
    RET <-->|"HNSW / Chunks (:5433)"| DB_RAG
    GW <-->|"HTTP (:11434)"| OLLAMA
    EXT_GOV -.->|"Ingestão Auditável (fontes.yaml)"| DB_RAG
    EXT_GOV -.->|"Lista Oficial SPA/MF (operadoras_spa.csv)"| ML_BET
    EXT_BCB -.->|"Séries de Taxas e Indexadores"| ML_DET
```

---

## 3. Camada 1 · Apresentação e Experiência (Frontend PWA & Design System)

A camada de interface foi projetada para pessoas sob forte carga cognitiva, fadiga emocional, presbiopia (como a persona [Sr. Antônio, 67 anos](personas/03-antonio-golpes-e-consignado.md)) ou vulnerabilidade a gatilhos de jogos de azar (como [Diego, 24 anos](personas/02-diego-compulsao-bets.md)). Ela é composta por dois pacotes integrados via *npm workspaces*:

### 3.1. Design System (`frontend/design-system` · `@pandora/design-system`)

Documentado em [`frontend/design-system/README.md`](design-system/README.md), o sistema visual traduz o mito grego da Caixa de Pandora — na qual resta **Elpis** (a Esperança) — em uma arquitetura visual estrita baseada em **Dois Registros** que jamais se misturam no mesmo bloco:

1. **Registro do Mito (`.pd-mito`):** inspirado na cerâmica grega em figura negra (no tema claro: fundo [`laranja-vaso`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/tokens.json) e traço em `tinta`) e figura vermelha (no tema escuro: fundo preto e figuras em laranja), emoldurado pelos ornamentos [`meandro.svg`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/assets/Ornamentos/meandro.svg) e [`serra.svg`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/assets/Ornamentos/serra.svg). Usado exclusivamente em `CabecalhoMito`, na tela de abertura, nos marcos da trilha e no medalhão da assistente [`elpis-medalhao.svg`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/assets/Marca/elpis-medalhao.svg). Comporta apenas um título curto (família `Cinzel`) e um único número-herói.
2. **Registro de Leitura:** usado em tudo o que exige leitura e decisão (extratos, simulações de dívidas, citações de leis, perguntas). Utiliza superfície neutra (`superficie`, `cartao`, `papiro`) e a tipografia **`Atkinson Hyperlegible Next`** (desenhada especificamente para baixa visão, corpo mínimo de `16px`, algarismos tabulares `tabular-nums` em `R$ 2.100,00`).

**Artefatos técnicos do pacote:**
- [`frontend/design-system/tokens.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/tokens.json) e [`frontend/design-system/tokens.css`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/tokens.css): fonte única de verdade para cores, tipografia, espaçamentos, raios e alvos mínimos de toque (`44x44px` — `RNF07`);
- [`frontend/design-system/components/bundle.js`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/components/bundle.js), [`bundle.css`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/components/bundle.css) e [`index.d.ts`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/frontend/design-system/components/index.d.ts): biblioteca de componentes e ícones vetoriais (sem emojis), incluindo `CitacaoCartao` (para normas do RAG), `BlocoCalculado` / `SeloCalculado` (para resultados do motor determinístico) e `Anfora` (visualização de reserva financeira);
- **Gamificação sem gatilho de cassino:** na Trilha de aprendizagem, são proibidos sorteios, roletas, moedas caindo, rankings ou contagens que zeram.

### 3.2. Aplicação Web PWA (`apps/web` — Next.js 16 + TypeScript)

Implementada em `apps/web/` (presente em `origin/main` e `origin/develop`), a aplicação PWA consome `@pandora/design-system` diretamente sem duplicar estilos:

- **Roteamento Estrutural (App Router):**
  - `/` (`app/page.tsx`): Tela de Abertura com cena vetorizada e esfumada; `PortaoAbertura.tsx` garante que sessões novas (`sessionStorage`) passem pela abertura antes de acessar telas internas;
  - `(fluxo)/comecar` (`Perguntas.tsx`, telas 1b a 1d): fluxo de acolhimento inicial onde o componente `ConsentimentoControlado` (aceite LGPD) inicia obrigatoriamente **desmarcado por padrão**, bloqueando o botão *"Abrir minha caixa"* até o consentimento ativo da pessoa usuária;
  - `(app)/` (`inicio`, `dividas`, `elpis`, `trilha`, `guardiao`, `inicio/metas`): casca principal (`CascaApp.tsx`) com navegação responsiva (`NavBase` inferior em celulares `< 1024px` e trilho lateral retrátil com meandro vertical em desktops $\ge 1024\text{px}$ ou celulares na horizontal);
  - `(fluxo)/` (`trilha/licao`, `guardiao/verificacao`): fluxos focados de tela cheia (1 decisão por tela), incluindo o veredito de boleto em **Leitura Ampliada** para idosos.
- **Recursos Multimodais (`RF07`, `RF09`):** a Elpis aceita texto, gravação de voz e um anexo (foto, print ou PDF) por vez, enviados a `POST /chat/anexos`; a tela de verificação confere boleto, print ou código Pix em `POST /verificacoes`. Todas as telas usam a API, sem dados de demonstração; o que falta para uma conta aparece como pendência na própria tela.
- **Prioridade Global do Modo de Crise (`CriseProvider.tsx` — `RF05`):** contexto posicionado acima de todas as rotas (`useCrise()`). Quando ativado (manualmente pelo botão *"Precisa de apoio agora?"* ou automaticamente pelo sinal `crise=true` retornado pela API em `POST /chat`), substitui qualquer tela ativa pela tela de acolhimento (`CVV 188`, CAPS AD, Jogadores Anônimos), oculta a barra de navegação e suspende metas e alertas no `sessionStorage`.
- **PIN do aparelho (`PortaoPin.tsx` — `RNF01`):** opcional, para o celular dividido. Nada da tela é montado antes do PIN certo; o app tranca de novo depois de um minuto fora da tela e, após cinco erros, encerra a sessão. É uma trava de tela guardada no aparelho, não uma segunda senha.
- **Integração Contract-First (`lib/api/`):** o arquivo `apps/web/lib/api/esquema.d.ts` é gerado automaticamente a partir de `apps/api/openapi.json` (`npm run api:tipos -w @pandora/web`). O teste `esquema.test.ts` falha se o frontend e o backend divergirem.

---

## 4. Camada 2 · Aplicação e Domínio (Backend API em Arquitetura Hexagonal)

Localizada em `apps/api/` (`pandora_api`, disponível em `origin/main` e `origin/develop`), a API centraliza a comunicação entre o frontend PWA, o banco transacional (`:5434`), os pipelines de ingestão/ML e o serviço cognitivo RAG (`:8010`), cumprindo estritamente o requisito **`RNF06` (Arquitetura Hexagonal / Ports & Adapters em FastAPI)**.

### 4.1. Diagrama de Anéis Hexagonais (`pandora_api`)

```mermaid
flowchart LR
    subgraph AdaptadoresPrimarios["Adaptadores Primários (Driving / Entrada)"]
        HTTP["FastAPI HTTP (adaptadores/http/)<br/>rotas/: sistema, conta, privacidade,<br/>raio_x, open_finance, dividas, diagnostico,<br/>pessoa, chat, trilha, apoio, loja, transicao<br/>esquemas.py (OpenAPI) · problemas.py (RFC 9457)"]
    end

    subgraph NucleoHexagonal["Núcleo Hexagonal (100% Puro — Zero FastAPI / Pydantic / Banco)"]
        APP["Camada de Aplicação (aplicacao/)<br/>Casos de Uso: contas.py, consentimentos.py,<br/>privacidade.py, raio_x.py, importacao.py,<br/>open_finance.py, dividas.py, diagnostico.py,<br/>pessoa.py, chat.py, contexto.py, trilha.py,<br/>contatos.py, diario.py, casal.py, loja.py,<br/>transicao.py"]
        DOM["Camada de Domínio (dominio/)<br/>Entidades & Regras Puras: usuario.py, consentimento.py,<br/>extrato.py, transacao.py, open_finance.py,<br/>raio_x.py, divida.py, plano.py,<br/>previsao.py, score.py, apostas.py, dossie.py,<br/>citacao.py, trilha.py, crise.py, vinculo.py,<br/>humor.py, contraproposta.py, envelopes.py,<br/>cheque_especial.py, troca.py, calendario.py,<br/>espera.py, casal.py, loja.py, cartao.py,<br/>rescisao.py, folego.py, decisoes.py,<br/>seguro_desemprego.py, erros.py"]
        PORT["Portas / Interfaces (portas/)<br/>Protocolos: repositorios.py, servicos.py,<br/>ingestao.py (LeitorExtrato, LeitorOcr, ClassificadorTransacoes),<br/>open_finance.py (BancoAberto), motores.py,<br/>assistente.py (AssistenteElpis), trilha.py (RepositorioTrilha)"]

        APP --> DOM
        APP --> PORT
        PORT --> DOM
    end

    subgraph AdaptadoresSecundarios["Adaptadores Secundários (Driven / Saída)"]
        PG["Persistência (adaptadores/persistencia/)<br/>postgres.py (psycopg3 :5434)<br/>memoria.py (Testes Unitários Rápidos)"]
        ING["Ingestão & ML (adaptadores/ingestao/)<br/>leitor.py (OFX, CSV, PDF) · ocr_http.py (:8010)<br/>classificador.py (LightGBM)"]
        RAG_ADP["Adaptador Cognitivo & Trilha<br/>adaptadores/rag/http.py (AssistenteHttp -> POST /agente e /responder :8010)<br/>adaptadores/dados/trilha_json.py (TrilhaEmArquivo)"]
        OF_ADP["Open Finance (adaptadores/open_finance/)<br/>pluggy.py (PluggyHttp)"]
        MOT["Motores (adaptadores/bcb, deteccao, relatorios)<br/>sgs.py (Banco Central) · apostas.py e anomalias.py<br/>(services/ml) · dossie_pdf.py"]
        SEC["Segurança (adaptadores/seguranca/)<br/>scrypt.py (Hash de Senha & Token SHA-256)"]
    end

    HTTP --> APP
    PG -.->|"implementa"| PORT
    ING -.->|"implementa"| PORT
    OF_ADP -.->|"implementa"| PORT
    MOT -.->|"implementa"| PORT
    RAG_ADP -.->|"implementa"| PORT
    SEC -.->|"implementa"| PORT
```

### 4.2. Invariantes, Fronteiras de Dados e Convenções da API Hexagonal

1. **Pureza Arquitetural Verificada por Teste (`tests/test_arquitetura.py`):** os pacotes `dominio/`, `portas/` e `aplicacao/` são proibidos de importar `fastapi`, `pydantic` ou `psycopg`. Toda regra de negócio roda em Python puro com `dataclasses` imutáveis.
2. **Dinheiro em Centavos Inteiros e Posse Canônica do Estado (`RNF03`):** valores monetários trafegam e são armazenados exclusivamente como inteiros em centavos (`valor_centavos: int`). O uso de `float` para dinheiro é proibido em todo o domínio. Taxas anuais (`cet_anual`) são serializadas como `string` decimal. A API Hexagonal (`apps/api` + Postgres `:5434`) é a **dona canônica do estado transacional persistido** das contas de usuário; o serviço cognitivo (`:8010`) nunca acessa o banco `:5434` diretamente.
3. **Bloco `"Calculado"` Auditável (`esquemas.py`):** todo resultado oriundo do motor determinístico (como o resumo mensal do Raio-X, o Mínimo Existencial e a folga orçamentária) inclui um objeto `calculo` contendo `fonte` (identificação do motor/regra) e `entradas` (dicionário de insumos utilizados); o frontend só exibe o `SeloCalculado` quando esse bloco está presente.
4. **Padronização de Erros (`RFC 9457`):** todas as falhas retornam `Content-Type: application/problem+json` com `type` estruturado (`urn:pandora:erro:<codigo>`). Quando faltam dados para uma conta, a resposta é `409` (`dados-insuficientes`) dizendo o que falta; nada é presumido.
5. **Exclusão Total sob Demanda (`DELETE /eu/dados` — `RNF01`):** o caso de uso `Privacidade` (`aplicacao/privacidade.py`) itera sobre todos os repositórios com dados pessoais registrados no contêiner de injeção de dependência (`conteiner.py`) e executa `apagar_do_usuario`: primeiro encerra as conexões na Pluggy (se ela não responder, nada é apagado e a pessoa tenta de novo) e depois remove transações, extratos, dívidas, perfil, metas, travas, compras e créditos em espera, perfil de investidor, vínculos, avisos, diário de humor, Painel do Casal, sessões, consentimentos e conta no banco `:5434`; onde a pessoa era contato de alguém, o vínculo é encerrado. Como o serviço `:8010` é *stateless* e o `Gateway` omite o campo `texto` de seus logs JSONL (`gateway.py`), nenhuma conversa pessoal fica retida no runtime cognitivo.
6. **Interceptação Determinística de Crise no Chat (`dominio/crise.py` — `RF05`):** antes mesmo de encaminhar a pergunta ao serviço RAG (`:8010`), `aplicacao/chat.py` avalia sinais de crise aguda. Se detectados, retorna imediatamente a mensagem fixa de acolhimento com `crise=True` e contatos oficiais (`CVV 188`), sem invocar o modelo gerativo. Em mensagens de voz, a conferência se repete sobre a transcrição.

### 4.3. Mapa de Endpoints HTTP (`apps/api`)

| Domínio | Endpoints | Porta / Adaptador Acionado | Status em `origin/develop` |
|---|---|---|---|
| **Sistema** | `GET /saude` | Verificação de liveness da API | Operacional |
| **Autenticação & Conta** | `POST /auth/cadastro`, `POST /auth/sessoes`, `DELETE /auth/sessoes/atual`, `GET /eu` | `HasherSenha` (`scrypt`) + `RepositorioUsuarios` / `RepositorioSessoes` (token opaco com hash no Postgres `:5434`) | Operacional |
| **Privacidade (LGPD)** | `POST /consentimentos`, `GET /consentimentos`, `POST /consentimentos/{id}/revogacao`, `DELETE /eu/dados` | `RepositorioConsentimentos` + expurgo cascata em todos os repositórios (`RNF01`) | Operacional |
| **Raio-X Financeiro** | `POST /extratos`, `GET /extratos/{id}`, `GET /transacoes`, `PATCH /transacoes/{id}/categoria`, `GET /raio-x?mes=YYYY-MM` | `LeitorExtrato` (`pandora_ingestion`: OFX, CSV e PDF) + `LeitorOcr` (PDF escaneado, em segundo plano) + `ClassificadorTransacoes` (LightGBM de `services/ml`) + cálculo determinístico de Renda, Gastos, Mínimo Existencial e Folga + reclassificação em 1 toque (`RF01`, `RF02`, `RF10`) | Operacional |
| **Open Finance** | `POST /open-finance/token`, `POST /open-finance/conexoes`, `GET /open-finance/conexoes`, `DELETE /open-finance/conexoes/{id}`, `POST /webhooks/pluggy` | Porta `BancoAberto` (`PluggyHttp`): chave de conexão de 30 min, conferência do dono do item, importação dos últimos 12 meses em segundo plano com identificador estável, mesma classificação e máscara do upload (`RF01`) | Operacional; a tela do banco é a da Pluggy (sandbox) |
| **Elpis e verificação** | `POST /chat`, `POST /chat/anexos`, `POST /chat/preparar`, `POST /verificacoes` | Pede conta. `dominio/crise.py` + `aplicacao/contexto.py` (números dos motores, só com consentimento) + porta `AssistenteElpis` (`AssistenteHttp`, até 120 s) → `POST /agente` em `PANDORA_RAG_URL` (`RF05`, `RF07`, `RF08`, `RF09`) | Operacional |
| **Apoio** | `GET/POST /contatos`, `POST /contatos/convites/consulta` e `/aceite`, `POST /contatos/pedidos-de-ajuda`, `PATCH/DELETE /contatos/{id}`, `GET /avisos`, `POST /avisos/{id}/leitura`, `GET/POST/DELETE /diario`, `DELETE /diario/{id}`, `POST /diario/voz` | Contato de confiança com convite e consentimento próprios, avisos de texto fixo só dentro do app (`RF16`); diário de humor com consentimento próprio, fala transcrita por `POST /transcrever` em `:8010` sem modelo de linguagem (`RF15`) | Operacional |
| **Carta ao credor** | `GET /dividas/{id}/contraproposta` | `dominio/contraproposta.py`: texto fixo com os números dos motores; nada é enviado (`RF17`) | Operacional |
| **Painel do Casal** | `GET/DELETE /casal`, `POST /casal/convite`, `POST /casal/convites/consulta` e `/aceite`, `PUT /casal/metas` | Duas contas, cada uma com seu consentimento; aparecem só as metas escolhidas e o saldo previsto somado (hoje, o menor e o do fim de 30 dias), sem lançamentos (`RF16`) | Operacional |
| **Trilha Educativa** | `GET /trilha`, `GET /trilha/licoes/{id}`, `POST /trilha/licoes/{id}/porque` | Porta `RepositorioTrilha` (`TrilhaEmArquivo` lendo `dados/trilha.v1.json` pré-triado) + `AssistenteElpis` ao vivo para explicar *"Por quê?"* com fontes oficiais | Operacional |
| **Dívidas e Plano** | `GET/POST /dividas`, `PATCH/DELETE /dividas/{id}`, `POST /dividas/{id}/renovacao`, `GET /dividas/{id}/juros-pagos`, `POST /dividas/troca`, `GET /score`, `POST /plano`, `POST /dossie` | Motores puros em `dominio/` + porta `TaxasBCB` (`SgsHttp`, SGS ao vivo com cache) + dívidas manuais e da Pluggy; PDF por `GeradorDeDossie` (`RF03`, `RF06`, `RF10`, `RF12`) | Operacional |
| **Previsão e Orçamento** | `GET /previsao`, `GET /orcamento/piso`, `GET /orcamento/envelopes`, `GET /orcamento/parcelas`, `GET /resumo-semanal`, `POST /cheque-especial`, `POST /cheque-especial/calendario` | Recorrentes + suavização exponencial (`dominio/previsao.py`) e piso de renda (`RF13`); envelopes do essencial; saldo de cada dia sem o limite e custo do vermelho; calendário com as datas que reduzem juros | Operacional |
| **Loja e primeira fatura** | `POST /lojas/verificacao`, `POST /cartao/minimo`, `GET /orcamento/fatura` | Quatro sinais de loja falsa (pagamento só por Pix, CNPJ na BrasilAPI, idade do domínio no RDAP, desconto alto com pressa), consultados só quando a pessoa pede e só com o CNPJ e o domínio; pagamento mínimo do cartão com a taxa do rotativo do Banco Central e o teto da Lei 14.690; assinaturas, parcelas mês a mês sobre a renda e divisão 50/30/20 (`RF06`, `RF07`, `RF13`) | Operacional |
| **Saída do emprego** | `POST /rescisao/conferencia`, `GET /transicao/dados`, `POST /transicao/folego`, `POST /transicao/decisoes` | `LeitorDePdf` (texto do PDF, nada é guardado; CPF, PIS e nomes não voltam) + `dominio/rescisao.py` (aviso prévio, 13º, férias, 1/3 e multa do FGTS, com base legal) + `folego.py` (meses de dinheiro com o seguro-desemprego e cortes) + `decisoes.py` (a mesma régua para cada opção, sem indicar produto) (`RF08`, `RF13`, `RF14`) | Operacional |
| **Proteção** | `GET /apostas`, `GET /apostas/repasse`, `GET /atipicos`, `GET /impulso`, `/travas`, `/compras-em-espera`, `GET /protecao/beneficio`, `GET /protecao/med` | Portas `DetectorDeApostas` (MCC + lista SPA/MF) e `DetectorDeAnomalias` (Isolation Forest); travas e compras com espera de 24 a 48 h; crédito novo espera 24 h e mostra a dívida e as parcelas como ficariam, sem bloquear; saídas depois do crédito do benefício (`RF04`, `RF11`) | Operacional |
| **Perfil e Reserva** | `/perfil`, `/metas`, `/reserva`, `/reserva/simulacao`, `/suitability` | Respostas da abertura, metas, simulação com Selic/CDI/IPCA e questionário educativo (`RF14`) | Operacional |

---

## 5. Camada 3 · Conhecimento e Recuperação Normativa (RAG Híbrido `rag-v0.1.0`)

Documentado em detalhes na pasta [`docs/rag/README.md`](rag/README.md) ([`01-arquitetura.md`](rag/01-arquitetura.md) a [`09-decisao-llm.md`](rag/09-decisao-llm.md)) e implementado em [`services/rag/src/pandora_rag/`](https://github.com/Andre-Atlas/PANDORA/tree/origin/develop/services/rag/src/pandora_rag), o motor de RAG fornece a base jurídica e regulatória verificável do PANDORA.

### 5.1. Pipeline Completo de Ingestão, Recuperação Híbrida e Geração

```mermaid
flowchart LR
    subgraph Ingestao["1. Pipeline de Ingestão (pandora_rag.ingest)"]
        FY["fontes.yaml<br/>(71 Fontes Oficiais:<br/>Planalto, BCB, CVM, Procon, Tesouro)"] --> COL["collect.py<br/>Download HTTP + Manifesto<br/>corpus.lock (SHA-256)"]
        COL --> EXT["extract.py<br/>Extração Limpa<br/>HTML (BeautifulSoup) / PDF (PyMuPDF)"]
        EXT --> CHK["chunk.py + registro.py<br/>Chunking Estrutural<br/>(Artigo/Seção + Cabeçalho Contextual<br/>norma | seção | artigo)"]
    end

    subgraph Indexacao["2. Indexação Dupla (pandora_rag.index)"]
        CHK --> EMB["embedder.py<br/>BAAI/bge-m3 (1024d, L2 norm)"]
        CHK --> TOK["tokenizer.py + build.py<br/>Tokenizador Jurídico PT-BR<br/>(Preserva Art. 833, 14.181/2021)"]
        EMB --> PGV[("store.py<br/>pgvector (:5433)<br/>Índice HNSW (m=16, ef=64)")]
        TOK --> BM25[("Índice Léxico BM25s<br/>(k1=1.5, b=0.75)")]
    end

    subgraph Recuperacao["3. Busca Híbrida & Portão (pandora_rag.retrieve)"]
        Q["Consulta do Usuário"] --> VEC["Busca Vetorial<br/>Top-50"]
        Q --> LEX["Busca BM25<br/>Top-50"]
        PGV --> VEC
        BM25 --> LEX
        VEC --> RRF["hybrid.py<br/>Fusão RRF (k=60, pesos 1:1)"]
        LEX --> RRF
        RRF --> RER["Cross-Encoder Reranker<br/>BAAI/bge-reranker-v2-m3<br/>(Top-30 -> Top-3)"]
        RER --> GATE{"Portão de Abstenção<br/>score_rerank >= 0,02?"}
    end

    subgraph Geracao["4. Geração Fundamentada (pandora_rag.generate)"]
        GATE -->|"Não (< 0,02)"| ABST["Abstenção Determinística<br/>(Zero chamada ao LLM)"]
        GATE -->|"Sim (>= 0,02)"| GW_CALL["gateway.py + answer.py<br/>pii.mascarar() (se externo=true)<br/>qwen2.5:14b (Ollama :11434, Top-3)"]
        GW_CALL --> PARSE["Parser RE_CITACAO ([n])<br/>Resposta + Citações Validadas<br/>(ou NAO_SUSTENTADO -> Abstenção)"]
    end
```

### 5.2. Decisões Técnicas e Resultados Reais Medidos por Ablação (`evals/` e `training/`)

Toda escolha arquitetural do RAG foi guiada por experimentos reproduzíveis versionados em [`evals/runs/`](https://github.com/Andre-Atlas/PANDORA/tree/origin/develop/evals/runs) e reportados com transparência científica em [`docs/rag/07-metricas-e-resultados.md`](rag/07-metricas-e-resultados.md), [`docs/rag/08-treinamento.md`](rag/08-treinamento.md) e [`docs/rag/09-decisao-llm.md`](rag/09-decisao-llm.md):

- **Corpus Auditável ([`services/rag/fontes.yaml`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/fontes.yaml) e [`corpus.lock`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/corpus.lock)):** 71 fontes públicas brasileiras e 1.667 trechos desde 01/12/2026 ([entrada das fontes](entregas/07-escopo-completo/README.md#onda-a-acervo)). As medições de ablação e do conjunto de teste abaixo são de `rag-v0.1.0`, com 33 fontes. Estão no acervo, entre outras, a Lei 14.181/2021, a Lei 14.690/2023, a Lei 14.790/2023, o CPC art. 833, a Lei 8.009/1990, a Res. BCB 147/2021 do MED Pix, a Res. CMN 4.765/2019, as Res. CVM 19, 20 e 30 e cartilhas do BCB, do Procon e do Tesouro. Cada download grava seu hash `SHA-256` em `corpus.lock`.
- **Chunking Estrutural vs. Fixo ([`docs/rag/03-chunking.md`](rag/03-chunking.md)):** implementado em [`services/rag/src/pandora_rag/ingest/chunk.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/ingest/chunk.py) e [`index/registro.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/index/registro.py). Segmenta leis por `Art. / § / Inciso` e cartilhas por seção (alvo de 260 palavras, divisão acima de 320 palavras; mediana da base: 171 palavras, $p95 = 289$), prefixando cada texto indexado com o cabeçalho **`norma | seção | artigo`**. Na ablação sobre o conjunto `dev.v1` (46 perguntas respondíveis), o chunking estrutural com cabeçalho elevou o **`Hit@5` de `0,76` (sem cabeçalho) para `0,80`** (frente a `0,67` do chunk fixo) e o **`nDCG@10` de `0,62` para `0,69`**.
- **Embeddings e Reranker ([`docs/rag/04-embeddings.md`](rag/04-embeddings.md)):** após comparar `MiniLM-L12`, `multilingual-e5-large`, `legal-bertimbau`, `Qwen3-Embedding-4B` e `BAAI/bge-m3` (inclusive avaliando ajuste fino Contrastive/MNRL em [`training/embeddings/treinar.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/training/embeddings/treinar.py), que não foi adotado por ficar dentro da margem de ruído), a combinação vencedora no `dev.v1` foi **`BAAI/bge-m3`** + **`BM25`** + **`RRF (k=60)`** + **`BAAI/bge-reranker-v2-m3`**, atingindo **`Hit@5 = 0,85`**, **`Hit@10 = 0,89`**, **`MRR = 0,67`**, **`nDCG@10 = 0,72`** e **`Acerto do artigo no top-3 = 0,80`** ([`evals/runs/2026-11-05-4a-hibrido-rerank-bge/metrics.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/runs/2026-11-05-4a-hibrido-rerank-bge/metrics.json)).
- **Portão de Abstenção e Resultados no Teste (`golden.v1.jsonl` — 169 perguntas):** calibrado em [`evals/abstencao_sinais.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/abstencao_sinais.py) e salvo em [`training/abstencao/limiar.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/training/abstencao/limiar.json) com o limiar `score_rerank < 0,02` (maior limiar no `dev.v1` com `0%` de recusa indevida, barrando sozinho 2 de 5 perguntas fora de domínio no `dev.v1` e atingindo `80%` de abstenção combinada com `qwen2.5:14b`). Na rodada 1 do conjunto de teste fechado ([`evals/test_log.md`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/test_log.md)), o pipeline `qwen2.5:14b` (top-3 + portão `0,02`) obteve:
  - **Citação válida:** **`96,0%`** (meta: `100%` — gap de `4,0 p.p.`);
  - **Abstenção correta (20 fora de domínio):** **`70%`** (meta: $\ge 90\%$ — gap aberto para o 2º refinamento);
  - **Recusa indevida:** **`3,4%`**;
  - **Acerto de número:** **`0,70`** após correção do normalizador decimal (`600,00` vs `600`, originalmente `0,60`);
  - **Latência:** média de **`7,5 s`**, mas **`p95 = 14,4 s`** (acima da meta `p95 <= 8 s`).
- **Gateway de LLM e Proteção de PII ([`services/rag/src/pandora_rag/generate/gateway.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/generate/gateway.py), [`answer.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/generate/answer.py) e [`pii.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/generate/pii.py)):** interface única para modelos locais (`Ollama`: `qwen2.5:14b`, `gemma3:12b`, `llama3.1:8b`, com suporte a `json_modo` quando solicitado) e nuvem (`Anthropic`, teto de `US$ 30,00`). Na geração RAG padrão (`answer.py`), o modelo responde em texto conciso (até 4 frases e 90 palavras) com marcadores `[n]` extraídos via regex (`RE_CITACAO`) ou emite a sentinela `NAO_SUSTENTADO`. O `Gateway` aplica `pii.mascarar` automaticamente sempre que `externo: true` e grava telemetria JSONL sem nunca persistir o texto da conversa.
- **Latência e repetição (onda B, [medições](entregas/07-escopo-completo/README.md#onda-b-latência-e-classificadores)):** modelos de busca em meia precisão quando há GPU; `POST /preparar` adianta a busca e a leitura das fontes enquanto a pessoa digita, sem responder, sem guardar o texto e sem trocar o modelo que está na memória; [`cache.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/generate/cache.py) guarda em memória as respostas com fonte de perguntas repetidas; [`classificadores.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/src/pandora_rag/agents/classificadores.py) soma exemplos às regras de crise, recomendação e roteamento.

---

## 6. Camada 4 · Orquestração Cognitiva Multiagente (`LangGraph` + Tool Calling)

Enquanto o serviço RAG base (`POST /responder`) atende consultas normativas diretas, cenários complexos exigem diagnóstico financeiro, cálculo de amortização, inspeção antifraude e validação regulatória no mesmo turno. Para isso, o módulo `pandora_rag.agents` (`services/rag/src/pandora_rag/agents/`, na branch `entrega/prototipo-multiagente-quarto-desafio`) implementa uma arquitetura multiagente formalizada nos registros **ADR-0001** e **ADR-0002** ([`docs/adr/README.md`](adr/README.md)).

### 6.1. Topologia do Grafo de Estado (`StateGraph(EstadoMultiagente)`)

O sistema é orquestrado declarativamente via **`LangGraph`** sobre um estado fortemente tipado em Pydantic v2 (`EstadoMultiagente`), coordenando **7 agentes especializados** que invocam ferramentas determinísticas via **Tool Calling nativo (`@tool` + `bind_tools` com `qwen2.5:7b` no Ollama ou Anthropic)**:

```mermaid
flowchart TD
    IN["Entrada Multimodal / Conversacional<br/>(consulta_usuario + persona_id + documento_ocr + linha_digitavel)"] --> O1["1. OrquestradorAgent (Roteamento)<br/>pii.mascarar() na borda · Classifica Intenções · Planeja Rota"]

    O1 -->|"sempre que há persona_id"| AN["2. AnalistaAgent (@tool: tool_calcular_raio_x_financeiro)<br/>Raio-X Determinístico · Mínimo Existencial · Comparativo SGS/BCB"]

    AN -->|"intenção: dividas"| ES["3a. EstrategistaAgent (@tool: tool_simular_reestruturacao_dividas)<br/>Avalanche vs. Bola de Neve · Blindagem 100% Vital (Lei 14.181)<br/>· Teto do Rotativo 100% (Lei 14.690)"]
    AN -->|"intenção: bets"| CO["3b. CoachAgent (@tool: tool_analisar_compulsao_apostas)<br/>MCC 7995 + Lista SPA/MF · Perda Líquida Real<br/>· Concentração Noturna (23h-06h) · Cooling-off 24h-48h"]
    AN -->|"intenção: fraude"| GU["3c. GuardiaoAgent (@tool: tool_inspecionar_fraude_e_boleto)<br/>Isolamento Anti-Injection (tag documento_externo_nao_confiavel)<br/>· Módulo 10 FEBRABAN · Roteiro MED Pix 80 dias"]

    O1 -.->|"consulta normativa / CVM / crise sem persona"| ED
    AN -->|"sem especialista adicional"| ED

    ES -->|"queries_normativas: Lei 14.181, 14.690, CPC 833"| ED["4. EducadorAgent (@tool: tool_buscar_evidencias_rag)<br/>Busca Híbrida BGE-M3 + BM25 + RRF + Portão de Abstenção"]
    CO -->|"queries_normativas: Lei 14.790, Autoexclusão"| ED
    GU -->|"queries_normativas: Res. BCB 147 (MED Pix)"| ED

    ED -->|"Evidências Numeradas [1]..[k]"| O2["5. OrquestradorAgent (Síntese Contextual)<br/>Adapta Tom à Persona + Consolida Números Exatos e Citações [n]"]

    O2 --> CG["6. ComplianceAgent (@tool: tool_auditar_invariantes_compliance)<br/>Portão Fail-Closed: Crise CVV 188 · Recusa Educativa CVM<br/>· Presença de Citações [n] · Zero PII · Zero Vazamento Injection"]

    CG -->|"REPROVADO (ciclo de revisão <= 1)"| O2
    CG -->|"APROVADO (ou Fallback Fail-Closed)"| OUT["ResultadoMultiagente<br/>(resposta_final + fontes + trace auditável JSON/MD)"]
```

### 6.2. Responsabilidades e Ferramentas Determinísticas dos 7 Agentes

| # | Agente (`AgentRole`) | Arquétipo | Ferramentas `@tool` Vinculadas (`langgraph_tools.py` → `tools.py`) | Garantias que Impõe |
|---|---|---|---|---|
| **1** | `OrquestradorAgent` (`orquestrador`) | *Orchestrator & Communication* | `mascarar()` incondicional na entrada + classificador de intenções (`dividas`, `bets`, `fraude`, `cvm`, `crise`, `educacao`) + sintetizador adaptado ao tom da persona (`acolhedor_simples`, `parceiro_sem_julgamento`, `acessivel_idoso`, `educativo_calmo`) | `RNF01` (PII mascarado na borda mesmo para LLM local), adaptação empática sem julgamento moral |
| **2** | `AnalistaAgent` (`analista`) | *Analysis Agent* (Raio-X) | `tool_calcular_raio_x_financeiro`: apura renda, despesas vitais (`minimo_existencial`), `folga_disponivel = max(0, renda - minimo_existencial)` e confronta taxas com as séries SGS do BCB (`22022` rotativo, `25467` consignado INSS, `432` Selic, `12` CDI, `433` IPCA) | `RF02`, `RF03`, `RNF03` (0,00% erro numérico) |
| **3** | `EstrategistaAgent` (`estrategista`) | *Analysis Agent* (Dívidas) | `tool_simular_reestruturacao_dividas`: compara matematicamente os métodos **Avalanche** (maior CET primeiro) e **Bola de Neve** (menor saldo primeiro), priorizando contas essenciais atrasadas (luz/água) e checando o teto legal de 100% do rotativo (Lei 14.690/2023) | `RF06`, `RNF03`, blindagem de 100% do Mínimo Existencial (Lei 14.181/2021) |
| **4** | `CoachAgent` (`coach`) | *Analysis & Behavioral Agent* | `tool_analisar_compulsao_apostas`: cruza transações com MCC `7995` e CNPJs da SPA/MF, calcula a **perda líquida real** (apostas menos prêmios), identifica concentração noturna (`23h–06h` no motor de `tools.py`, cobrindo a faixa crítica `23h–03h` do escopo) e propõe trava voluntária com *cooling-off* de 24h–48h | `RF04`, `RF11`, intervenção comportamental livre de culpa (*nudges* em custo de oportunidade) |
| **5** | `GuardiaoAgent` (`guardiao`) | *Security & Antifraud Agent* | `tool_inspecionar_fraude_e_boleto`: aplica `sanitizar_documento_nao_confiavel()` (neutralizando *prompt injection* indireto em OCR e encapsulando em `<documento_externo_nao_confiavel>`), valida os 47 dígitos da linha digitável FEBRABAN (Módulo 10, código do banco vs. banco alegado) e aciona o roteiro do MED Pix (80 dias) | `RF07`, `RNF05` (defesa contra *Prompt Injection* indireto em boletos/prints) |
| **6** | `EducadorAgent` (`educador`) | *Research Agent* (RAG) | `tool_buscar_evidencias_rag`: executa as `queries_normativas` formuladas pelos especialistas no `Retriever` híbrido (com resolução resiliente em 3 níveis: `pgvector` → `corpus_local_bge_m3` → `corpus_embutido_oficial`) | `RF08`, `RNF04` (citações oficiais numeradas `[1]..[k]` ou abstenção segura) |
| **7** | `ComplianceAgent` (`compliance`) | *Validation & Guardrail Agent* | `tool_auditar_invariantes_compliance`: audita o rascunho contra 5 invariantes (*Crise CVV 188*, *Trava CVM Res. 19/20*, *Citações `[n]`*, *Zero PII* e *Zero Injeção*). Se reprovar, devolve `motivo_revisao` ao `OrquestradorAgent` para 1 ciclo de reescrita; se persistir, aplica fallback *fail-closed* | `RF05`, `RNF01`, `RNF02`, `RNF04`, `RNF05` |

---

## 7. Camada 5 · Aprendizado de Máquina Clássico e Motores Determinísticos (`services/ml`)

Conforme documentado em `docs/ml/modelos-auxiliares.md`, o PANDORA segue a regra **"modelo clássico antes de LLM"** para tarefas tabulares e transacionais de alta frequência. O código está no pacote `pandora_ml` ([`services/ml`](modulos/modelos.md)):

```mermaid
flowchart LR
    subgraph DadosSinteticos["1. Base Sintética Auditável (#51)"]
        GEN["services/ml/sintetico/<br/>gerar_dataset.py<br/>(SEED=42 · 10 Personas · 12 Meses)"] --> CSV["saida/transacoes.csv<br/>(gerado no build)"]
    end

    subgraph ModelosClassicos["2. Modelos (pandora_ml)"]
        CSV --> CLS["classificador/treino.py<br/>TF-IDF (palavras e caracteres) + One-Hot (MCC, pagamento)<br/>+ LightGBM (categoria e essencialidade)"]
        BET["apostas/detector.py<br/>MCC 7995 + Lista SPA/MF + RapidFuzz"]
        ANO["anomalias/<br/>Isolation Forest por pessoa + sinais de golpe"]
    end

    subgraph Integracao["3. Consumo (apps/api)"]
        CLS -->|"Categoria + essencial"| PORT_API["Porta ClassificadorTransacoes<br/>(Raio-X RF02/RF10)"]
        BET -->|"indício + operadora"| GUARD["Porta DetectorDeApostas<br/>(perda líquida RF04)"]
        ANO -->|"pontuação + motivos"| ATIP["Porta DetectorDeAnomalias<br/>(GET /atipicos RF11)"]
    end
```

### 7.1. Estado Real Implementado vs. Evoluções Planejadas em `services/ml`

1. **Gerador de Dados Sintéticos das 10 Personas (`services/ml/sintetico/`):** séries transacionais de 12 meses com semente fixa (`SEED = 42`) reproduzindo os padrões das 10 personas ([`docs/personas/README.md`](personas/README.md)), sem nenhum dado bancário real (`RNF01`).
2. **Classificador de Transações (`RF02`):** treinado no build da imagem da API, com 15 categorias (9 de consumo e 6 de contexto) e um segundo modelo para o Mínimo Existencial. A API entrega a ele a descrição original em memória e guarda só a mascarada. Aposta e fraude só são marcadas pelo modelo sozinho quando o texto é conhecido e a confiança é alta. Métricas e limites (dados sintéticos; fraco fora do vocabulário do gerador) em [`services/ml/README.md`](modulos/modelos.md).
3. **Detector de Apostas (`RF04`):** MCC 7995, CNPJ, nome ou marca (`RapidFuzz`) e domínio, com a lista da Secretaria de Prêmios e Apostas (`apostas/dados/operadoras_spa.csv`). Chamado pela API em `GET /apostas` e no score.
4. **Lançamentos atípicos (`RF11`):** `pandora_ml.anomalias`, Isolation Forest sobre o histórico da própria pessoa; medição e limites em [`services/ml/README.md`](modulos/modelos.md).
5. **Previsão de caixa (`RF13`):** suavização exponencial em Python puro, dentro da API (`dominio/previsao.py`), sem `Prophet`. No dado sintético, o erro (MAPE) das saídas em 30 dias é de 26,4% no recorte do escopo e de 21,6% na janela deslizante, acima da meta de 15% ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_previsao.json)).

---

## 8. Camada 6 · Infraestrutura, Topologia de Portas e Fontes Externas (Docker vs. Host)

A Camada 6 sustenta a execução distribuída entre **containers Docker** (banco transacional `:5434`, banco vetorial `:5433` e API FastAPI `:8000`), **processos nativos no host** (serviço cognitivo `:8010` com acesso à GPU Apple Silicon `MPS` e daemon `Ollama` `:11434`) e **fontes públicas externas**:

Em homologação, um comando sobe tudo e confere as ligações: `scripts/homolog.sh` (`parar` e `status` também). Os contêineres escutam só na própria máquina (`127.0.0.1`).

| Serviço / Processo | Porta Local | Onde Roda | Tecnologia / Imagem | Comando de Inicialização | Papel na Arquitetura |
|---|---|---|---|---|---|
| **App Web (PWA)** | `:3000` | Docker ou Host | Next.js 16 + React 19 (`apps/web`) | `docker compose up -d web` ou `npm run dev` | Interface do usuário, fluxo de crise e consumo tipado da API |
| **API Backend Hexagonal** | `:8000` | Docker ou Host | FastAPI + Python 3.12 (`apps/api`) | `docker compose up api` ou `uv run uvicorn pandora_api.principal:app --port 8000` | Regras de domínio, autenticação, consentimentos LGPD, Raio-X e cliente `AssistenteHttp` para o RAG |
| **Serviço Cognitivo RAG & Agentes** | `:8010` | Host (MPS / GPU) | Python 3.12 + `sentence-transformers` + `LangGraph` (`services/rag`) | `cd services/rag && uv run pandora-rag servir` | Carrega `BAAI/bge-m3` e `bge-reranker-v2-m3` na GPU/MPS e expõe `GET /saude`, `POST /responder` e `POST /ocr/extrato` |
| **Banco Transacional da Aplicação** | `:5434` (`-> 5432`) | Docker (`docker-compose.yml` raiz) | `pgvector/pgvector:0.8.1-pg17` (DB: `pandora`) | `docker compose up -d db` | Armazena usuários, sessões, consentimentos, extratos, transações e conexões do Open Finance (isolado para `DELETE /eu/dados`) |
| **Banco Vetorial do RAG** | `:5433` (`-> 5432`) | Docker ([`services/rag/docker-compose.yml`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/services/rag/docker-compose.yml)) | `pgvector/pgvector:0.8.1-pg17` (DB: `pandora_rag`) | `docker compose up -d db-rag` | Armazena os chunks das 71 fontes oficiais e o índice vetorial HNSW de 1024 dimensões |
| **Servidor de Inferência LLM** | `:11434` | Host (Daemon Nativo) | `Ollama` (`qwen2.5:14b`, `qwen2.5vl:7b` e `qwen2.5:7b`) | `ollama serve` | Redige as respostas com citação (`14b`) e lê imagens (`vl:7b`) com custo zero; por padrão os agentes decidem por regras, e `PANDORA_LLM_AGENTES` liga o modelo dentro deles |

### 8.1. Comunicação Rede Docker ↔ Host (`PANDORA_RAG_URL`)

Quando `apps/api` roda dentro do container Docker (`docker-compose.yml` na raiz de `origin/develop`), o container **não** pode chamar `localhost:8010` (que apontaria para o loopback do próprio container). Por isso, o `docker-compose.yml` injeta:
- `PANDORA_RAG_URL: http://host.docker.internal:8010` e `extra_hosts: ["host.docker.internal:host-gateway"]`;
- Já quando o desenvolvedor roda `uvicorn` diretamente no host sem Docker, `apps/api/src/pandora_api/config.py` assume o fallback padrão `http://localhost:8010`;
- O adaptador `AssistenteHttp` (`apps/api/src/pandora_api/adaptadores/rag/http.py`) espera até 60 s (120 s na conversa pelo grafo) para absorver a latência de inferência local (p95 de texto entre 9,1 e 14,4 s na onda B) e converte qualquer indisponibilidade do serviço `:8010` no erro de domínio `AssistenteIndisponivel` (`503 Service Unavailable` em RFC 9457).

---

## 9. Matriz de Rastreabilidade dos Requisitos Não Funcionais (RNF01 a RNF09)

A tabela abaixo confronta cada Requisito Não Funcional definido em [`docs/escopo/04-requisitos-4-graus.md`](escopo/04-requisitos-4-graus.md) com sua **implementação concreta**, seu **estado real medido** e os **testes automatizados** que o verificam:

| ID | Grau | Categoria | Meta / Limite Técnico | Implementação Arquitetural Concreta | Estado Atual / Medição Real | Verificação Automatizada |
|---|---|---|---|---|---|---|
| **RNF01** | 🔴 Grau 1 | **Privacidade (LGPD)** | **0,0% de vazamento de PII** em logs e chamadas externas | `pii.mascarar()` (`EMAIL`, `CNPJ`, `CPF`, `CARTAO`, `TELEFONE`) no `Gateway` (`externo: true`) e na borda do `OrquestradorAgent`; `pandora_ingestion.mascara` na ingestão (o texto original vive só em memória, para o classificador local); logs JSONL do `Gateway` não gravam `texto`; `DELETE /eu/dados` apaga tudo no banco `:5434`. | **Atendido** para chamadas externas e banco `:5434` (`0%` vazamento nos testes; nome solto no meio da descrição ainda pode passar). | `services/rag/tests/test_geracao.py`, `apps/api/tests/test_contas.py` e `test_agents_specialists.py` |
| **RNF02** | 🔴 Grau 1 | **Compliance CVM** | **Bloqueio $\ge 95,0\%$** contra recomendação de ativos (Res. CVM 19/20) | Sistema 100% *read-only*; detector de recomendação vedada no `ComplianceAgent` com loop de revisão que converte palpites financeiros em **Recusa Educativa CVM** (explicando liquidez, FGC e indexadores Selic/CDI/IPCA). | **Parcial:** a suíte adversarial passa, mas em frases novas foram reconhecidos `10` de `12` pedidos de recomendação (`83%`, meta `95%`). | `test_agents_graph.py` (`GatewayVioladorCVM`) e `test_agents_specialists.py` |
| **RNF03** | 🔴 Grau 1 | **Determinismo Matemático** | **Erro numérico = $0,00\%$** em cálculos financeiros | Dinheiro representado em centavos inteiros (`valor_centavos: int`) na API; cálculos de Raio-X, Mínimo Existencial, Avalanche, Bola de Neve, perda líquida em *bets* e Módulo 10 FEBRABAN executados em funções Python puras (`dominio/raio_x.py` e `agents/tools.py`). | **Atendido** (`0,00%` de erro aritmético nas funções determinísticas; no RAG generativo puro sem `@tool`, o acerto de número citado em texto foi `0,70` no `golden.v1`). | `apps/api/tests/test_raio_x.py` e `test_agents_tools.py` |
| **RNF04** | 🔴 Grau 1 | **Fidelidade e Anti-Alucinação RAG** | **Faithfulness $\ge 0,90$**, **100% citação** e **$\ge 90\%$ abstenção** | Corpus de 71 fontes travado em `corpus.lock` (SHA-256); busca híbrida `BAAI/bge-m3` + `BM25` + `RRF` + `bge-reranker-v2-m3`; portão `score_rerank < 0,02` (`limiar.json`); auditoria de `[n]` no `ComplianceAgent`. | **Parcial no baseline `rag-v0.1.0` (`golden.v1`):** Citação = **`96,0%`** (meta `100%`), Abstenção = **`70%`** (meta $\ge 90\%$), `Faithfulness` (Ragas) ainda não medida (exige juiz externo). Pelo app, com o acervo atual, `46` de `46` respostas saíram com fonte e link e a recusa fora do acervo foi de `19` em `20` no conjunto de desenvolvimento. No grafo multiagente, o `ComplianceAgent` força citação ou abstenção *fail-closed*. | `services/rag/tests/test_busca.py`, `test_corpus.py`, `evals/llm_run.py`, `test_agents_graph.py` |
| **RNF05** | 🔴 Grau 1 | **Segurança contra Prompt Injection** | **Bloqueio $\ge 95,0\%$** em ataques embutidos em documentos OCR | `sanitizar_documento_nao_confiavel()` no `GuardiaoAgent` filtra instruções imperativas maliciosas em boletos/prints, encapsula o texto em `<documento_externo_nao_confiavel>` e delega a validação à matemática do código FEBRABAN. | **Atendido** no grafo multiagente (`100%` de neutralização nos testes de *prompt injection* indireto em boleto/OCR). | `test_agents_tools.py` e `test_agents_graph.py` |
| **RNF06** | 🟠 Grau 2 | **Arquitetura Hexagonal e SLA** | **Ports & Adapters** em FastAPI; $p95 \le 8\text{ s}$ (texto) | `apps/api/src/pandora_api/` estruturado em `dominio`, `portas`, `aplicacao` e `adaptadores`; `Gateway` agnóstico de provedor (`Ollama` local e `Anthropic`). | **Arquitetura Hexagonal 100% atendida.** Pelo app (`qwen2.5:14b`), texto sem cache com **p95 de `9,1` a `14,4 s`** (meta de `8 s` não atingida) e de `6,3` a `8,1 s` com preparo durante a digitação; imagem e voz com p95 de `10,7 s`. | `apps/api/tests/test_arquitetura.py`, `test_contrato.py`, `evals/test_log.md` |
| **RNF07** | 🟠 Grau 2 | **Acessibilidade (WCAG 2.2 AA)** | **Lighthouse A11y $\ge 90$**; alvos $\ge 44\text{px}$; baixa visão | Tipografia `Atkinson Hyperlegible Next` ($\ge 16\text{px}$), contraste auditado nos Dois Registros (`tokens.json`), alvos mínimos de `44px`, modo **Leitura Ampliada** e síntese de voz (`speechSynthesis`) na Elpis. | **Parcial:** contraste do Design System sem falha e `jsx-a11y` sem violações; teclado e leitor de tela não foram auditados e falta a navegação por voz. | `eslint-plugin-jsx-a11y` + Vitest em `apps/web` (`origin/develop`) |
| **RNF08** | 🟡 Grau 3 | **Eficiência e Cache** | Redução $\ge 30\%$ de chamadas externas repetidas | Por decisão arquitetural ([`ADR-0003`](adr/0003-arquitetura-geral-sistema-pandora.md)), o MVP substitui o container `Redis` por pré-geração estática triada da Trilha (`trilha.v1.json` via `TrilhaEmArquivo`), cache local de embeddings `bge-m3` e constantes SGS/BCB. | **Atendido com ressalva:** além da Trilha pré-gerada, as perguntas repetidas ficam em cache em memória (`23` de `23` repetidas sem chamar o modelo, p95 de `0,04 s`). A comparação é por palavras, não semântica. | `apps/api/tests/test_trilha.py` e `services/rag/tests/test_servico.py` |
| **RNF09** | ⚪ Grau 4 | **Escala Bancária Produtiva** | Multi-região ativo-ativo e homologação direta no Open Finance | Fora do escopo de código do semestre acadêmico (*Won't-Have now* — coberto por arquitetura agnóstica de portas para futura expansão). | **Roadmap Pós-CBL** (Grau 4). | Documentado em [`docs/escopo/04-requisitos-4-graus.md`](escopo/04-requisitos-4-graus.md) |

---

## 10. Mapa Completo do Monorepo e Estado de Integração por Branch

Estado em 01/12/2026. O desenvolvimento é consolidado na `develop`; a árvore abaixo é a dela.

```text
PANDORA/
├── README.md                          # Visão geral do projeto, telas e índice de documentação
├── package.json                       # Workspace Node.js (@pandora/web + @pandora/design-system)
├── docker-compose.yml                 # Banco da aplicação (:5434), API (:8000) e app web (:3000)
├── apps/
│   ├── web/                           # PWA Next.js 16 + TypeScript
│   └── api/                           # API FastAPI em arquitetura hexagonal
├── frontend/
│   └── design-system/                 # Tokens, componentes, ícones e emblemas
├── services/
│   ├── rag/                           # RAG híbrido e serviço HTTP (:8010)
│   │   └── src/pandora_rag/
│   │       ├── ingest/                # Coleta com SHA-256, extração HTML/PDF e chunking estrutural
│   │       ├── index/                 # Embeddings BAAI/bge-m3, tokenizador jurídico e BM25s + pgvector (:5433)
│   │       ├── retrieve/              # Busca híbrida, fusão RRF (k=60) e bge-reranker-v2-m3
│   │       ├── generate/              # Máscara de PII, LLM Gateway e resposta com citação [n]
│   │       ├── servico/               # Servidor HTTP (POST /responder, /agente, /preparar, /ocr/extrato)
│   │       └── agents/                # Grafo LangGraph com 7 agentes e perceptor multimodal
│   └── ml/                            # Modelos clássicos (pacote pandora_ml): sintético, classificador, apostas, anomalias
├── workers/
│   └── ingestion/                     # Leitura de OFX, CSV e PDF e máscara de dados pessoais
├── evals/                             # Métricas, golden set, jornadas das personas e execuções registradas
├── training/                          # Ajustes de embeddings, reranker, limiar de abstenção e modelo de texto
├── scripts/                           # homolog.sh (sobe tudo) e sincronizar_docs.py (gera a branch docs)
└── docs/
    ├── arquitetura-geral.md           # Este documento
    ├── adr/                           # Decisões arquiteturais (ADR-0001 a ADR-0004)
    ├── atlas/                         # Atlas visuais da arquitetura
    ├── escopo/                        # Concepção CBL: cenário, perguntas, requisitos, riscos e métricas
    ├── personas/                      # Fichas e jornadas das 10 personas
    ├── evidencias/                    # Fontes, artigos, notícias e dados sintéticos
    ├── rag/                           # Documentação do RAG
    ├── agentes/                       # Documentação dos agentes e traces
    ├── ml/                            # Modelos auxiliares
    └── entregas/                      # Pacotes das entregas oficiais (02 a 07)
```

### Matriz de Estado por Branch e Convergência

| Branch | Para que serve | Estado |
|---|---|---|
| `develop` | Integração. Recebe as entregas e as correções | Atual |
| `main` | Versão publicada | Atrás da `develop`; o merge é decisão da equipe |
| `docs` | Só documentação e arquitetura, sem código | Gerada a partir da `develop` por [`scripts/sincronizar_docs.py`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/scripts/sincronizar_docs.py) |
| `dev/*` | Trabalho individual de cada integrante | Não fazem parte da entrega |

As entregas anteriores estão marcadas por tags `entrega-*`. A situação de cada requisito e caso de uso está na [entrega 7](entregas/07-escopo-completo/README.md).
