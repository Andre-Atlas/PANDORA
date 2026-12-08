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
  dominio/       tipos e regras puras: conta, transação, Raio-X e os motores (dívida, plano, previsão, score…)
  portas/        interfaces: repositórios, hasher de senha, relógio, leitor de extrato, classificador
  aplicacao/     casos de uso: contas, privacidade, extratos, Open Finance, dívidas, diagnóstico e pessoa
  adaptadores/
    http/        FastAPI: rotas, esquemas (o contrato) e erros
    persistencia/  Postgres (psycopg), migrações e memória (testes)
    ingestao/    leitor (workers/ingestion), OCR pelo serviço do RAG e classificador (services/ml)
    open_finance/ cliente da Pluggy
    bcb/         séries do SGS do Banco Central
    deteccao/    apostas e lançamentos atípicos (services/ml)
    relatorios/  PDF do dossiê (ReportLab)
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

### Rotas

| Área | Rotas | O que faz |
|---|---|---|
| Sistema | `GET /saude` | Liveness |
| Conta | `POST /auth/cadastro`, `POST /auth/sessoes`, `DELETE /auth/sessoes/atual`, `GET /eu` | Conta e sessão |
| Privacidade | `POST/GET /consentimentos`, `POST /consentimentos/{id}/revogacao`, `DELETE /eu/dados` | Consentimento e exclusão total |
| Raio-X | `POST /extratos`, `GET /extratos/{id}`, `GET /transacoes`, `PATCH /transacoes/{id}/categoria`, `GET /raio-x` | OFX, CSV e PDF (com ou sem texto), classificados pelo LightGBM |
| Open Finance | `POST /open-finance/token`, `POST/GET /open-finance/conexoes`, `DELETE /open-finance/conexoes/{id}`, `POST /webhooks/pluggy` | Pluggy, ambiente de testes; a tela do banco é a da Pluggy |
| Dívidas | `GET/POST /dividas`, `PATCH/DELETE /dividas/{id}`, `POST /dividas/{id}/renovacao`, `GET /score`, `POST /plano`, `POST /dossie` | RF03, RF06, RF10, RF12. A renovação com troco só calcula, não grava |
| Previsão | `GET /previsao`, `GET /orcamento/piso` | RF13 |
| Proteção | `GET /apostas`, `GET /apostas/repasse`, `GET /atipicos`, `GET/POST /travas`, `POST/DELETE /travas/{id}/desligamento`, `DELETE /travas/{id}` | RF04, RF11 |
| Perfil | `GET/PATCH /perfil`, `GET/POST /metas`, `PATCH/DELETE /metas/{id}` | Respostas da abertura e metas |
| Reserva | `GET /reserva`, `POST /reserva/simulacao`, `GET /suitability/perguntas`, `GET/POST /suitability` | RF14 |
| Elpis | `POST /chat`, `POST /chat/anexos`, `POST /chat/preparar` | Pede conta. A pergunta (com foto, PDF ou áudio, se houver) passa pelos agentes do RAG, que recebem os números da pessoa. Em crise, mensagem fixa de apoio e `crise=true`. 503 se o RAG estiver fora (RF05, RF07, RF09) |
| Verificação | `POST /verificacoes` | Boleto, print, PDF, linha digitável ou código Pix: `pare`, `sem_indicios` ou `nao_lido`, com o roteiro do MED (RF08) |
| Trilha | `GET /trilha`, `GET /trilha/licoes/{id}`, `POST /trilha/licoes/{id}/porque` | **Pública, sem Bearer.** Conteúdo pré-gerado e triado (`dados/trilha.v1.json`, formato 2: cinco alternativas, cada uma com a explicação de estar certa ou errada); o "por quê?" é respondido ao vivo pelo RAG |
| Trilha: Aprender mais | `GET /trilha/ciclos`, `POST /trilha/ciclos`, `GET /trilha/ciclos/{id}/licoes/{licao_id}` | Bearer. Gera um ciclo de lições novas pelo RAG (`POST /trilha/licao`), com temas escolhidos pelas dívidas e gastos da pessoa quando há consentimento do diagnóstico. Ao RAG vai só o tema. Os ciclos só se acumulam (tabela `ciclos_de_trilha`, migração 13) |

Sem dados suficientes para uma conta, a resposta é 409 (`dados-insuficientes`) dizendo o que falta. Nada é presumido nem inventado.

