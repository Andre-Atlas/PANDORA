# PANDORA · API

FastAPI em arquitetura hexagonal (RNF06). Front, ingestão, modelos e agentes conversam por aqui. Issue de origem: #62.

## Como rodar

**Ambiente completo (um comando).** Na raiz do repositório, sobe bancos, RAG, API e web:

```bash
scripts/homolog.sh
```

Para só a API e o banco dela:

```bash
docker compose up -d --build api
```

A API fica em http://localhost:8000. O contrato completo fica em http://localhost:8000/docs. O banco é um Postgres com pgvector na porta 5434; a 5433 é do banco do RAG (`services/rag`).

**Sem Docker.** Precisa de [uv](https://docs.astral.sh/uv/) e de um Postgres:

```bash
cd apps/api
uv sync
cp ../../.env.example .env   # ajuste o que precisar
uv run --env-file .env uvicorn pandora_api.principal:app --reload
```

Defina `PANDORA_MODELO_CLASSIFICADOR` com o arquivo gerado por `pandora-ml treinar` (veja [`services/ml`](../../services/ml/README.md)); sem ele a API não sobe. A imagem Docker já treina o modelo no build. O LightGBM precisa do OpenMP do sistema.

## Testes

```bash
uv run pytest                 # usa repositórios em memória
uv run ruff check src tests
```

O teste do Postgres só roda com um banco de verdade:

```bash
docker compose up -d db
PANDORA_TEST_DB_URL=postgresql://pandora:pandora_local@localhost:5434/pandora uv run pytest tests/test_postgres.py
```

## Arquitetura

```
src/pandora_api/
  dominio/       tipos e regras puras: usuário, sessão, consentimento, transação, extrato, Raio-X
  portas/        interfaces: repositórios, hasher de senha, relógio, leitor de extrato, classificador
  aplicacao/     casos de uso: contas, consentimentos, privacidade, extratos e transações
  adaptadores/
    http/        FastAPI: rotas, esquemas (o contrato) e erros
    persistencia/  Postgres (psycopg), migrações e memória (testes)
    ingestao/    leitor (workers/ingestion), OCR pelo serviço do RAG e classificador (services/ml)
    seguranca/   scrypt e relógio do sistema
  principal.py   monta tudo para o uvicorn
```

`dominio`, `portas` e `aplicacao` não importam FastAPI, Pydantic nem banco. O teste `test_arquitetura.py` garante isso.

## Banco e migrações

Ao subir, a API aplica as migrações que faltam (`adaptadores/persistencia/migracoes.py`), numa transação só, e registra cada uma em `schema_migrations`. Uma migração publicada nunca muda: para alterar o esquema, acrescente outra com o próximo número.

## Limite de requisições

Cadastro e login aceitam 10 chamadas por minuto por endereço; o chat e o "por quê?" da trilha, 20. Acima disso a resposta é 429 com `Retry-After`. Ajuste com `PANDORA_LIMITE_AUTH_POR_MINUTO` e `PANDORA_LIMITE_CHAT_POR_MINUTO` (0 desliga). O contador fica em memória: vale para uma instância da API.

## Contrato

O contrato fica em `openapi.json`, que é gerado a partir do código. Depois de mudar uma rota ou um esquema:

```bash
uv run python -m pandora_api.exportar_openapi   # em apps/api
npm run api:tipos -w @pandora/web               # na raiz: gera os tipos do front
```

Se um dos dois arquivos ficar desatualizado, um teste falha: `test_contrato.py` na API, `lib/api/esquema.test.ts` no front.

### Convenções

- **Valores** em centavos inteiros (`valor_centavos`). Nunca `float` para dinheiro (RNF03).
- **Taxas** (`cet_anual`) em decimal, enviadas como texto no JSON para não perder precisão.
- **Datas** em ISO 8601 e UTC.
- **Erros** em `application/problem+json` (RFC 9457), com `type` no formato `urn:pandora:erro:<código>`.
- **Cálculos** do motor determinístico vêm com um bloco `calculo` (fonte e valores usados). O front mostra o selo "Calculado" só quando esse bloco existe.
- **Autenticação**: `POST /auth/sessoes` devolve um token opaco. Envie `Authorization: Bearer <token>`. O banco guarda só o hash do token, e as senhas usam scrypt.

### O que já funciona e o que é de outra issue

| Área | Rotas | Situação |
|---|---|---|
| Sistema | `GET /saude` | Pronta |
| Conta | `POST /auth/cadastro`, `POST /auth/sessoes`, `DELETE /auth/sessoes/atual`, `GET /eu` | Pronta |
| Privacidade | `POST/GET /consentimentos`, `POST /consentimentos/{id}/revogacao`, `DELETE /eu/dados` | Pronta |
| Raio-X | `POST /extratos`, `GET /extratos/{id}`, `GET /transacoes`, `PATCH /transacoes/{id}/categoria`, `GET /raio-x` | Pronta: OFX, CSV e PDF (com ou sem texto), classificados pelo LightGBM. |
| Dívidas | `GET /dividas`, `GET /score` | Contrato pronto, 501 → #72 (motor da #65) |
| Plano | `POST /plano` | Contrato pronto, 501 → #71 (motor da #65) |
| Previsão | `GET /previsao` | Contrato pronto, 501 → #84 |
| Chat | `POST /chat` | Pronta (#85). **Pública, sem Bearer.** Chama o serviço do RAG (`PANDORA_RAG_URL`); sinal de crise responde com mensagem fixa de apoio e `crise=true`, sem chamar o modelo. 503 se o RAG estiver fora. |
| Trilha | `GET /trilha`, `GET /trilha/licoes/{id}`, `POST /trilha/licoes/{id}/porque` | Pronta. **Pública, sem Bearer.** Conteúdo pré-gerado e triado (`dados/trilha.v1.json`); o "por quê?" é respondido ao vivo pelo RAG. |

As rotas que respondem 501 já validam a sessão e a entrada, e a resposta diz qual issue vai implementá-las. Nenhuma delas devolve dado inventado.

### Raio-X (#72)

Fluxo: `POST /consentimentos` (`diagnostico_financeiro`) → `POST /extratos` com OFX, CSV ou PDF → `GET /raio-x?mes=2026-10`.

- **Envio**: responde 202 já com `status = concluido` ou `falhou`. PDF escaneado responde `processando` e termina em segundo plano; consulte `GET /extratos/{id}`. Linhas com problema viram `avisos` e as outras entram. Linhas já importadas (mesma conta, data, valor e descrição mascarada) não entram de novo; duas linhas iguais no mesmo arquivo são duas transações. Até 5 MB (413 acima disso).
- **Leitor** (`adaptadores/ingestao/leitor.py`): usa o pacote [`pandora_ingestion`](../../workers/ingestion/README.md), que mascara CPF, CNPJ, e-mail, telefone, conta e nomes de pessoa. Se a soma dos lançamentos não fecha com o saldo do documento, um aviso diz a diferença.
- **PDF escaneado** (`adaptadores/ingestao/ocr_http.py`): o serviço do RAG transcreve até 10 páginas com o modelo visual local, em quarentena, e o código confere datas, centavos e saldos (`POST /ocr/extrato`). Leva de segundos a alguns minutos, uma leitura por vez. Se o consentimento for revogado ou os dados excluídos no meio do caminho, nada é importado. Leitura interrompida por reinício da API é marcada como `falhou` na subida.
- **Classificador** (`adaptadores/ingestao/classificador.py`): o LightGBM de [`services/ml`](../../services/ml/README.md). `versao_modelo` diz quem decidiu (`lightgbm-…` ou `regras-…`, quando o texto é desconhecido do modelo).
- **Texto original e privacidade**: para a categoria sair certa, o classificador lê a descrição como veio no arquivo. Ela existe só em memória (`TransacaoLida.descricao_original`, fora do `repr` e da serialização) e trafega apenas entre a API e o serviço do RAG na própria máquina, no caso do OCR. O banco, as respostas e os logs têm só a descrição mascarada.
- **Raio-X**: o mês é o do horário de Brasília. Renda = entradas `RENDA`. Gastos = saídas, menos `TRANSFERENCIA` (inclui pagar a fatura inteira), `INVESTIMENTO` e `RENDA`. Mínimo Existencial = soma das saídas essenciais. Folga = renda − Mínimo Existencial (pode ser negativa).
- **Correção** (`PATCH /transacoes/{id}/categoria`): grava `origem_categoria = pessoa`, zera a confiança e recalcula se é essencial.

### Exclusão total (RNF01)

`DELETE /eu/dados` apaga a conta, as sessões, os consentimentos, os extratos e as transações. Todo repositório com dado pessoal implementa `apagar_do_usuario` e entra na lista de `Privacidade` em `adaptadores/http/conteiner.py`. Quem criar um repositório novo (transações, extratos, conversas) precisa colocá-lo nessa lista.

### Elpis e Trilha (públicas por enquanto)

`/chat` e `/trilha*` não exigem token: o app ainda não tem login e nada pessoal é guardado (o progresso da trilha fica no navegador). Isso muda o contrato original da #85, que previa sessão. Antes do deploy (#88) é preciso colocar limite de requisições, porque cada pergunta custa de 8 a 14 s de GPU.

O RAG roda como serviço próprio na máquina (MPS e Ollama não existem no container): `uv run pandora-rag servir` em `services/rag`, porta 8010. A API lê `PANDORA_RAG_URL` (padrão `http://localhost:8010`).

## Pendências

- **Correções não retreinam o modelo.** A categoria corrigida pela pessoa fica na transação, mas ainda não volta como rótulo de treino.
- **Mapa de dívidas e score** (`GET /dividas`, `GET /score`) continuam em 501: precisam do motor da #65 (CET, média do BCB) e de uma fonte para as dívidas (extrato não traz saldo devedor nem CET).
- **Leitura em segundo plano no próprio processo.** Vale para uma instância da API; com várias, precisa de fila.
- **Chat sem streaming.** O RAG de hoje devolve a resposta inteira. Se o chat passar a usar streaming, o contrato de `POST /chat` muda.
