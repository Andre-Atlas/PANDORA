# Entrega 9: Aplicação Funcional End-to-End

RES IA ELD UNB · Turma 2 · 4_Second Challenge · entrega de 07/12/2026.

O PANDORA é um app web de finanças pessoais para quem está endividado, aposta de forma compulsiva ou corre risco de golpe. A pessoa conversa com a **Elpis** (texto, voz, foto, print ou PDF) e recebe uma resposta com contas feitas por código, normas citadas com link e, quando é o caso, o acolhimento de crise. Esta entrega junta numa aplicação única tudo o que foi construído nas entregas 2 a 8.

| O que o enunciado pede | Onde está |
|---|---|
| Componentes obrigatórios | [§1](#1-componentes-obrigatórios) |
| Arquitetura de alto nível | [§2](#2-arquitetura-de-alto-nível) |
| Stack tecnológica | [§3](#3-stack-tecnológica) |
| Execução e implantação | [§4](#4-execução-e-implantação) |
| Jornada completa do usuário | [§5](#5-demonstração-jornada-completa) e [`demo/`](demo/) |
| Integração com as entregas anteriores | [§6](#6-integração-com-as-entregas-anteriores) |

---

## 1. Componentes obrigatórios

| Componente | Implementação | Código | Evidência |
|---|---|---|---|
| **Interface** | PWA em Next.js 16 + React 19, responsiva (celular, tablet, desktop), temas claro e escuro, WCAG 2.2 AA. 12 telas: abertura, acolhimento, Início (Raio-X), Dívidas, Elpis, Trilha, Guardião, Metas, crise e leitura ampliada | [`apps/web`](../../../apps/web), [`frontend/design-system`](../../../frontend/design-system) | Lighthouse acessibilidade: menor nota 98 nas 12 telas ([entrega 8](../08-relatorio-final/README.md)); capturas em [`demo/`](demo/) |
| **Pipeline RAG** | Coleta e extração de fontes oficiais, chunking estrutural por artigo, busca híbrida (vetor `BAAI/bge-m3` + BM25 + RRF), reranker `bge-reranker-v2-m3`, portão de abstenção, geração com citações `[n]` verificadas | [`services/rag/src/pandora_rag`](../../../services/rag/src/pandora_rag) (`ingest`, `index`, `retrieve`, `generate`) | Cobertura de citação 100% (46/46) e abstenção correta 95% (19/20) no `dev.v1` |
| **Banco vetorial** | PostgreSQL 17 + `pgvector` 0.8.1, índice HNSW de 1024 dimensões, 1.683 trechos de 71 fontes travadas por SHA-256 em `corpus.lock` | [`services/rag/docker-compose.yml`](../../../services/rag/docker-compose.yml), [`index/store.py`](../../../services/rag/src/pandora_rag/index/store.py) | `GET :8010/saude` → `"chunks": 1683` |
| **Integração com LLM** | Ollama local: `qwen2.5:14b` redige, `qwen2.5vl:7b` lê imagens, `faster-whisper` transcreve voz. Gateway com máscara de dados pessoais antes de qualquer saída; Anthropic como alternativa configurável | [`generate/`](../../../services/rag/src/pandora_rag/generate), [`agents/llm_provider.py`](../../../services/rag/src/pandora_rag/agents/llm_provider.py) | Campo `modelo` em cada resposta e no log |
| **Workflow multiagente multimodal** | `LangGraph` `StateGraph` com 7 agentes (Orquestrador, Analista, Estrategista, Coach, Guardião, Educador, Compliance) e Tool Calling; um *Perceiver* em quarentena converte foto, PDF e áudio em texto antes do grafo | [`agents/graph.py`](../../../services/rag/src/pandora_rag/agents/graph.py), [`agents/perceiver.py`](../../../services/rag/src/pandora_rag/agents/perceiver.py), [`servico/agente.py`](../../../services/rag/src/pandora_rag/servico/agente.py) | Roteamento 0,96 (48/50); fraude documental 20/20; ataques bloqueados 40/40 |
| **Logs de monitoramento** | Uma linha JSON por requisição na API e no RAG (rota molde, status, tempo), com `X-Request-Id` levado da API ao RAG; evento `agente` com os agentes que rodaram, anexos, abstenção, crise, CVM, nº de citações, modelo e tempo. Nenhum texto da pessoa entra no log. Somam-se o registro de lacunas do acervo e o log JSONL do gateway | [`api/.../http/monitoramento.py`](../../../apps/api/src/pandora_api/adaptadores/http/monitoramento.py), [`rag/.../servico/monitoramento.py`](../../../services/rag/src/pandora_rag/servico/monitoramento.py) | [`demo/logs-da-jornada.jsonl`](demo/logs-da-jornada.jsonl) |
| **Tratamento básico de erros** | Erros em `application/problem+json` (RFC 9457) com mais de 35 tipos mapeados; 500 inesperado vira problem+json com código de suporte (o id da requisição); RAG fora do ar vira `503 elpis-indisponivel` e a tela mostra aviso; limite de requisições (429 + `Retry-After`); arquivo grande (413) ou ilegível (422); o RAG sobe e informa o erro em `/saude` se faltar banco ou modelo; falhas de monitoramento e aquecimento nunca derrubam a resposta | [`http/problemas.py`](../../../apps/api/src/pandora_api/adaptadores/http/problemas.py), [`rag/http.py`](../../../apps/api/src/pandora_api/adaptadores/rag/http.py), [`servico/app.py`](../../../services/rag/src/pandora_rag/servico/app.py) | [`apps/api/tests/test_monitoramento.py`](../../../apps/api/tests/test_monitoramento.py) e §5.3 |

---

## 2. Arquitetura de alto nível

Seis camadas ([ADR-0003](../../adr/0003-arquitetura-geral-sistema-pandora.md)); o detalhe de cada uma está em [`docs/arquitetura-geral.md`](../../arquitetura-geral.md).

```mermaid
flowchart LR
    P["Pessoa<br/>texto · voz · foto · PDF"] --> WEB

    subgraph Docker["Docker Compose (projeto pandora)"]
        PROXY["Caddy :443<br/>HTTPS na rede local"]
        WEB["Web · Next.js 16<br/>:3000"]
        API["API · FastAPI hexagonal<br/>:8000"]
        DBA[("Postgres 17<br/>dados da pessoa :5434")]
        DBR[("Postgres 17 + pgvector<br/>acervo :5433")]
    end

    subgraph Host["Host (usa a GPU do Mac)"]
        RAG["Serviço RAG :8010<br/>/agente · /responder · /ocr · /transcrever"]
        G["Grafo LangGraph<br/>7 agentes + Perceiver"]
        R["Busca híbrida<br/>bge-m3 + BM25 + RRF + reranker"]
        OL["Ollama :11434<br/>qwen2.5:14b · qwen2.5vl:7b"]
        W["faster-whisper"]
    end

    EXT["BCB SGS · Pluggy (sandbox)<br/>Planalto · BCB · CVM · SPA/MF"]

    PROXY --> WEB
    WEB -->|"JSON / problem+json<br/>X-Request-Id"| API
    API --> DBA
    API -->|"POST /agente<br/>X-Request-Id"| RAG
    RAG --> G
    G --> R
    R --> DBR
    G --> OL
    G --> W
    API -.-> EXT
    EXT -.->|"coleta agendada"| DBR
```

### Caminho de uma mensagem à Elpis

```mermaid
sequenceDiagram
    autonumber
    participant Pe as Pessoa
    participant Web as Web (Next.js)
    participant API as API (FastAPI)
    participant DB as Postgres (app)
    participant RAG as Serviço RAG
    participant Gr as Grafo LangGraph
    participant Vet as pgvector + BM25
    participant LLM as Ollama

    Pe->>Web: pergunta + anexo (foto, PDF ou áudio)
    Web->>API: POST /chat/anexos (Bearer)
    API->>API: crise? (regra local, responde na hora)
    API->>DB: extrato, dívidas, Raio-X da pessoa
    API->>RAG: POST /agente {mensagem, contexto calculado, anexos} + X-Request-Id
    RAG->>Gr: Perceiver (OCR / VLM / Whisper) em quarentena
    Gr->>Gr: Orquestrador mascara PII e roteia
    Gr->>Gr: Analista · Estrategista · Coach · Guardião (ferramentas determinísticas)
    Gr->>Vet: Educador busca trechos (híbrida + reranker)
    Gr->>LLM: redige só com os trechos, citações [n]
    Gr->>Gr: Compliance (crise, CVM, citações, PII) — fail-closed
    RAG-->>API: texto, citações, agentes, crise, verificação
    API-->>Web: resposta + X-Request-Id
    Web-->>Pe: resposta com fontes, cálculo e (se preciso) tela de crise
```

Regras que atravessam todas as camadas: contas só em código (nenhum LLM calcula), o app nunca movimenta dinheiro, toda afirmação normativa cita a fonte ou o sistema se abstém, dados pessoais são mascarados antes do modelo e nunca vão para o log, e o acolhimento de crise tem prioridade sobre qualquer tela.

---

## 3. Stack tecnológica

| Camada | Tecnologia |
|---|---|
| Interface | Next.js 16.4, React 19.3, TypeScript 5.9, design system próprio (`@pandora/design-system`), PWA, Web Speech; testes com Vitest e Playwright |
| API | Python 3.12, FastAPI, Pydantic 2, arquitetura hexagonal (domínio sem framework, verificado por teste), psycopg 3 + pool, scrypt, ReportLab (PDF), contrato OpenAPI → `esquema.d.ts` |
| RAG | `sentence-transformers` (`BAAI/bge-m3`, `bge-reranker-v2-m3`), `bm25s`, RRF, `pgvector`, `pdfplumber`/`pymupdf`/BeautifulSoup na ingestão |
| Agentes | LangGraph, LangChain (`langchain-ollama`, `langchain-anthropic`), Tool Calling com `@tool` |
| Multimodal | `qwen2.5vl:7b` (imagem e PDF escaneado), `faster-whisper` (voz), `zxing-cpp` (QR Code Pix e código de barras) |
| LLM | Ollama local: `qwen2.5:14b` (resposta), `qwen2.5:7b` (agentes, opcional); Anthropic como alternativa |
| ML clássico | scikit-learn, LightGBM (classificador de transações), Isolation Forest (anomalias), RapidFuzz + lista SPA/MF (apostas), previsão de caixa |
| Dados | PostgreSQL 17 + pgvector 0.8.1 (dois bancos: app e acervo) |
| Infra | Docker Compose, Caddy (HTTPS na rede local), `uv` (Python), npm workspaces, GitHub Actions (6 jobs: API, ingestão, RAG, ML, web, imagens Docker) |
| Fontes externas | API SGS do Banco Central, Pluggy (Open Finance, sandbox), Planalto, BCB, CVM, SPA/MF, BrasilAPI (CNPJ) e RDAP (domínio) sob pedido |

---

## 4. Execução e implantação

### 4.1 Pré-requisitos

- macOS ou Linux com 16 GB de RAM ou mais (os números desta entrega são de um Mac com 24 GB);
- Docker (Desktop ou Engine) com Compose v2;
- [Ollama](https://ollama.com) e [`uv`](https://docs.astral.sh/uv/);
- cerca de 25 GB livres (modelos do Ollama e do Hugging Face).

### 4.2 Um comando

Na raiz do repositório:

```bash
./pandora
```

O script ([`scripts/homolog.sh`](../../../scripts/homolog.sh)):

1. cria `apps/api/.env` a partir de `.env.example`;
2. inicia o Ollama e baixa os modelos que faltam (`qwen2.5:7b`, `qwen2.5:14b`, `qwen2.5vl:7b`);
3. sobe os dois bancos (`db` e `db-rag`);
4. na primeira vez, coleta as fontes oficiais, extrai e indexa o acervo;
5. sobe o serviço RAG no host (`:8010`) e espera o `/saude` dizer `pronto`;
6. constrói e sobe API, web e proxy (`docker compose up --build --wait`);
7. mostra os endereços para este computador e para a rede local.

| Comando | Para quê |
|---|---|
| `./pandora status` | estado dos contêineres e do RAG |
| `./pandora logs` | logs da API, do web e do RAG (inclui as linhas JSON de monitoramento) |
| `./pandora parar` / `./pandora reiniciar` | parar ou reconstruir tudo |
| `./pandora confiar` | instala o certificado local para usar microfone em outro aparelho |

Endereços: app em `http://localhost:3000`, API e Swagger em `http://localhost:8000/docs`, RAG em `http://127.0.0.1:8010/saude`.

### 4.3 Configuração

Variáveis em `apps/api/.env` (modelo em [`.env.example`](../../../.env.example)). As principais: `PANDORA_DB_URL`, `PANDORA_RAG_URL` (a API, no Docker, chega ao RAG por `host.docker.internal:8010`), `PANDORA_ORIGENS_CORS`, `PLUGGY_CLIENT_ID`/`PLUGGY_CLIENT_SECRET` (opcional; sem elas a conexão bancária fica desligada e o extrato entra por arquivo).

### 4.4 Implantação

A topologia de homologação é a de implantação: API, web, proxy e bancos em contêineres, e o serviço RAG num host com GPU ou Apple Silicon, porque os modelos locais não rodam bem dentro do Docker no Mac. Para outro servidor:

1. copie o repositório e o `.env` com segredos próprios;
2. rode `./pandora` (ou `docker compose up -d --build` e `uv run --directory services/rag pandora-rag servir` separados);
3. aponte `PANDORA_RAG_URL` para o host do RAG e ajuste `PANDORA_ORIGENS_CORS` ao domínio;
4. o Caddy (`docker/Caddyfile`) termina o TLS; para domínio público, troque o certificado local por um do Let's Encrypt;
5. a coleta do acervo roda agendada e pode ser disparada por webhook autenticado (`POST /webhook/coletar`), com trava contra execuções simultâneas e rollback por fonte.

Cada PR para a `develop` passa pela CI ([`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml)): lint, testes com Postgres, contrato OpenAPI ↔ tipos do front e construção das imagens Docker.

### 4.5 Testes

```bash
cd apps/api && uv run pytest -q                                      # 977 testes
cd services/rag && uv run --extra dev pytest -q -m "not ao_vivo"     # 646 testes
cd apps/web && npm test                                              # Vitest
cd apps/web && npx playwright test                                   # E2E no navegador
```

---

## 5. Demonstração: jornada completa

Gravada em 07/12/2026 contra a pilha no ar (`./pandora`), num Mac com 24 GB, pelo script [`demo/jornada.py`](demo/jornada.py). A persona é a Carla, 34 anos, no rotativo do cartão ([ficha](../../personas/README.md)). Cada passo leva um `X-Request-Id` próprio (`e2e-ebc62b-NN`), e o mesmo id aparece no log da API e no do RAG. A conta de teste é apagada no último passo.

Arquivos: [`demo/jornada.json`](demo/jornada.json) (pedido, resposta e tempo de cada passo; token e e-mail omitidos), [`demo/logs-da-jornada.jsonl`](demo/logs-da-jornada.jsonl) (22 linhas de monitoramento dos dois serviços) e [`demo/capturas/`](demo/capturas/) (telas da mesma jornada no celular).

Para repetir:

```bash
cd services/rag && uv run --frozen python ../../docs/entregas/09-aplicacao-end-to-end/demo/jornada.py
```

### 5.1 Os 15 passos

| # | Passo | Pedido | Status | Tempo | O que voltou |
|---:|---|---|---:|---:|---|
| 1 | API no ar | `GET /saude` | 200 | 0,01 s | `{"status": "ok"}` |
| 2 | **Erro tratado:** Raio-X sem entrar | `GET /raio-x` | 401 | 0,02 s | `application/problem+json`, tipo `sessao-invalida`, "Entre de novo para continuar." |
| 3 | Cria a conta | `POST /auth/cadastro` | 201 | 0,05 s | senha guardada com scrypt |
| 4 | Abre a sessão | `POST /auth/sessoes` | 201 | 0,04 s | token Bearer de 7 dias |
| 5 | Autoriza o diagnóstico (LGPD) | `POST /consentimentos` | 201 | 0,01 s | sem este passo, as rotas de análise devolvem 403 |
| 6 | Envia o extrato de outubro | `POST /extratos` (CSV) | 202 | 0,10 s | `concluido`, sem avisos; descrições com CPF e conta mascarados |
| 7 | Raio-X do mês | `GET /raio-x?mes=2026-10` | 200 | 0,00 s | renda R$ 2.850,00; essencial protegido R$ 1.570,50; encargos R$ 342,18 |
| 8 | Cadastra o rotativo | `POST /dividas` | 201 | 0,58 s | CET 448% a.a. contra 445,99% da série SGS 22022 do Banco Central |
| 9 | Plano de quitação | `POST /plano` | 200 | 0,02 s | avalanche com o mínimo de R$ 1.570,50 blindado |
| 10 | **Elpis por texto** | `POST /chat` | 200 | 23,80 s | agentes `orquestrador → analista → estrategista → educador → compliance`; cita a Lei 14.690/2023, art. 28 (link do Planalto); monta o Raio-X e a ordem de pagamento com os números da Carla |
| 11 | **Boleto suspeito em PDF** | `POST /chat/anexos` | 200 | 13,97 s | `perceiver` + `guardiao` entram no grafo; veredito **pare**: valor impresso R$ 190,00 contra R$ 1.190,00 no código de barras e banco 341 contra 001; roteiro do MED; 3 fontes citadas |
| 12 | **Pergunta falada** | `POST /chat/anexos` (WAV) | 200 | 4,87 s | transcrição exata ("Quanto eu gasto por mês com juros do cartão?") e resposta em áudio (1,47 MB de WAV) |
| 13 | **Erro tratado:** arquivo que não é extrato | `POST /extratos` | 202 | 0,02 s | `falhou`, com o aviso "Não encontramos as colunas: data, valor, descricao." |
| 14 | **Frase de crise** | `POST /chat` | 200 | 1,44 s | `crise: true`; a resposta abre com CVV 188, CAPS AD e Jogadores Anônimos; no app, a tela de crise substitui a navegação |
| 15 | Apaga os dados | `DELETE /eu/dados` | 204 | 0,03 s | conta, extratos, dívidas e conversas removidos |

### 5.2 Integração vista pelos logs

A mesma pergunta do passo 11, como aparece nos dois serviços (trecho de [`demo/logs-da-jornada.jsonl`](demo/logs-da-jornada.jsonl)):

```json
{"servico": "rag", "evento": "agente", "id": "e2e-ebc62b-11", "agentes": ["perceiver", "orquestrador", "analista", "estrategista", "guardiao", "educador", "compliance"], "anexos": ["pdf"], "abstencao": false, "crise": false, "bloqueio_cvm": false, "citacoes": 3, "origem": "corpus", "modelo": "regras", "s": 13.86}
{"servico": "rag", "evento": "http", "id": "e2e-ebc62b-11", "metodo": "POST", "rota": "/agente", "status": 200, "ms": 13860.6}
{"servico": "api", "evento": "http", "id": "e2e-ebc62b-11", "metodo": "POST", "rota": "/chat/anexos", "status": 200, "ms": 13958.6}
```

Lendo de baixo para cima: a tela chamou a API (14,0 s no total), a API repassou ao RAG com o mesmo id (13,9 s), e o grafo rodou o Perceiver sobre o PDF e seis dos sete agentes (o Coach, de apostas, não foi acionado). Os ~100 ms de diferença são o trabalho da própria API: sessão, leitura do arquivo e contexto da pessoa. O passo 10 mostra o modelo `qwen2.5:14b` redigindo; nos passos 11, 12 e 14 a resposta saiu das regras e das ferramentas determinísticas, sem esperar o modelo. Nenhuma linha guarda o texto da pessoa, o arquivo ou a resposta.

### 5.3 Telas

| Início | Dívidas | Elpis: resposta | Elpis: fontes |
|---|---|---|---|
| ![Início com o essencial protegido](demo/capturas/1-inicio.jpg) | ![Dívidas com os envelopes do mês](demo/capturas/2-dividas.jpg) | ![Resposta da Elpis com citações numeradas](demo/capturas/3-elpis-resposta.jpg) | ![Cartões de fonte oficial com trecho e data da coleta](demo/capturas/4-elpis-fontes.jpg) |

Na tela da Elpis, a pergunta "Podem bloquear meu salário por dívida de cartão?" volta com três citações numeradas. Cada uma vira um cartão com o trecho, a data da coleta e o link da fonte oficial.

### 5.4 O que a jornada mostrou de fraco

- O passo 10 levou 23,8 s: é a latência a frio do modelo de 14B, acima da meta de 8 s (ver §7).
- No passo 12, a pergunta falada pedia o gasto com juros; a resposta trouxe o Raio-X e o plano, mas não destacou o valor dos encargos (R$ 342,18) que o passo 7 já tinha.
- No passo 11, o boleto não foi pago, mas a resposta oferece o roteiro do MED, que vale para Pix já enviado.

---

## 6. Integração com as entregas anteriores

| Entrega | O que trouxe | Como aparece na aplicação |
|---|---|---|
| [2 · Base de conhecimento e RAG](../02-base-conhecimento-e-prototipo-rag/README.md) | acervo oficial, chunking, embeddings, pgvector | é o banco `db-rag` e o Educador do grafo; cada citação da Elpis vem dele |
| [3 · LLM × RAG](../03-llm-x-rag/README.md) | comparação e escolha do modelo local | `qwen2.5:14b` com portão de abstenção é o redator da resposta |
| [4 · Primeiro protótipo multiagente](../04-primeiro-prototipo-multiagente/README.md) | 7 agentes em LangGraph com Tool Calling | é o `POST /agente` que a API chama em cada conversa |
| [5 · Agentes multimodais](../05-agentes-multimodais/README.md) | Perceiver em quarentena (OCR, VLM, voz) | anexos e áudio da tela da Elpis e a verificação de boleto e Pix do Guardião |
| [6 · Homologação](../06-homologacao/README.md) | API hexagonal, web, jornadas | a pilha que sobe com `./pandora` |
| [7 · Escopo completo](../07-escopo-completo/README.md) | requisitos e 30 casos das personas | telas e rotas usadas na jornada |
| [8 · Relatório final](../08-relatorio-final/README.md) | medições das metas | números citados no §1 |
| **9 · Esta entrega** | monitoramento com id de correlação, 500 em problem+json, documentação e demonstração ponta a ponta | §1, §4 e §5 |

## 7. Limites conhecidos

- Latência a frio acima da meta (texto p95 ≈ 23 s; multimodal ≈ 18,6 s) no hardware de 24 GB; respostas repetidas saem do cache em ≈ 0,06 s.
- Fidelidade medida por aproximação sem Ragas (0,603), com juiz da mesma família do redator.
- Dados de ML 100% sintéticos; piloto com pessoas, revisão humana do golden e revisão jurídica dos textos legais ainda pendentes.

Detalhes e números completos em [Entrega 8](../08-relatorio-final/README.md).