### Motores determinísticos (RNF03)

Python puro em `dominio/`, com centavos inteiros e `Decimal`. Toda resposta calculada traz `calculo` com os valores usados. Nenhum resultado é guardado: cada pedido recalcula.

- **Séries do Banco Central** (`adaptadores/bcb/sgs.py`): SGS ao vivo, com cache de 6 horas. Se o BCB não responder, vale o último dado; sem nenhum, a dívida aparece sem a comparação e a simulação de reserva responde 503.

  | Uso | Série |
  |---|---|
  | Rotativo do cartão | 22022 (% a.a.) e 25477 (% a.m.) |
  | Cheque especial | 25463 |
  | Crédito pessoal | 25464 |
  | Consignado INSS | 25467 |
  | Selic, CDI, IPCA | 432, 12, 433 |

- **Dívidas** (RF03): cadastro manual e importação da Pluggy (empréstimos e fatura de cartão vencida). Numa dívida do banco, credor, tipo e saldo são atualizados por ele; taxa, parcela e atraso podem ser completados. Apagar uma dívida do banco a marca como ignorada, para não voltar. Sem CET informado, o cálculo usa a média do BCB e avisa. Alertas: risco de corte, teto do rotativo (Lei 14.690), teto do cheque especial, taxa acima da média.
- **Orçamento**: média dos três últimos meses fechados; sem renda nos extratos, vale a declarada no perfil.
- **Plano** (RF06): Avalanche ou Bola de Neve sobre a folga, que é a renda menos o Mínimo Existencial. Serviço essencial atrasado vem primeiro; as parcelas contratadas são pagas e o que sobra adianta a primeira da fila. Se nem as parcelas cabem, a resposta pede repactuação (Lei 14.181).
- **Score** (RF10): comprometimento da renda (35%), custo médio das dívidas (25%), reserva (20%) e dias sem apostas (20%). Componente sem dado sai da conta e aparece em `ausentes`. Sem nenhuma dívida cadastrada, mas com parcelas ou juros no extrato dos últimos meses, os dois componentes de dívida também saem.
- **Previsão** (RF13): lançamentos recorrentes nas datas de sempre, suavização exponencial no restante e faixa de 80%. Precisa de 45 dias de histórico. Sem saldo atual informado, parte de zero e não aponta o dia em que o saldo fica negativo. O erro (MAPE) e a antecedência do alerta ainda serão medidos.
- **Apostas** (RF04): categoria do classificador somada às regras de MCC e operadoras; a correção da pessoa vence.
- **Atípicos** (RF11): Isolation Forest sobre o próprio histórico. Medição e limites em [`services/ml`](../../services/ml/README.md).
- **Travas** (RF11): ligam na hora e só desligam 24 ou 48 horas depois do pedido. São um lembrete dentro do PANDORA, não um bloqueio no banco. Não exigem consentimento.
- **Dossiê** (RF12): PDF para repactuação, em até 60 meses, rateando a folga pelo saldo. Nome, CPF e endereço ficam em branco.
- **Reserva e perfil de investidor** (RF14): conteúdo educativo sobre classes gerais, sem indicar produto (Res. CVM 19 e 20). A simulação desconta o IR e a inflação dos últimos 12 meses.

### Raio-X (#72)

Fluxo: `POST /consentimentos` (`diagnostico_financeiro`) → `POST /extratos` com OFX, CSV ou PDF → `GET /raio-x?mes=2026-10`.

- **Envio**: responde 202 já com `status = concluido` ou `falhou`. PDF escaneado responde `processando` e termina em segundo plano; consulte `GET /extratos/{id}`. Linhas com problema viram `avisos` e as outras entram. Linhas já importadas (mesma conta, data, valor e descrição mascarada) não entram de novo; duas linhas iguais no mesmo arquivo são duas transações. Até 5 MB (413 acima disso).
- **Leitor** (`adaptadores/ingestao/leitor.py`): usa o pacote [`pandora_ingestion`](../../workers/ingestion/README.md), que mascara CPF, CNPJ, e-mail, telefone, conta e nomes de pessoa. Se a soma dos lançamentos não fecha com o saldo do documento, um aviso diz a diferença.
- **PDF escaneado** (`adaptadores/ingestao/ocr_http.py`): o serviço do RAG transcreve até 10 páginas com o modelo visual local, em quarentena, e o código confere datas, centavos e saldos (`POST /ocr/extrato`). Leva de segundos a alguns minutos, uma leitura por vez. Se o consentimento for revogado ou os dados excluídos no meio do caminho, nada é importado. Leitura interrompida por reinício da API é marcada como `falhou` na subida.
- **Classificador** (`adaptadores/ingestao/classificador.py`): o LightGBM de [`services/ml`](../../services/ml/README.md). `versao_modelo` diz quem decidiu (`lightgbm-…` ou `regras-…`, quando o texto é desconhecido do modelo).
- **Texto original e privacidade**: para a categoria sair certa, o classificador lê a descrição como veio no arquivo. Ela existe só em memória (`TransacaoLida.descricao_original`, fora do `repr` e da serialização) e trafega apenas entre a API e o serviço do RAG na própria máquina, no caso do OCR. O banco, as respostas e os logs têm só a descrição mascarada.
- **Raio-X**: o mês é o do horário de Brasília. Renda = entradas `RENDA`. Gastos = saídas, menos `TRANSFERENCIA` (inclui pagar a fatura inteira), `INVESTIMENTO` e `RENDA`. Mínimo Existencial = soma das saídas essenciais. Folga = renda − Mínimo Existencial (pode ser negativa).
- **Correção** (`PATCH /transacoes/{id}/categoria`): grava `origem_categoria = pessoa`, zera a confiança e recalcula se é essencial.

### Open Finance (RF01)

Usa a [Pluggy](https://docs.pluggy.ai) no ambiente de testes. Preencha `PLUGGY_CLIENT_ID` e `PLUGGY_CLIENT_SECRET` em `apps/api/.env`; sem elas, as rotas respondem 503 e o resto da API funciona.

1. Com consentimento `diagnostico_financeiro`, o front pede uma chave em `POST /open-finance/token` (vale 30 minutos) e abre a tela da Pluggy (Pluggy Connect). A senha do banco é digitada lá: o PANDORA não a recebe.
2. No `onSuccess`, o front envia o `item.id` a `POST /open-finance/conexoes`. A API confere na Pluggy se o item foi aberto para aquela conta (item de outra pessoa responde 404) e responde 202.
3. Em segundo plano, a API espera a Pluggy terminar (até 3 minutos), baixa os lançamentos dos últimos 12 meses de contas e cartões, classifica e grava. O front acompanha por `GET /open-finance/conexoes` (`sincronizando`, `atualizada`, `aguardando_pessoa` ou `falhou`, com `avisos`).

- **Atualizar**: repetir o passo 2 com o mesmo item. Cada lançamento tem identificador estável: o que o banco mudou é atualizado no lugar, e a categoria corrigida pela pessoa é mantida.
- **Sincronização periódica**: a cada 6 horas (`PANDORA_SINCRONIZACAO_HORAS`; 0 desliga) a API pede à Pluggy uma busca nova e importa, sem a pessoa fazer nada. Roda dentro do processo da API (verifica as conexões a cada 5 minutos) e usa a mesma fila das importações. Sem o consentimento, nada é buscado. Conexão que pede um passo da pessoa, ou com acesso recusado pelo banco, não recebe pedido de busca nova; falha passageira da Pluggy não muda a conexão. Apostas e anomalias novas aparecem nas telas na próxima visita: não há notificação. Com mais de um processo da API, cada um teria o próprio relógio.
- **Webhook** (opcional): a Pluggy não alcança `localhost`. Com um túnel, ponha em `PLUGGY_WEBHOOK_URL` o endereço https público de `POST /webhooks/pluggy`. O corpo do aviso nunca é tratado como verdade: ele só manda a API reler uma conexão que já existe, e por isso não depende de assinatura. Sem a variável, a rota responde 404.
- **Privacidade**: como no upload, o classificador lê a descrição original em memória e o banco guarda só a mascarada; nomes do titular e da outra parte (quando pessoa física) também saem. Dados de conta, agência e documento que a Pluggy devolve não são guardados. Do CPF ou CNPJ de quem pagou ou recebeu fica, quando há `PANDORA_CHAVE_CREDENCIAIS`, um HMAC separado por usuário: é pseudônimo, não anônimo (com o banco de dados e a chave dá para testar números até achar), não sai pela API e é apagado junto com o lançamento.
- **Desconectar** (`DELETE /open-finance/conexoes/{id}`): apaga o item na Pluggy os lançamentos e as dívidas que vieram por ele. O que veio de arquivo ou foi cadastrado à mão fica.
- **Sinais**: no cartão, a Pluggy manda a compra positiva; a API inverte. Entrada no cartão (pagamento de fatura ou estorno) nunca conta como renda.
- **Limites conhecidos**: parcelas com data futura ficam de fora; se a leitura dos empréstimos falhar, os lançamentos entram, as dívidas anteriores são mantidas e a conexão avisa; se a mesma conta for enviada em arquivo e conectada, os lançamentos contam duas vezes e a conexão mostra um aviso; um lançamento que o banco apague e recrie com outro identificador fica repetido.

### Exclusão total (RNF01)

`DELETE /eu/dados` apaga as conexões do Open Finance (primeiro na Pluggy), a conta, as sessões, os consentimentos, os extratos, as transações, as dívidas, o perfil, as metas, as travas e o perfil de investidor. Se a Pluggy não responder, a exclusão devolve 503 sem apagar nada, para a pessoa tentar de novo. Todo repositório com dado pessoal implementa `apagar_do_usuario` e entra na lista de `Privacidade` em `adaptadores/http/conteiner.py`. Quem criar um repositório novo (conversas, por exemplo) precisa colocá-lo nessa lista.

### Elpis e verificação de documentos (RF05, RF07, RF08, RF09)

`POST /chat` (JSON) e `POST /chat/anexos` (multipart, um arquivo de até 5 MB) pedem conta. A API detecta crise antes de qualquer outra coisa (e de novo sobre a transcrição do áudio), monta o contexto e chama `POST /agente` no serviço do RAG.

- **Contexto** (`aplicacao/contexto.py`): sai dos mesmos motores das telas, só com consentimento ativo para `diagnostico_financeiro`. Vão orçamento, dívidas com a comparação do BCB, plano nos dois métodos, resumo de apostas dos últimos três meses e as taxas públicas. Transações, e-mail e identificadores da conta não vão. O que faltar ou falhar fica de fora, sem derrubar a conversa. O formato é conferido nos dois lados por `services/rag/tests/fixtures/contexto_api.json`.
- **Números** são repetidos pelos agentes como chegaram (RNF03). O modelo de texto só recebe a pergunta mascarada e as fontes, e escreve a parte normativa com citação.
- **Anexos**: o tipo é lido do conteúdo (PNG, JPG, WEBP, PDF, WAV, OGG, WEBM, MP4 ou MP3). Vivem num diretório temporário do RAG durante o pedido. Foto HEIC ainda não é aceita.
- **Voz**: o áudio é transcrito localmente. A resposta falada (`gerar_audio`) só sai quando a máquina do RAG tem o comando `say` (macOS).
- **Preparo** (`POST /chat/preparar`, 204): a tela envia o texto digitado até ali para o RAG adiantar a busca. Não leva o contexto, não responde, não guarda o texto e não é chamado se houver sinal de crise. Limite próprio (`PANDORA_LIMITE_PREPARO_POR_MINUTO`, padrão 60); a falha do RAG é ignorada.
- **Verificação**: não leva nada sobre a pessoa. `sem_indicios` quer dizer que nada conhecido de golpe apareceu, não que o documento é verdadeiro.

### Trilha (pública)

`/trilha*` não exige token: o conteúdo é o mesmo para todos e o progresso fica no navegador. O "por quê?" usa `POST /responder` e tem o mesmo limite de requisições do chat.

O RAG roda como serviço próprio na máquina (MPS e Ollama não existem no container): `uv run pandora-rag servir` em `services/rag`, porta 8010. A API lê `PANDORA_RAG_URL` (padrão `http://localhost:8010`).

## Pendências

- **Correções não retreinam o modelo.** A categoria corrigida pela pessoa fica na transação, mas ainda não volta como rótulo de treino.
- **Metas de qualidade**: erro da previsão e recall do detector de apostas por regras abaixo da meta ([relatório de homologação](../../docs/entregas/06-homologacao/README.md)).
- **Leitura em segundo plano no próprio processo.** Vale para uma instância da API; com várias, precisa de fila.
- **Chat sem streaming nem histórico.** Cada pergunta é independente e a resposta chega inteira. Se o chat passar a usar streaming, o contrato de `POST /chat` muda.
